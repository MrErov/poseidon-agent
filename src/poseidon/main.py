"""Poseidon command-line interface."""

import json
import os
import shutil
import stat
import sys
import time
from pathlib import Path
from typing import Annotated, Any, NoReturn

import questionary
import typer
from dotenv import load_dotenv
from rich.console import Console
from rich.markdown import Markdown
from rich.markup import escape
from rich.table import Table

from poseidon.checks import (
    CheckResult,
    ChecksError,
    checks_path_for_spec,
    load_checks,
    verify_checks,
)
from poseidon.ci_check import (
    CI_EXIT_ERROR,
    evaluate_ci_check,
    render_ci_check_json,
)
from poseidon.config_manager import (
    MINIMAL_EXECUTORS,
    ConfigError,
    ConfigManager,
    ConfigValidationError,
    create_default_config,
    create_minimal_config,
    get_global_config_path,
    resolve_effective_config,
    save_config,
)
from poseidon.console import configure_utf8_output
from poseidon.delegator import LocalCLIDelegator
from poseidon.doctor import (
    EXECUTOR_LABELS,
    LOCAL_EXECUTOR_BINARIES,
    LOCAL_EXECUTOR_ENV_VARS,
    LOCAL_EXECUTORS,
    extended_checks,
    security_checks,
)
from poseidon.exceptions import (
    ArtifactSaveError,
    CompletionError,
    DelegationError,
    GateError,
    IllegalTransitionError,
    InputValidationError,
    PoseidonError,
)
from poseidon.herdr_delegator import HerdrDelegator
from poseidon.human_decisions import (
    OBSERVE_VERDICTS,
    approve_spec,
    build_decision_payload,
    observe_spec,
    render_decision_json,
)
from poseidon.hygiene import apply_moves, plan_audit_archive, plan_scratch_archive
from poseidon.lens import (
    _tail_once,
    format_event,
    journal_path,
    replay_report,
)
from poseidon.mcp_manager import (
    get_config_paths,
    list_all_mcps,
    sync_mcp,
)
from poseidon.mcp_server import serve_stdio
from poseidon.model_catalog import (
    CatalogUnavailable,
    collect_references,
    evaluate,
    fetch_catalog,
)
from poseidon.provision import (
    SKILL_FILES,
    ProvisionError,
    apply_plan,
    build_plan,
    preview_apply,
    read_bundled_driver_skill,
    render_apply,
    render_apply_json,
    render_plan,
    render_plan_json,
    resolve_effective_skill,
)
from poseidon.run_output import (
    VALID_EXECUTORS,
    build_run_payload,
    canonical_phase_for_output,
    classify_run_error,
    confined_relative_posix,
    render_run_json,
    sanitize_run_detail,
)
from poseidon.snapshots import (
    apply_rollback,
    create_snapshot,
    list_snapshots,
    plan_rollback,
    render_snapshot_diff,
)
from poseidon.status import (
    build_status_error_payload,
    build_status_payload,
    collect_spec_info,
    observability_status,
    render_status_json,
    resolve_confined_spec,
    spec_status_entry,
)
from poseidon.utils import get_working_dir
from poseidon.version import get_version
from poseidon.workspace import WorkspaceConfig, WorkspaceManager

app = typer.Typer(
    name="poseidon",
    help="Deterministic execution engine for Keel Nav phases.",
    add_completion=False,
    no_args_is_help=True,
)
error_console = Console(stderr=True)

_PHASES: tuple[tuple[str, str, str], ...] = (
    ("0", "Context Bootstrap", "00-context-bootstrap.md"),
    ("1a", "Spec Writer", "01-sdd-spec-writer.md"),
    ("1b", "Goldfish Audit", "02-egm-goldfish-audit.md"),
    ("2", "TDD Cycle", "03-tdd-cycle.md"),
    ("3", "ODD Vertical Slice", "04-odd-vertical-slice.md"),
    ("4", "Drift Control", "05-drift-control.md"),
)
_SPEC_PHASES = {"1b", "2", "3", "4"}
_WIZARD_ROLES = ("architect", "tester")

_MODEL_SUGGESTIONS: tuple[tuple[str, str], ...] = (
    ("Kimi K2 Instruct (NVIDIA NIM)", "nvidia_nim/moonshotai/kimi-k2-instruct"),
    ("Nemotron 3 Ultra (NVIDIA NIM)", "nvidia_nim/nemotron-3-ultra-550b-a55b"),
    (
        "Mistral Large (NVIDIA NIM)",
        "nvidia_nim/mistralai/mistral-large-4-1t-a52b",
    ),
)
_CUSTOM_MODEL = "__custom__"

# Onboarding order: most people already pay for one of these subscriptions.
_EXECUTOR_CHOICES: tuple[tuple[str, str], ...] = (
    ("Claude Code — uses your Claude subscription", "claude-code"),
    ("Codex — uses your ChatGPT subscription", "codex"),
    ("OpenCode — uses your configured provider", "opencode"),
    ("Antigravity — uses your Google AI Pro subscription", "antigravity"),
    ("API key via LiteLLM — NVIDIA NIM, OpenAI, Anthropic...", "api"),
)
# MCP command group
mcp_app = typer.Typer(
    name="mcp",
    help="Manage MCP (Model Context Protocol) servers across agents.",
    add_completion=False,
)
app.add_typer(mcp_app, name="mcp")

# Config command group
config_app = typer.Typer(
    name="config",
    help="Manage Poseidon configuration.",
    add_completion=False,
)
app.add_typer(config_app, name="config")

# Models command group
models_app = typer.Typer(
    name="models",
    help="Inspect the configured model routing.",
    add_completion=False,
)
app.add_typer(models_app, name="models")

# Checks command group
checks_app = typer.Typer(
    name="checks",
    help="Verify declarative checks sidecars for specs.",
    add_completion=False,
)
app.add_typer(checks_app, name="checks")

# Lens command group
lens_app = typer.Typer(
    name="lens",
    help="Replay run journals and follow new events read-only.",
    add_completion=False,
)
app.add_typer(lens_app, name="lens")

# Provision command group
provision_app = typer.Typer(
    name="provision",
    help="Inspect onboarding targets without writing anything.",
    add_completion=False,
)
app.add_typer(provision_app, name="provision")

# Skill command group
skill_app = typer.Typer(
    help="Inspect bundled harness skills.",
    add_completion=False,
)
app.add_typer(skill_app, name="skill")

# CI governance gate command group
ci_app = typer.Typer(
    help="Offline CI/PR governance gates.",
    add_completion=False,
)
app.add_typer(ci_app, name="ci")


@ci_app.command("check")
def ci_check_command(
    spec: Annotated[
        str | None,
        typer.Option("--spec", help="Check a single workspace-confined spec."),
    ] = None,
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Emit canonical schema-v1 JSON."),
    ] = False,
    allow_drifted_accepted: Annotated[
        bool,
        typer.Option(
            "--allow-drifted-accepted",
            help="Allow drifted-accepted verdict in addition to no-drift.",
        ),
    ] = False,
) -> None:
    """Run offline deterministic governance checks across workspace specs."""
    _configure_utf8_output()
    payload, exit_code = evaluate_ci_check(
        get_working_dir().resolve(),
        spec=spec,
        allow_drifted_accepted=allow_drifted_accepted,
    )
    if json_output:
        typer.echo(render_ci_check_json(payload), nl=False)
    elif exit_code == CI_EXIT_ERROR:
        sys.stderr.write(f"Error: ci check: {payload['detail']}\n")
    else:
        for item in payload["specs"]:
            if item["ok"]:
                typer.echo(f"PASS {item['path']}")
            else:
                joined = ", ".join(item["violations"])
                typer.echo(f"FAIL {item['path']}: {joined}")
    if exit_code != 0:
        raise typer.Exit(code=exit_code)


@skill_app.command("print")
def skill_print_command() -> None:
    """Print the bundled Poseidon harness driver skill to stdout."""
    _configure_utf8_output()
    try:
        text = read_bundled_driver_skill()
    except ProvisionError:
        sys.stderr.write("Error: skill print: bundled driver skill unavailable\n")
        raise typer.Exit(code=1) from None
    typer.echo(text, nl=False)


@provision_app.command("plan")
def provision_plan_command(
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Emit the plan as deterministic JSON."),
    ] = False,
) -> None:
    """Show the read-only OpenCode provisioning plan for this repository."""
    _configure_utf8_output()
    try:
        plan = build_plan()
        output = render_plan_json(plan) if json_output else render_plan(plan)
    except ProvisionError:
        typer.echo("Error: provision plan: canonical skills unavailable", err=True)
        raise typer.Exit(code=1) from None
    except Exception:
        typer.echo("Error: provision plan: unexpected failure", err=True)
        raise typer.Exit(code=1) from None
    typer.echo(output, nl=not json_output)


@provision_app.command("apply")
def provision_apply_command(
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Emit the result as deterministic JSON."),
    ] = False,
    apply_changes: Annotated[
        bool,
        typer.Option("--apply", help="Write the validated create/update items."),
    ] = False,
) -> None:
    """Preview or apply the repo-local OpenCode provisioning plan."""
    _configure_utf8_output()
    try:
        result = apply_plan() if apply_changes else preview_apply(build_plan())
        output = render_apply_json(result) if json_output else render_apply(result)
    except ProvisionError as exc:
        typer.echo(f"Error: provision apply: {exc}", err=True)
        raise typer.Exit(code=1) from None
    except Exception:
        typer.echo("Error: provision apply: unexpected failure", err=True)
        raise typer.Exit(code=1) from None
    typer.echo(output, nl=not json_output)


_LENS_POLL_SECONDS = 0.2


@mcp_app.command("list")
def mcp_list() -> None:
    """List all MCP servers configured across agents."""
    _configure_utf8_output()

    mcps = list_all_mcps()
    if not mcps:
        Console().print("[yellow]No MCP servers found.[/yellow]")
        return

    table = Table(title="📡 MCP Registry", show_header=True, header_style="bold cyan")
    table.add_column("Name", style="bold")
    table.add_column("Agent", style="cyan")
    table.add_column("Command", style="green", max_width=40)
    table.add_column("Args", style="yellow", max_width=50)
    table.add_column("Status", justify="center")

    for mcp in mcps:
        args_str = " ".join(mcp.get("args", []))
        if len(args_str) > 50:
            args_str = args_str[:47] + "..."

        status = "🔴 Disabled" if mcp.get("disabled") else "🟢 Enabled"
        agent_display = mcp["agent"].replace("_alt", " (alt)")

        table.add_row(
            mcp["name"],
            agent_display,
            mcp.get("command", "")[:40],
            args_str,
            status,
        )

    Console().print(table)


@mcp_app.command("sync")
def mcp_sync(
    mcp_name: Annotated[str, typer.Argument(help="Name of the MCP server to sync.")],
    from_agent: Annotated[
        str,
        typer.Option("--from", help="Source agent (opencode, codex, claude)."),
    ],
    to_agent: Annotated[
        str,
        typer.Option("--to", help="Target agent (opencode, codex, claude)."),
    ],
) -> None:
    """Sync an MCP server from one agent to another."""
    _configure_utf8_output()

    config_paths = get_config_paths()
    valid_agents = ["opencode", "codex", "claude"]

    if from_agent not in valid_agents or to_agent not in valid_agents:
        error_console.print(
            f"[bold red]Error:[/bold red] Invalid agent. Valid: {', '.join(valid_agents)}"
        )
        raise typer.Exit(code=1)

    try:
        success = sync_mcp(mcp_name, from_agent, to_agent, config_paths)
    except ValueError as exc:
        error_console.print(f"[bold red]Error:[/bold red] {exc}")
        raise typer.Exit(code=1) from exc

    if success:
        Console().print(
            f"[green]✅[/green] Synced '[bold]{mcp_name}[/bold]' "
            f"from [cyan]{from_agent}[/cyan] to [cyan]{to_agent}[/cyan]"
        )
    else:
        error_console.print(
            f"[bold red]Error:[/bold red] MCP '[bold]{mcp_name}[/bold]' not found in {from_agent}"
        )
        raise typer.Exit(code=1)


@mcp_app.command("serve")
def mcp_serve(
    workspace: Annotated[
        Path | None,
        typer.Option(
            "--workspace",
            help="Workspace root directory (default: current directory).",
        ),
    ] = None,
) -> None:
    """Run the read-only Poseidon MCP stdio server."""
    _configure_utf8_output()
    reconfigure = getattr(sys.stdin, "reconfigure", None)
    if callable(reconfigure):
        reconfigure(encoding="utf-8")

    root = workspace if workspace is not None else get_working_dir()
    try:
        mode = os.lstat(root).st_mode
    except OSError:
        sys.stderr.write("Error: mcp serve: invalid workspace directory\n")
        raise typer.Exit(code=2) from None
    if stat.S_ISLNK(mode) or not stat.S_ISDIR(mode):
        sys.stderr.write("Error: mcp serve: invalid workspace directory\n")
        raise typer.Exit(code=2) from None

    serve_stdio(root.resolve(), sys.stdin, sys.stdout)


@config_app.command("init")
def config_init(
    path: Annotated[
        Path | None,
        typer.Option(
            "--path",
            help="Where to write config.yaml (default: current directory).",
        ),
    ] = None,
    force: Annotated[
        bool,
        typer.Option(
            "--force",
            help="Overwrite an existing config.yaml without asking.",
        ),
    ] = False,
    minimal: Annotated[
        bool,
        typer.Option(
            "--minimal",
            help="Generate a minimal config.yaml (no herdr block) and specs/ non-interactively.",
        ),
    ] = False,
    executor: Annotated[
        str | None,
        typer.Option(
            "--executor",
            help="Executor for --minimal (claude-code, codex, opencode, antigravity, api).",
        ),
    ] = None,
    global_config: Annotated[
        bool,
        typer.Option(
            "--global",
            help=(
                "Write user-global ~/.poseidon/config.yaml "
                "instead of repo-local config.yaml."
            ),
        ),
    ] = False,
    strict: Annotated[
        bool,
        typer.Option(
            "--strict",
            help=(
                "Enable scope_gate: enforce and evidence_mode: enforce "
                "in the generated config.yaml."
            ),
        ),
    ] = False,
) -> None:
    """Create config.yaml by choosing an executor and, if needed, models."""
    _configure_utf8_output()
    if global_config and path is not None:
        error_console.print(
            "[bold red]Error:[/bold red] --global cannot be combined with --path."
        )
        raise typer.Exit(code=1)

    if global_config:
        target = get_global_config_path()
    else:
        target = Path(path) if path is not None else get_working_dir() / "config.yaml"

    if global_config:
        try:
            parent_mode = os.lstat(target.parent).st_mode
        except FileNotFoundError:
            parent_mode = None
        except OSError as exc:
            error_console.print(
                f"[bold red]Error:[/bold red] Could not inspect "
                f"{escape(_display_path(target.parent))}: {escape(str(exc))}"
            )
            raise typer.Exit(code=1) from None

        if parent_mode is not None and (
            stat.S_ISLNK(parent_mode) or not stat.S_ISDIR(parent_mode)
        ):
            error_console.print(
                f"[bold red]Error:[/bold red] {escape(_display_path(target.parent))} "
                "must be a regular directory."
            )
            raise typer.Exit(code=1)

    if minimal and executor is None:
        allowed = "|".join(MINIMAL_EXECUTORS)
        error_console.print(
            f"[bold red]Error:[/bold red] --minimal requires --executor <{allowed}>."
        )
        raise typer.Exit(code=1)

    if executor is not None and not minimal:
        error_console.print(
            "[bold red]Error:[/bold red] --executor requires --minimal."
        )
        raise typer.Exit(code=1)

    if minimal and executor is not None:
        try:
            config = create_minimal_config(executor, strict=strict)
        except ConfigValidationError as exc:
            error_console.print(
                f"[bold red]Error:[/bold red] {escape(str(exc))}"
            )
            raise typer.Exit(code=1) from None

        normalized_executor = config["roles"]["tester"]["executor"]
        specs_dir = target.parent / "specs"

        try:
            target_mode = os.lstat(target).st_mode
        except FileNotFoundError:
            target_mode = None
        except OSError as exc:
            error_console.print(
                f"[bold red]Error:[/bold red] Could not inspect "
                f"{escape(_display_path(target))}: {escape(str(exc))}"
            )
            raise typer.Exit(code=1) from None

        if target_mode is not None:
            if stat.S_ISLNK(target_mode) or not stat.S_ISREG(target_mode):
                error_console.print(
                    f"[bold red]Error:[/bold red] {escape(_display_path(target))} "
                    "is not a regular file."
                )
                raise typer.Exit(code=1)
            if not force:
                error_console.print(
                    f"[bold red]Error:[/bold red] {escape(_display_path(target))} "
                    "already exists. Pass --force to overwrite."
                )
                raise typer.Exit(code=1)

        if not global_config:
            try:
                specs_mode = os.lstat(specs_dir).st_mode
            except FileNotFoundError:
                specs_mode = None
            except OSError as exc:
                error_console.print(
                    f"[bold red]Error:[/bold red] Could not inspect "
                    f"{escape(_display_path(specs_dir))}: {escape(str(exc))}"
                )
                raise typer.Exit(code=1) from None

            if specs_mode is not None and (
                stat.S_ISLNK(specs_mode) or not stat.S_ISDIR(specs_mode)
            ):
                error_console.print(
                    f"[bold red]Error:[/bold red] {escape(_display_path(specs_dir))} "
                    "exists and is not a directory."
                )
                raise typer.Exit(code=1)

        try:
            saved = save_config(config, target)
            if not global_config:
                specs_dir.mkdir(exist_ok=True)
        except OSError as exc:
            error_console.print(
                f"[bold red]Error:[/bold red] Could not initialize "
                f"{escape(str(target))}: {escape(str(exc))}"
            )
            raise typer.Exit(code=1) from None

        console = Console()
        table = Table(show_header=True, header_style="bold cyan", box=None)
        table.add_column("Role", style="bold")
        table.add_column("Executor", style="yellow")
        table.add_column("Model", style="green")
        model_label = "(default routing)" if normalized_executor == "api" else "(CLI default)"
        for role_name, settings in config["roles"].items():
            table.add_row(role_name, settings["executor"], model_label)

        console.print(table)
        if global_config:
            console.print(
                f"\n[green]✅ Minimal global config.yaml created at "
                f"{_display_path(saved)}.[/green]"
            )
        else:
            console.print(
                f"\n[green]✅ Minimal config.yaml created at "
                f"{_display_path(saved)} and specs/ ready at {_display_path(specs_dir)}.[/green]"
            )
        if strict:
            console.print(
                "Strict gates enabled: scope_gate=enforce, evidence_mode=enforce.",
                markup=False,
            )
        if normalized_executor == "api":
            console.print(
                "Set [bold]NVIDIA_NIM_API_KEY[/bold] (or another provider key) "
                "in your environment or a [bold].env[/bold] file."
            )
        else:
            label = EXECUTOR_LABELS[normalized_executor]
            binary = LOCAL_EXECUTOR_BINARIES[normalized_executor]
            console.print(
                f"Make sure [bold]{binary}[/bold] ({label}) is installed and logged in "
                f"(override with [bold]{LOCAL_EXECUTOR_ENV_VARS[normalized_executor]}[/bold])."
            )
        console.print("Run [bold]poseidon doctor[/bold] to verify your setup.")
        return

    if global_config:
        try:
            target_mode = os.lstat(target).st_mode
        except FileNotFoundError:
            target_mode = None
        except OSError as exc:
            error_console.print(
                f"[bold red]Error:[/bold red] Could not inspect "
                f"{escape(_display_path(target))}: {escape(str(exc))}"
            )
            raise typer.Exit(code=1) from None
        if target_mode is not None and (
            stat.S_ISLNK(target_mode) or not stat.S_ISREG(target_mode)
        ):
            error_console.print(
                f"[bold red]Error:[/bold red] {escape(_display_path(target))} "
                "is not a regular file."
            )
            raise typer.Exit(code=1)

    existing: dict[str, Any] = {}
    if target.is_file():
        try:
            existing = ConfigManager(target).load()
        except ConfigError as exc:
            error_console.print(
                f"[bold red]Configuration error:[/bold red] {escape(str(exc))}"
            )
            raise typer.Exit(code=1) from None
        if not force:
            overwrite = _ask_question(
                questionary.confirm(
                    f"{_display_path(target)} already exists. Overwrite?",
                    default=True,
                )
            )
            if not overwrite:
                Console().print("[yellow]Cancelled.[/yellow]")
                return

    routing = ConfigManager(target).get_model_routing()
    console = Console()
    console.print("[bold cyan]🔱 Poseidon configuration wizard[/bold cyan]")
    console.print(f"Writing to [bold]{_display_path(target)}[/bold]\n")

    executor = _prompt_executor(_current_executor(existing))

    config = create_default_config(existing)
    config["roles"] = _bind_roles_to_executor(config.get("roles") or {}, executor)

    table = Table(show_header=True, header_style="bold cyan", box=None)
    table.add_column("Role", style="bold")
    table.add_column("Executor", style="yellow")
    table.add_column("Model", style="green")

    if executor == "api":
        planner = _prompt_model("Planner (phases 0, 1a, 3, 4)", routing.planner)
        coder = _prompt_model("Coder (phase 2)", routing.coder)
        reviewer = _prompt_model("Reviewer (phase 1b)", routing.reviewer)
        configured_default = (existing.get("model_routing") or {}).get("default")
        config["model_routing"] = {
            "planner": planner,
            "coder": coder,
            "reviewer": reviewer,
            "default": configured_default or coder,
        }
        table.add_row("planner", "api", planner)
        table.add_row("coder", "api", coder)
        table.add_row("reviewer", "api", reviewer)
        table.add_row("default", "api", config["model_routing"]["default"])
    else:
        for role, settings in config["roles"].items():
            table.add_row(role, settings["executor"], "(CLI default)")

    if strict:
        config["scope_gate"] = "enforce"
        config["evidence_mode"] = "enforce"

    try:
        saved = save_config(config, target)
    except OSError as exc:
        error_console.print(
            f"[bold red]Error:[/bold red] Could not write {target}: {escape(str(exc))}"
        )
        raise typer.Exit(code=1) from None

    console.print()
    console.print(table)
    console.print(
        f"\n[green]✅ config.yaml created successfully at "
        f"{_display_path(saved)}![/green]"
    )
    if strict:
        console.print(
            "Strict gates enabled: scope_gate=enforce, evidence_mode=enforce.",
            markup=False,
        )

    if executor == "api":
        console.print(
            "Set [bold]NVIDIA_NIM_API_KEY[/bold] (or another provider key) "
            "in your environment or a [bold].env[/bold] file."
        )
    else:
        label = EXECUTOR_LABELS[executor]
        binary = LOCAL_EXECUTOR_BINARIES[executor]
        plan = {
            "claude-code": "your existing Claude subscription",
            "codex": "your existing ChatGPT subscription",
            "opencode": "the provider already configured in OpenCode",
            "antigravity": "your Google AI Pro subscription",
        }[executor]
        console.print(
            f"Poseidon will call [bold]{label}[/bold], so phases run on {plan} "
            "without a separate Poseidon API key."
        )
        console.print(
            f"Make sure [bold]{binary}[/bold] is installed and logged in "
            f"(override the binary with [bold]{LOCAL_EXECUTOR_ENV_VARS[executor]}[/bold])."
        )

    console.print("Run [bold]poseidon doctor[/bold] to verify your setup.")


@models_app.command("list")
def models_list() -> None:
    """Show which model is assigned to each orchestration role."""
    _configure_utf8_output()

    try:
        manager = ConfigManager()
        routing = manager.get_model_routing()
    except ConfigError as exc:
        error_console.print(
            f"[bold red]Configuration error:[/bold red] {escape(str(exc))}"
        )
        raise typer.Exit(code=1) from None

    table = Table(
        title="🔱 Poseidon Model Routing",
        show_header=True,
        header_style="bold cyan",
    )
    table.add_column("Role", style="bold cyan", no_wrap=True)
    table.add_column("Model", style="green")
    table.add_column("Phases", style="yellow", no_wrap=True)

    table.add_row("planner", routing.planner, "0, 1a, 3, 4")
    table.add_row("coder", routing.coder, "2")
    table.add_row("reviewer", routing.reviewer, "1b")
    table.add_row("default", routing.default, "fallback")

    console = Console()
    console.print(table)

    if manager.config_path.is_file():
        source_suffix = " (global)" if manager.config_source == "global" else ""
        console.print(
            f"[dim]Source: {_display_path(manager.config_path)}{source_suffix}[/dim]"
        )
        roles = manager.load().get("roles") or {}
        executors = sorted({_effective_executor(settings) for settings in roles.values()})
        if executors and executors != ["api"]:
            labels = ", ".join(EXECUTOR_LABELS.get(name, name) for name in executors)
            console.print(
                f"[yellow]Executors:[/yellow] {labels}. "
                "Local CLIs choose their own model, so `model_routing` only "
                "applies to the API executor."
            )
    else:
        console.print(
            "[dim]No config.yaml found; showing built-in defaults. "
            "Run `poseidon config init` to customize.[/dim]"
        )


@models_app.command("check")
def models_check(
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Print machine-readable JSON on stdout."),
    ] = False,
    agents_dir: Annotated[
        Path | None,
        typer.Option(
            "--agents-dir",
            help="OpenCode agents directory (default: XDG config or ~/.config).",
        ),
    ] = None,
) -> None:
    """Validate OpenCode model references against the local catalog."""
    _configure_utf8_output()

    try:
        config = ConfigManager().load()
    except ConfigError as exc:
        detail = str(exc)
        if json_output:
            typer.echo(
                json.dumps({"ok": False, "error": "config-invalid", "detail": detail})
            )
        else:
            error_console.print(
                f"[bold red]Configuration error:[/bold red] {escape(detail)}"
            )
        raise typer.Exit(code=2) from None

    references = collect_references(config, agents_dir)
    if references:
        try:
            catalog = fetch_catalog()
        except CatalogUnavailable as exc:
            detail = str(exc)
            if json_output:
                typer.echo(
                    json.dumps(
                        {"ok": False, "error": "catalog-unavailable", "detail": detail}
                    )
                )
            else:
                error_console.print(f"[bold red]Error:[/bold red] {escape(detail)}")
            raise typer.Exit(code=2) from None
    else:
        catalog = ()

    result = evaluate(references, catalog)

    if json_output:
        payload = {
            "ok": result.invalid == 0,
            "catalog": result.catalog,
            "catalog_size": result.catalog_size,
            "checked": result.checked,
            "entries": [
                {
                    "source": entry.source,
                    "model": entry.model,
                    "status": entry.status,
                }
                for entry in result.entries
            ],
        }
        typer.echo(json.dumps(payload))
    elif not result.entries:
        Console().print(
            "No OpenCode model references to check.",
            markup=False,
            soft_wrap=True,
        )
    else:
        console = Console(highlight=False)
        for entry in result.entries:
            model = entry.model if entry.model is not None else "(unreadable)"
            console.print(
                f"{entry.source}  {model}  {entry.status}",
                markup=False,
                soft_wrap=True,
            )
        console.print(
            f"catalog={result.catalog} models={result.catalog_size} "
            f"checked={result.checked}",
            markup=False,
            soft_wrap=True,
        )

    if result.invalid:
        raise typer.Exit(code=1)


def _configure_utf8_output() -> None:
    """Avoid Unicode failures on legacy Windows consoles."""
    configure_utf8_output()


def _display_path(path: Path) -> str:
    """Return a repository-relative POSIX path when possible."""
    try:
        return path.relative_to(Path.cwd()).as_posix()
    except ValueError:
        return path.as_posix()


def _version_callback(value: bool) -> None:
    """Print the version and exit before any command runs."""
    if not value:
        return
    typer.echo(f"poseidon {get_version()}")
    raise typer.Exit()


def _discover_specs() -> list[Path]:
    """Return every ``*.spec.md`` file in the local specs directory."""
    specs_dir = get_working_dir() / "specs"
    if not specs_dir.is_dir():
        return []
    return sorted(specs_dir.glob("*.spec.md"), key=lambda path: path.name.lower())


def _resolve_spec_default(spec: str | None, console: Console) -> str | None:
    """Use the only available spec when --spec was omitted."""
    if spec:
        return spec
    candidates = _discover_specs()
    if len(candidates) != 1:
        return None
    detected = _display_path(candidates[0])
    console.print(f"ℹ️ Auto-detected spec: {detected}", markup=False)
    return detected


def _ask_question(question) -> object:
    """Ask a questionary prompt and abort cleanly when it is cancelled."""
    answer = question.ask()
    if answer is None:
        error_console.print("[yellow]Cancelled.[/yellow]")
        raise typer.Exit(code=1)
    return answer


def _current_executor(existing: dict[str, Any]) -> str:
    """Return the executor already configured for the default role, if any."""
    roles = existing.get("roles") or {}
    default_role = existing.get("default_role")
    ordered = list(roles)
    if default_role in roles:
        ordered.insert(0, ordered.pop(ordered.index(default_role)))
    for role_name in ordered:
        settings = roles.get(role_name) or {}
        executor = settings.get("executor")
        if executor in EXECUTOR_LABELS:
            return str(executor)
    return "api"


def _effective_executor(settings: dict[str, Any] | None) -> str:
    """Mirror ConfigManager.resolve: ``runtime`` overrides ``executor``."""
    data = settings or {}
    return str(data.get("runtime") or data.get("executor") or "api")


def _prompt_executor(current: str) -> str:
    """Ask how phases should run, defaulting to the configured executor."""
    choices = [
        questionary.Choice(title=label, value=value)
        for label, value in _EXECUTOR_CHOICES
    ]
    return str(
        _ask_question(
            questionary.select(
                "How should Poseidon run the phases?",
                choices=choices,
                default=current,
            )
        )
    )


def _bind_roles_to_executor(
    roles: dict[str, Any], executor: str
) -> dict[str, Any]:
    """Point every role at ``executor`` and drop settings that cannot apply.

    API model identifiers (for example ``nvidia_nim/...``) must not leak into a
    local CLI command, and herdr-specific keys would silently change behaviour.
    """
    bound: dict[str, Any] = {}
    for role_name, settings in roles.items():
        role_settings = dict(settings or {})
        role_settings["executor"] = executor
        # `runtime` wins over `executor` in ConfigManager.resolve, so a stale
        # `runtime: herdr` would silently override the choice made here.
        for key in ("runtime", "agent", "herdr"):
            role_settings.pop(key, None)
        if executor != "api":
            role_settings.pop("model", None)
        bound[role_name] = role_settings
    return bound


def _prompt_model(role_label: str, current: str) -> str:
    """Ask for a model, offering NVIDIA NIM suggestions plus free-text entry."""
    choices = [
        questionary.Choice(title=label, value=value)
        for label, value in _MODEL_SUGGESTIONS
    ]
    suggested_values = {value for _, value in _MODEL_SUGGESTIONS}
    if current and current not in suggested_values:
        choices.insert(0, questionary.Choice(f"{current} (current)", value=current))
    choices.append(questionary.Choice("Custom model...", value=_CUSTOM_MODEL))

    selected = str(
        _ask_question(
            questionary.select(
                f"{role_label} model:",
                choices=choices,
                default=current or None,
            )
        )
    )
    if selected != _CUSTOM_MODEL:
        return selected

    custom = str(
        _ask_question(
            questionary.text("Model identifier:", default=current)
        )
    ).strip()
    if not custom:
        error_console.print(
            "[bold red]Error:[/bold red] [red]A model identifier is required.[/red]"
        )
        raise typer.Exit(code=1)
    return custom


def _wizard_defaults(
    phase: str | None,
    spec: str | None,
    role: str | None,
) -> tuple[str, str | None, str]:
    """Collect phase, spec, and role for the interactive run wizard."""
    phase_choices = [
        questionary.Choice(f"{phase_id} — {label}", value=phase_id)
        for phase_id, label, _ in _PHASES
    ]
    default_phase = phase if any(phase_id == phase for phase_id, _, _ in _PHASES) else None
    selected_phase = str(
        _ask_question(
            questionary.select("Phase:", choices=phase_choices, default=default_phase)
        )
    )

    selected_spec: str | None = None
    if selected_phase in _SPEC_PHASES:
        candidates = _discover_specs()
        if candidates:
            choices = [_display_path(path) for path in candidates]
            if spec and spec in choices:
                default_spec = spec
            else:
                default_spec = choices[0] if len(choices) == 1 else None
            selected_spec = str(
                _ask_question(
                    questionary.select("Spec:", choices=choices, default=default_spec)
                )
            )
        else:
            selected_spec = str(
                _ask_question(questionary.text("Spec path:"))
            ).strip()
            if not selected_spec:
                error_console.print(
                    "[bold red]Error:[/bold red] [red]A spec path is required "
                    "for this phase.[/red]"
                )
                raise typer.Exit(code=1)

    try:
        configured_default = ConfigManager().default_role
    except ConfigError:
        configured_default = ConfigManager.DEFAULT_ROLE
    default_role = (
        role
        if role in _WIZARD_ROLES
        else configured_default
        if configured_default in _WIZARD_ROLES
        else "tester"
    )
    selected_role = str(
        _ask_question(
            questionary.select("Role:", choices=list(_WIZARD_ROLES), default=default_role)
        )
    )
    return selected_phase, selected_spec, selected_role


@app.callback()
def cli(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            help="Show the Poseidon version and exit.",
            callback=_version_callback,
            is_eager=True,
        ),
    ] = False,
) -> None:
    """Orchestrate Keel Nav phases without keeping state between runs."""


@app.command("run")
def run_phase(
    phase: Annotated[
        str | None,
        typer.Option(
            "--phase",
            help="Phase or alias; for example: 1a, spec, 1b, goldfish, 2, tdd.",
        ),
    ] = None,
    spec: Annotated[
        str | None,
        typer.Option(
            "--spec",
            help="Path to the spec Markdown; auto-detected when only one exists.",
        ),
    ] = None,
    context: Annotated[
        str | None,
        typer.Option(
            "--context",
            help="Path to a context Markdown; injected before the spec.",
        ),
    ] = None,
    model: Annotated[
        str | None,
        typer.Option(
            "--model",
            help="LiteLLM model; required only when executor='api'.",
        ),
    ] = None,
    executor: Annotated[
        str | None,
        typer.Option(
            "--executor",
            help="Executor: api, antigravity, claude-code, codex, opencode, or herdr.",
        ),
    ] = None,
    role: Annotated[
        str | None,
        typer.Option("--role", help="Agent role from config.yaml."),
    ] = None,
    herdr_agent: Annotated[
        str | None,
        typer.Option("--herdr-agent", help="Agent used when executor is herdr."),
    ] = None,
    debug: Annotated[
        bool,
        typer.Option(
            "--debug/--no-debug",
            help="Enable JSON-RPC and terminal debug output.",
        ),
    ] = False,
    resume: Annotated[
        str | None,
        typer.Option(
            "--resume",
            help="Resume a previous session (Herdr terminal ID or API session file).",
        ),
    ] = None,
    interactive: Annotated[
        bool,
        typer.Option(
            "-i",
            "--interactive",
            help="Launch the interactive wizard to choose phase, spec, and role.",
        ),
    ] = False,
    force: Annotated[
        bool,
        typer.Option(
            "--force",
            help="Allow another Goldfish audit after the round limit.",
        ),
    ] = False,
    approved_by: Annotated[
        str | None,
        typer.Option(
            "--approved-by",
            help="Navigator authorizing a Goldfish audit-limit override.",
        ),
    ] = None,
    override_reason: Annotated[
        str | None,
        typer.Option(
            "--override-reason",
            help="Reason recorded for a Goldfish audit-limit override.",
        ),
    ] = None,
    scope_gate: Annotated[
        str | None,
        typer.Option(
            "--scope-gate",
            help="Opt-in write scope gate: off, observe, or enforce.",
        ),
    ] = None,
    test_command: Annotated[
        str | None,
        typer.Option(
            "--test-command",
            help="Command run to verify TDD evidence; overrides spec test_command.",
        ),
    ] = None,
    allow_unverified_tdd: Annotated[
        bool,
        typer.Option(
            "--allow-unverified-tdd",
            help="Allow unverified TDD evidence with --approved-by NAME.",
        ),
    ] = False,
    verify_only: Annotated[
        bool,
        typer.Option(
            "--verify-only",
            help="Verify Phase 2 TDD evidence directly without invoking an LLM executor.",
        ),
    ] = False,
    json_output: Annotated[
        bool,
        typer.Option(
            "--json",
            help="Emit canonical schema-v1 JSON on stdout (non-interactive; progress to stderr).",
        ),
    ] = False,
) -> None:
    """Execute a phase through LiteLLM or a local CLI."""
    _configure_utf8_output()

    if json_output:
        _run_phase_json(
            phase=phase,
            spec=spec,
            context=context,
            model=model,
            executor=executor,
            role=role,
            herdr_agent=herdr_agent,
            debug=debug,
            resume=resume,
            interactive=interactive,
            force=force,
            approved_by=approved_by,
            override_reason=override_reason,
            scope_gate=scope_gate,
            test_command=test_command,
            allow_unverified_tdd=allow_unverified_tdd,
            verify_only=verify_only,
        )
        return

    if verify_only:
        detail = _check_verify_only_preconditions(
            phase=phase,
            interactive=interactive,
            resume=resume,
            allow_unverified_tdd=allow_unverified_tdd,
            scope_gate=scope_gate,
            executor=executor,
        )
        if detail is not None:
            error_console.print(f"[bold red]Error:[/bold red] {escape(detail)}")
            raise typer.Exit(code=2)

    load_dotenv()

    if not verify_only:
        if resume is not None and not phase:
            phase = "0"
        elif interactive or not phase:
            phase, spec, role = _wizard_defaults(phase, spec, role)

    _run_phase_plain(
        phase=phase or "2",
        spec=spec,
        context=context,
        model=model,
        executor=executor,
        role=role,
        herdr_agent=herdr_agent,
        debug=debug,
        resume=resume,
        force=force,
        approved_by=approved_by,
        override_reason=override_reason,
        scope_gate=scope_gate,
        test_command=test_command,
        allow_unverified_tdd=allow_unverified_tdd,
        verify_only=verify_only,
    )


def _check_verify_only_preconditions(
    *,
    phase: str | None,
    interactive: bool,
    resume: str | None,
    allow_unverified_tdd: bool,
    scope_gate: str | None,
    executor: str | None,
) -> str | None:
    if interactive:
        return "--verify-only cannot be combined with --interactive"
    if canonical_phase_for_output(phase) != "2":
        return "--verify-only requires --phase 2"
    if resume is not None:
        return "--verify-only cannot be combined with --resume"
    if allow_unverified_tdd:
        return "--verify-only cannot be combined with --allow-unverified-tdd"
    if scope_gate not in (None, "off"):
        return "--verify-only cannot be combined with --scope-gate"
    if executor is not None and executor.strip().lower() not in VALID_EXECUTORS:
        return "invalid --executor value"
    return None


def _run_phase_plain(
    *,
    phase: str,
    spec: str | None,
    context: str | None,
    model: str | None,
    executor: str | None,
    role: str | None,
    herdr_agent: str | None,
    debug: bool,
    resume: str | None,
    force: bool,
    approved_by: str | None,
    override_reason: str | None,
    scope_gate: str | None,
    test_command: str | None,
    allow_unverified_tdd: bool,
    verify_only: bool = False,
) -> None:
    """Shared non-JSON phase execution body used by ``run`` and ``audit``."""
    # Imported here so unrelated commands do not pay litellm's startup cost.
    from poseidon.core import PhaseRunner

    console = Console()
    spec = _resolve_spec_default(spec, console)

    try:
        execution = ConfigManager().resolve(
            phase=phase,
            role=role,
            cli_executor=executor,
            cli_model=model,
        )
    except ConfigError as exc:
        error_console.print(f"[bold red]Configuration error:[/bold red] {escape(str(exc))}")
        raise typer.Exit(code=1) from None

    executor = execution.executor
    model = execution.model
    selected_herdr_agent = herdr_agent or execution.agent

    try:
        herdr_delegator = (
            HerdrDelegator.from_settings(execution.herdr, debug=debug)
            if executor == "herdr"
            else None
        )
        local_delegator = (
            LocalCLIDelegator(
                timeout_seconds=(
                    execution.timeout_seconds
                    if execution.timeout_seconds is not None
                    else 300.0
                ),
                auto_approve=execution.auto_approve,
            )
            if (execution.timeout_seconds is not None or execution.auto_approve)
            and executor != "herdr"
            else None
        )
        config_manager = ConfigManager()
        model_routing = config_manager.get_model_routing()
        runner = PhaseRunner(
            delegator=local_delegator,
            herdr_delegator=herdr_delegator,
            model_routing=model_routing,
        )
        if resume is not None:
            if executor == "herdr":
                if PhaseRunner._canonical_phase_id(phase) == "1b":
                    raise InputValidationError(
                        "Phase 1b (goldfish) cannot be resumed because blind "
                        "audits require a fresh session."
                    )
                content = herdr_delegator.resume(resume)
                runner.console.print(Markdown(content))
                return
            elif executor == "api":
                # API session resume - delegate to PhaseRunner with session file
                runner.run(
                    phase=phase,
                    spec_path=spec,
                    model_name=model,
                    context_path=context,
                    executor=executor,
                    herdr_agent=selected_herdr_agent,
                    resume_session=resume,
                    force=force,
                    approved_by=approved_by,
                    override_reason=override_reason,
                    scope_gate=scope_gate,
                    test_command=test_command,
                    allow_unverified_tdd=allow_unverified_tdd,
                )
                return
            else:
                error_console.print(
                    "[bold red]Error:[/bold red] "
                    "[red]--resume only supported for herdr and api executors.[/red]"
                )
                raise typer.Exit(code=1)
        runner.run(
            phase=phase,
            spec_path=spec,
            model_name=model,
            context_path=context,
            executor=executor,
            herdr_agent=selected_herdr_agent,
            force=force,
            approved_by=approved_by,
            override_reason=override_reason,
            scope_gate=scope_gate,
            test_command=test_command,
            allow_unverified_tdd=allow_unverified_tdd,
            verify_only=verify_only,
        )
    except GateError as exc:
        error_console.print(str(exc), style="bold red", markup=False)
        raise typer.Exit(code=1) from None
    except PoseidonError as exc:
        error_console.print(f"[bold red]Error:[/bold red] [red]{escape(str(exc))}[/red]")
        raise typer.Exit(code=1) from None


@app.command("audit")
def audit_command(
    spec: Annotated[
        str | None,
        typer.Option(
            "--spec",
            help=(
                "Path to the spec Markdown to audit "
                "(auto-detected only when specs/ has exactly one *.spec.md)."
            ),
        ),
    ] = None,
    executor: Annotated[
        str | None,
        typer.Option(
            "--executor",
            help="Executor: api, antigravity, claude-code, codex, opencode, or herdr.",
        ),
    ] = None,
    model: Annotated[
        str | None,
        typer.Option(
            "--model",
            help="LiteLLM or local CLI model identifier.",
        ),
    ] = None,
    role: Annotated[
        str | None,
        typer.Option("--role", help="Agent role from config.yaml."),
    ] = None,
    herdr_agent: Annotated[
        str | None,
        typer.Option("--herdr-agent", help="Agent used when executor is herdr."),
    ] = None,
    debug: Annotated[
        bool,
        typer.Option(
            "--debug/--no-debug",
            help="Enable JSON-RPC and terminal debug output.",
        ),
    ] = False,
    force: Annotated[
        bool,
        typer.Option(
            "--force",
            help="Allow another Goldfish audit after the round limit.",
        ),
    ] = False,
    approved_by: Annotated[
        str | None,
        typer.Option(
            "--approved-by",
            help="Navigator authorizing a Goldfish audit-limit override.",
        ),
    ] = None,
    override_reason: Annotated[
        str | None,
        typer.Option(
            "--override-reason",
            help="Reason recorded for a Goldfish audit-limit override.",
        ),
    ] = None,
    preflight: Annotated[
        bool,
        typer.Option(
            "--preflight",
            help=(
                "Run offline deterministic spec preflight checks without "
                "invoking an LLM or consuming an audit round."
            ),
        ),
    ] = False,
    json_output: Annotated[
        bool,
        typer.Option(
            "--json",
            help=(
                "Emit canonical schema-v1 JSON on stdout "
                "(non-interactive; progress to stderr)."
            ),
        ),
    ] = False,
) -> None:
    """Run a non-interactive Phase 1b (Goldfish) blind spec audit."""
    _configure_utf8_output()

    def _fail_invalid_args(detail: str) -> None:
        if json_output:
            _emit_run_json_and_exit(
                build_run_payload(
                    ok=False,
                    exit_code=2,
                    phase="1b",
                    executor=None,
                    model=None,
                    spec=None,
                    spec_status=None,
                    verdict=None,
                    gate="blocked",
                    next_action="none",
                    blockers=[],
                    requires_navigator_approval=False,
                    artifacts=[],
                    run_id=None,
                    duration_seconds=0.0,
                    usage=None,
                    error="invalid-arguments",
                    detail=detail,
                )
            )
            return
        error_console.print(f"[bold red]Error:[/bold red] {escape(detail)}")
        raise typer.Exit(code=2)

    # Strict pre-checks BEFORE load_dotenv, ConfigManager, auto-detect, or PhaseRunner.
    if preflight and force:
        _fail_invalid_args("--preflight cannot be combined with --force")
        return

    if executor is not None and executor.strip().lower() not in VALID_EXECUTORS:
        _fail_invalid_args("invalid --executor value")
        return

    if spec is not None and not spec.strip():
        _fail_invalid_args("--spec must not be blank")
        return

    root = get_working_dir().resolve()
    if spec is None:
        candidates = _discover_specs()
        if len(candidates) != 1:
            _fail_invalid_args(
                "audit requires --spec when specs/ does not contain exactly one spec"
            )
            return
        candidate_str = str(candidates[0])
    else:
        candidate_str = spec

    resolved_spec, spec_err = resolve_confined_spec(candidate_str, root)
    if spec_err is not None or resolved_spec is None:
        _fail_invalid_args(build_status_error_payload(spec_err or "spec-not-found")["detail"])
        return

    if preflight:
        from poseidon.goldfish_contract import probe_spec_preflight
        from poseidon.run_output import sanitize_run_detail

        started = time.monotonic()
        errors, warnings = probe_spec_preflight(resolved_spec, root=root)
        elapsed = round(max(0.0, time.monotonic() - started), 3)
        spec_rel = resolved_spec.relative_to(root).as_posix()
        if json_output:
            for warning in warnings:
                error_console.print(f"Warning: {escape(warning)}")
            if errors:
                _emit_run_json_and_exit(
                    build_run_payload(
                        ok=False,
                        exit_code=1,
                        phase="1b",
                        executor=None,
                        model=None,
                        spec=spec_rel,
                        spec_status=None,
                        verdict=None,
                        gate="blocked",
                        next_action="none",
                        blockers=[],
                        requires_navigator_approval=False,
                        artifacts=[],
                        run_id=None,
                        duration_seconds=elapsed,
                        usage=None,
                        error="invalid-input",
                        detail=sanitize_run_detail("; ".join(errors)),
                    )
                )
                return
            spec_status, gate, next_action, blockers, requires_nav = (
                _post_run_spec_state(spec_rel, root)
            )
            _emit_run_json_and_exit(
                build_run_payload(
                    ok=True,
                    exit_code=0,
                    phase="1b",
                    executor=None,
                    model=None,
                    spec=spec_rel,
                    spec_status=spec_status,
                    verdict=None,
                    gate=gate,
                    next_action=next_action,
                    blockers=blockers,
                    requires_navigator_approval=requires_nav,
                    artifacts=[],
                    run_id=None,
                    duration_seconds=elapsed,
                    usage=None,
                    error=None,
                    detail=None,
                )
            )
            return

        if errors:
            for err in errors:
                error_console.print(f"[bold red]Error:[/bold red] {escape(err)}")
            for warning in warnings:
                error_console.print(f"[yellow]Warning:[/yellow] {escape(warning)}")
            raise typer.Exit(code=1)

        out_console = Console()
        out_console.print(f"Preflight OK: {spec_rel}", markup=False)
        for warning in warnings:
            out_console.print(f"Warning: {warning}", markup=False)
        return

    if json_output:
        _run_phase_json(
            phase="1b",
            spec=spec,
            context=None,
            model=model,
            executor=executor,
            role=role,
            herdr_agent=herdr_agent,
            debug=debug,
            resume=None,
            interactive=False,
            force=force,
            approved_by=approved_by,
            override_reason=override_reason,
            scope_gate=None,
            test_command=None,
            allow_unverified_tdd=False,
        )
        return

    load_dotenv()
    _run_phase_plain(
        phase="1b",
        spec=spec,
        context=None,
        model=model,
        executor=executor,
        role=role,
        herdr_agent=herdr_agent,
        debug=debug,
        resume=None,
        force=force,
        approved_by=approved_by,
        override_reason=override_reason,
        scope_gate=None,
        test_command=None,
        allow_unverified_tdd=False,
    )


def _emit_run_json_and_exit(payload: dict[str, Any]) -> None:
    typer.echo(render_run_json(payload), nl=False)
    exit_code = int(payload["exit_code"])
    if exit_code != 0:
        raise typer.Exit(code=exit_code)


def _post_run_spec_state(
    spec_rel: str | None, root: Path
) -> tuple[str | None, str, str, list[str], bool]:
    if spec_rel is None:
        return None, "pass", "none", [], False
    resolved, err = resolve_confined_spec(spec_rel, root)
    if err is not None or resolved is None:
        return None, "pass", "none", [], False
    entry = spec_status_entry(collect_spec_info(resolved, root))
    return (
        str(entry["status"]),
        str(entry["gate"]),
        str(entry["next_action"]),
        list(entry["blockers"]),
        bool(entry["requires_navigator_approval"]),
    )


def _run_phase_json(
    *,
    phase: str | None,
    spec: str | None,
    context: str | None,
    model: str | None,
    executor: str | None,
    role: str | None,
    herdr_agent: str | None,
    debug: bool,
    resume: str | None,
    interactive: bool,
    force: bool,
    approved_by: str | None,
    override_reason: str | None,
    scope_gate: str | None,
    test_command: str | None,
    allow_unverified_tdd: bool,
    verify_only: bool = False,
) -> None:
    """Non-interactive ``poseidon run --json`` execution path (US-047)."""
    root = get_working_dir().resolve()
    phase_out = canonical_phase_for_output(phase)

    def _error_payload(
        *,
        error_code: str,
        exit_code: int,
        detail: str,
        resolved_phase: str | None = phase_out,
        resolved_executor: str | None = None,
        resolved_model: str | None = None,
        effective_spec: str | None = spec,
        run_id: str | None = None,
        duration_seconds: float = 0.0,
        usage: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return build_run_payload(
            ok=False,
            exit_code=exit_code,
            phase=resolved_phase,
            executor=resolved_executor,
            model=resolved_model,
            spec=confined_relative_posix(effective_spec, root),
            spec_status=None,
            verdict=None,
            gate="blocked",
            next_action="none",
            blockers=[],
            requires_navigator_approval=False,
            artifacts=[],
            run_id=run_id,
            duration_seconds=duration_seconds,
            usage=usage,
            error=error_code,
            detail=detail,
        )

    # Strict pre-checks BEFORE load_dotenv, wizard, ConfigManager, or spec auto-detect.
    if interactive:
        _emit_run_json_and_exit(
            _error_payload(
                error_code="invalid-arguments",
                exit_code=2,
                detail="--json cannot be combined with --interactive",
            )
        )
        return

    if phase is None or not phase.strip():
        _emit_run_json_and_exit(
            _error_payload(
                error_code="invalid-arguments",
                exit_code=2,
                detail="--json requires --phase",
                resolved_phase=None,
            )
        )
        return

    if verify_only:
        verify_err = _check_verify_only_preconditions(
            phase=phase,
            interactive=False,
            resume=resume,
            allow_unverified_tdd=allow_unverified_tdd,
            scope_gate=scope_gate,
            executor=executor,
        )
        if verify_err is not None:
            _emit_run_json_and_exit(
                _error_payload(
                    error_code="invalid-arguments",
                    exit_code=2,
                    detail=verify_err,
                )
            )
            return

    if executor is not None and executor.strip().lower() not in VALID_EXECUTORS:
        _emit_run_json_and_exit(
            _error_payload(
                error_code="invalid-arguments",
                exit_code=2,
                detail="invalid --executor value",
            )
        )
        return

    load_dotenv()

    try:
        config_manager = ConfigManager()
        execution = config_manager.resolve(
            phase=phase,
            role=role,
            cli_executor=executor,
            cli_model=model,
        )
        model_routing = config_manager.get_model_routing()
    except ConfigError:
        _emit_run_json_and_exit(
            _error_payload(
                error_code="config-invalid",
                exit_code=2,
                detail="invalid config.yaml",
            )
        )
        return

    resolved_executor = execution.executor
    resolved_model = execution.model
    selected_herdr_agent = herdr_agent or execution.agent
    run_console = Console(stderr=True)
    spec = _resolve_spec_default(spec, run_console)

    # Imported here so unrelated commands do not pay litellm's startup cost.
    from poseidon.core import PhaseRunner

    runner: Any = None
    resume_started: float | None = None
    try:
        herdr_delegator = (
            HerdrDelegator.from_settings(execution.herdr, debug=debug)
            if resolved_executor == "herdr"
            else None
        )
        if herdr_delegator is not None:
            herdr_delegator.console = run_console
        local_delegator = (
            LocalCLIDelegator(
                timeout_seconds=(
                    execution.timeout_seconds
                    if execution.timeout_seconds is not None
                    else 300.0
                ),
                auto_approve=execution.auto_approve,
            )
            if (execution.timeout_seconds is not None or execution.auto_approve)
            and resolved_executor != "herdr"
            else None
        )
        runner = PhaseRunner(
            console=run_console,
            delegator=local_delegator,
            herdr_delegator=herdr_delegator,
            model_routing=model_routing,
        )

        if resume is not None:
            if resolved_executor == "herdr":
                if phase_out == "1b":
                    raise InputValidationError(
                        "Phase 1b (goldfish) cannot be resumed because blind "
                        "audits require a fresh session."
                    )
                resume_started = time.monotonic()
                content = herdr_delegator.resume(resume)
                elapsed = round(max(0.0, time.monotonic() - resume_started), 3)
                runner.console.print(Markdown(content))
                spec_rel = confined_relative_posix(spec, root)
                (
                    spec_status,
                    gate,
                    next_action,
                    blockers,
                    requires_nav,
                ) = _post_run_spec_state(spec_rel, root)
                _emit_run_json_and_exit(
                    build_run_payload(
                        ok=True,
                        exit_code=0,
                        phase=phase_out,
                        executor=resolved_executor,
                        model=resolved_model,
                        spec=spec_rel,
                        spec_status=spec_status,
                        verdict=None,
                        gate=gate,
                        next_action=next_action,
                        blockers=blockers,
                        requires_navigator_approval=requires_nav,
                        artifacts=[],
                        run_id=None,
                        duration_seconds=elapsed,
                        usage=None,
                        error=None,
                        detail=None,
                    )
                )
                return
            if resolved_executor == "api":
                runner.run(
                    phase=phase,
                    spec_path=spec,
                    model_name=resolved_model,
                    context_path=context,
                    executor=resolved_executor,
                    herdr_agent=selected_herdr_agent,
                    resume_session=resume,
                    force=force,
                    approved_by=approved_by,
                    override_reason=override_reason,
                    scope_gate=scope_gate,
                    test_command=test_command,
                    allow_unverified_tdd=allow_unverified_tdd,
                )
            else:
                raise InputValidationError(
                    "--resume only supported for herdr and api executors."
                )
        else:
            runner.run(
                phase=phase,
                spec_path=spec,
                model_name=resolved_model,
                context_path=context,
                executor=resolved_executor,
                herdr_agent=selected_herdr_agent,
                force=force,
                approved_by=approved_by,
                override_reason=override_reason,
                scope_gate=scope_gate,
                test_command=test_command,
                allow_unverified_tdd=allow_unverified_tdd,
                verify_only=verify_only,
            )
    except Exception as exc:
        if isinstance(exc, (CompletionError, DelegationError)):
            run_console.print(
                f"[bold red]Error:[/bold red] {escape(str(exc))}"
            )
        error_code, exit_code, detail = classify_run_error(exc)
        last = getattr(runner, "last_run_result", None) if runner is not None else None
        if isinstance(last, dict):
            err_phase = str(last.get("phase") or phase_out or "") or None
            err_executor = str(last.get("executor") or resolved_executor)
            err_model = last.get("model")
            err_run_id = last.get("run_id")
            err_duration = float(last.get("duration_seconds") or 0.0)
            err_usage = last.get("usage")
        else:
            err_phase = phase_out
            err_executor = resolved_executor
            err_model = resolved_model
            err_run_id = None
            err_duration = (
                round(max(0.0, time.monotonic() - resume_started), 3)
                if resume_started is not None
                else 0.0
            )
            err_usage = None
        _emit_run_json_and_exit(
            _error_payload(
                error_code=error_code,
                exit_code=exit_code,
                detail=detail,
                resolved_phase=err_phase,
                resolved_executor=err_executor,
                resolved_model=err_model,
                effective_spec=spec,
                run_id=err_run_id,
                duration_seconds=err_duration,
                usage=err_usage,
            )
        )
        return

    last = getattr(runner, "last_run_result", None) or {}
    final_phase = str(last.get("phase") or phase_out or "") or None
    final_executor = str(last.get("executor") or resolved_executor)
    final_model = last.get("model", resolved_model)
    artifact_candidates = [
        last.get("artifact_path"),
        last.get("tdd_evidence_path"),
    ]
    artifacts = [
        rel
        for item in artifact_candidates
        if (rel := confined_relative_posix(item, root)) is not None
    ]
    artifact_rel = confined_relative_posix(last.get("artifact_path"), root)
    if final_phase == "1a" and artifact_rel and artifact_rel.endswith(".spec.md"):
        spec_rel = artifact_rel
    else:
        spec_rel = confined_relative_posix(spec, root)
    spec_status, gate, next_action, blockers, requires_nav = _post_run_spec_state(
        spec_rel, root
    )
    _emit_run_json_and_exit(
        build_run_payload(
            ok=True,
            exit_code=0,
            phase=final_phase,
            executor=final_executor,
            model=final_model,
            spec=spec_rel,
            spec_status=spec_status,
            verdict=last.get("verdict"),
            gate=gate,
            next_action=next_action,
            blockers=blockers,
            requires_navigator_approval=requires_nav,
            artifacts=artifacts,
            run_id=last.get("run_id"),
            duration_seconds=float(last.get("duration_seconds") or 0.0),
            usage=last.get("usage"),
            error=None,
            detail=None,
        )
    )


@app.command("clean")
def clean_command(
    audits: Annotated[
        bool,
        typer.Option(
            "--audits/--no-audits",
            help="Archive superseded Goldfish audit rounds.",
        ),
    ] = True,
    scratch: Annotated[
        bool,
        typer.Option(
            "--scratch/--no-scratch",
            help="Archive root-level agent scratch files.",
        ),
    ] = True,
    apply: Annotated[
        bool,
        typer.Option(
            "--apply",
            help="Move files; without it, only show the plan.",
        ),
    ] = False,
) -> None:
    """Archive superseded audits and scratch files under .poseidon/archive/."""
    _configure_utf8_output()
    console = Console()
    working_dir = get_working_dir()
    moves = []
    if audits:
        moves.extend(plan_audit_archive(working_dir / "specs"))
    if scratch:
        moves.extend(plan_scratch_archive(working_dir))

    if not moves:
        console.print("Nothing to clean.")
        return

    table = Table(title="🔱 Poseidon clean", show_header=True, header_style="bold cyan")
    table.add_column("File")
    table.add_column("Archive")
    table.add_column("Reason")
    for move in moves:
        table.add_row(str(move.source), str(move.destination), move.reason)
    console.print(table)

    if not apply:
        console.print(
            f"\nDry run: {len(moves)} file(s). Rerun with --apply to move them."
        )
        return

    applied = apply_moves(moves)
    console.print(
        f"✅ Archived {len(applied)} file(s) under "
        f"{working_dir / '.poseidon' / 'archive'}."
    )


# ---------------------------------------------------------------------------
# Workspace commands (US-004)
# ---------------------------------------------------------------------------


def _load_workspace_config() -> WorkspaceConfig:
    """Load and normalize workspace config from config.yaml."""
    from poseidon.config_manager import ConfigManager

    data = ConfigManager().load()
    raw = data.get("workspace")
    return WorkspaceConfig.normalize(raw)


@app.command("workspace")
def workspace_command(
    action: Annotated[
        str,
        typer.Argument(help="Action: init, export, check"),
    ],
    force: Annotated[
        bool,
        typer.Option("--force", help="Overwrite unowned regular files during export."),
    ] = False,
) -> None:
    """Manage the opt-in ICM/Obsidian workspace mirror (US-004)."""
    _configure_utf8_output()
    console = Console()

    try:
        config = _load_workspace_config()
    except (ConfigError, ValueError) as exc:
        error_console.print(
            f"[bold red]Configuration error:[/bold red] {escape(str(exc))}"
        )
        raise typer.Exit(code=1) from None

    if config.export == "none":
        console.print("workspace: export is 'none' — no operation")
        return

    if not config.root:
        error_console.print("[bold red]Error:[/bold red] workspace.root not configured")
        raise typer.Exit(code=1)

    repo_root = get_working_dir().resolve()

    try:
        manager = WorkspaceManager(config, repo_root=repo_root)
    except PoseidonError as e:
        error_console.print(f"[bold red]Error:[/bold red] {escape(str(e))}")
        raise typer.Exit(code=1) from None

    try:
        if action == "init":
            stats = manager.init()
            console.print(
                f"workspace: ok {config.root} (repo_root: {repo_root})"
            )
            _report_scaffold_skips(stats)

        elif action == "export":
            stats = manager.export(force=force)
            console.print(
                f"workspace: ok {config.root} (repo_root: {repo_root})"
            )
            _report_scaffold_skips(stats)
            if stats.stale_skipped:
                for msg in stats.stale_skipped:
                    error_console.print(f"skip: {escape(msg)}")
            if stats.unmapped_links:
                for msg in stats.unmapped_links:
                    error_console.print(f"unmapped: {escape(msg)}")
            if stats.omitted_links:
                for msg in stats.omitted_links:
                    error_console.print(f"omitted: {escape(msg)}")

        elif action == "check":
            errors = manager.check()
            if errors:
                for err in errors:
                    error_console.print(escape(err))
                raise typer.Exit(code=1)
            console.print(
                f"workspace: ok {config.root} (repo_root: {repo_root})"
            )

        else:
            error_console.print(
                f"[bold red]Error:[/bold red] Unknown workspace action: {action}"
            )
            raise typer.Exit(code=1)
    except PoseidonError as exc:
        error_console.print(f"[bold red]Error:[/bold red] {escape(str(exc))}")
        raise typer.Exit(code=1) from None


@app.command("snapshot")
def snapshot_command(
    action: str = typer.Argument(..., help="Action: create, list, diff, restore"),  # noqa: B008
    operands: list[str] = typer.Argument(None, help="Paths or snapshot ID"),  # noqa: B008
    content: bool = typer.Option(False, "--content", help="Include unified diffs (diff only)"),  # noqa: B008
    apply: bool = typer.Option(False, "--apply", help="Apply a restore plan (restore only)"),  # noqa: B008
) -> None:
    """Manage local content-addressed workspace snapshots (US-016/US-017)."""
    _configure_utf8_output()

    if content and action != "diff":
        print("snapshot: invalid flag: --content", file=sys.stderr)
        raise typer.Exit(code=1)
    if apply and action != "restore":
        print("snapshot: invalid flag: --apply", file=sys.stderr)
        raise typer.Exit(code=1)

    try:
        root = get_working_dir().resolve()
        operands = operands or []

        if action == "create":
            if not operands:
                print("snapshot: invalid arguments", file=sys.stderr)
                raise typer.Exit(code=1)
            ref = create_snapshot(root, operands)
            print(
                f"snapshot: {ref.snapshot_id} "
                f"({ref.file_count} files, {ref.total_bytes} bytes)"
            )

        elif action == "list":
            if operands:
                print("snapshot: invalid arguments", file=sys.stderr)
                raise typer.Exit(code=1)
            refs = list_snapshots(root)
            if not refs:
                print("no snapshots")
            else:
                for ref in refs:
                    print(
                        f"{ref.snapshot_id} {ref.file_count} files "
                        f"{ref.total_bytes} bytes"
                    )

        elif action == "diff":
            if len(operands) != 1:
                print("snapshot: invalid arguments", file=sys.stderr)
                raise typer.Exit(code=1)
            report = render_snapshot_diff(root, operands[0], content=content)
            print(report, end="")

        elif action == "restore":
            if len(operands) < 2:
                print("snapshot: invalid arguments", file=sys.stderr)
                raise typer.Exit(code=1)
            snapshot_id, paths = operands[0], operands[1:]
            plan = plan_rollback(root, snapshot_id, paths)
            if apply:
                plan = apply_rollback(root, plan)
            for operation in plan.operations:
                print(f"{operation.action.upper()} {operation.path}")
            print(f"{'applied' if apply else 'planned'}={len(plan.operations)}")

        else:
            print(f"snapshot: invalid action: {action}", file=sys.stderr)
            raise typer.Exit(code=1)

    except PoseidonError as exc:
        print(f"snapshot: {exc}", file=sys.stderr)
        raise typer.Exit(code=1) from None


def _report_scaffold_skips(stats) -> None:
    """Print scaffold skip diagnostics to stderr."""
    for msg in getattr(stats, "scaffold_skips", []):
        error_console.print(f"skip: {escape(msg)}")


@app.command("status")
def status_command(
    json_output: Annotated[
        bool,
        typer.Option(
            "--json",
            help="Emit deterministic schema-v1 JSON on stdout.",
        ),
    ] = False,
    spec: Annotated[
        str | None,
        typer.Option(
            "--spec",
            help="Inspect a single workspace-confined spec file.",
        ),
    ] = None,
) -> None:
    """Show phases, spec statuses, and the default role."""
    _configure_utf8_output()

    try:
        default_role = ConfigManager().default_role
    except ConfigError as exc:
        if json_output:
            typer.echo(
                render_status_json(build_status_error_payload("config-invalid")),
                nl=False,
            )
            raise typer.Exit(code=2) from None
        error_console.print(
            f"[bold red]Configuration error:[/bold red] {escape(str(exc))}"
        )
        raise typer.Exit(code=1) from None

    root = get_working_dir().resolve()
    if spec is not None:
        resolved_spec, error_code = resolve_confined_spec(spec, root)
        if error_code is not None or resolved_spec is None:
            error_payload = build_status_error_payload(
                error_code or "spec-not-found"
            )
            if json_output:
                typer.echo(render_status_json(error_payload), nl=False)
            else:
                error_console.print(
                    f"[bold red]Error:[/bold red] {escape(error_payload['detail'])}"
                )
            raise typer.Exit(code=2)
        specs = [resolved_spec]
    else:
        specs = _discover_specs()

    observability = observability_status(os.environ)
    phase_sources = [
        (phase_id, label, resolve_effective_skill(skill_file, root)[1])
        for phase_id, label, skill_file in _PHASES
    ]
    phase_entries = [
        {
            "id": phase_id,
            "label": label,
            "ready": source != "missing",
        }
        for phase_id, label, source in phase_sources
    ]
    spec_infos = [collect_spec_info(spec_path, root) for spec_path in specs]

    if json_output:
        payload = build_status_payload(
            default_role=default_role,
            observability=observability,
            phases=phase_entries,
            specs=spec_infos,
        )
        typer.echo(render_status_json(payload), nl=False)
        return

    table = Table(title="🔱 Poseidon Status", show_header=True, header_style="bold cyan")
    table.add_column("Type", no_wrap=True)
    table.add_column("Name", style="bold")
    table.add_column("Detail")

    table.add_row("Default role", default_role, "used when --role is omitted")
    table.add_row(
        "Observability",
        "environment",
        f"jsonl={'on' if observability.jsonl else 'off'} "
        f"traces={'on' if observability.traces else 'off'} "
        f"metrics={'on' if observability.metrics else 'off'}",
    )

    _phase_detail = {
        "local": "ready",
        "bundled": "ready (bundled)",
        "missing": "missing cold memory",
    }
    for phase_id, label, source in phase_sources:
        table.add_row(
            "Phase",
            f"{phase_id} — {label}",
            _phase_detail[source],
        )

    if not spec_infos:
        table.add_row("Spec", "—", "no specs found")
    for info in spec_infos:
        detail = (
            f"{info.status} · audits={info.audit_rounds}/3 · drift={info.drift}"
            f" · audit={info.audit_evidence}"
        )
        table.add_row("Spec", info.path, detail)

    Console().print(table)


@app.command("demo")
def demo_command() -> None:
    """Run an offline walkthrough that ends with a blocked gate."""
    from poseidon.demo import run_demo

    _configure_utf8_output()

    try:
        run_demo()
    except PoseidonError as exc:
        error_console.print(
            f"[bold red]Demo error:[/bold red] {escape(str(exc))}"
        )
        raise typer.Exit(code=1) from None


@app.command("tui")
def tui_command() -> None:
    """Launch the interactive Textual interface."""
    from poseidon.tui import PoseidonApp

    try:
        routing = ConfigManager().get_model_routing()
    except ConfigError as exc:
        error_console.print(
            f"[bold red]Configuration error:[/bold red] {escape(str(exc))}"
        )
        raise typer.Exit(code=1) from None

    PoseidonApp(model_routing=routing).run()


@app.command("doctor")
def doctor_command(
    strict: Annotated[
        bool,
        typer.Option(
            "--strict",
            help="Fail when local hygiene issues are found.",
        ),
    ] = False,
    security: Annotated[
        bool,
        typer.Option(
            "--security",
            help="Report executor, policy, workspace and credential posture.",
        ),
    ] = False,
) -> None:
    """Check environment health and report readiness."""
    _configure_utf8_output()
    load_dotenv()

    console = Console()
    table = Table(
        title="🩺 Poseidon Environment Doctor",
        show_header=True,
        header_style="bold cyan",
    )
    table.add_column("Check", style="bold")
    table.add_column("Status", justify="center")
    table.add_column("Detail")

    all_ok = True

    # 1. .meta-skills directory (unified local-first + bundled canonical fallback)
    working_dir = get_working_dir()
    meta_skills_dir = working_dir / ".meta-skills"
    resolved_skills = [
        resolve_effective_skill(name, working_dir)[1] for name in SKILL_FILES
    ]
    local_count = sum(1 for src in resolved_skills if src == "local")
    bundled_count = sum(1 for src in resolved_skills if src == "bundled")
    missing_count = sum(1 for src in resolved_skills if src == "missing")
    if missing_count > 0:
        table.add_row(
            ".meta-skills/",
            "[red]❌[/red]",
            f"Missing at {meta_skills_dir} ({missing_count} missing)",
        )
        all_ok = False
    elif local_count == len(SKILL_FILES):
        table.add_row(
            ".meta-skills/",
            "[green]✅[/green]",
            f"Found {local_count} local skill file(s)",
        )
    elif local_count > 0:
        table.add_row(
            ".meta-skills/",
            "[green]✅[/green]",
            f"Found {local_count} local + {bundled_count} bundled skill file(s)",
        )
    else:
        local_dir_exists = False
        try:
            local_dir_mode = os.lstat(meta_skills_dir).st_mode
            local_dir_exists = (
                not stat.S_ISLNK(local_dir_mode) and stat.S_ISDIR(local_dir_mode)
            )
        except OSError:
            local_dir_exists = False
        if local_dir_exists:
            detail = (
                f"Using {bundled_count} bundled canonical skill(s) "
                "(local .meta-skills/ has 0 canonical skills)"
            )
        else:
            detail = f"Using {bundled_count} bundled canonical skill(s)"
        table.add_row(
            ".meta-skills/",
            "[green]✅[/green]",
            detail,
        )

    # 2. templates/ directory (optional but recommended)
    templates_dir = working_dir / "templates"
    if templates_dir.is_dir():
        table.add_row(
            "templates/",
            "[green]✅[/green]",
            "Template directory found",
        )
    else:
        table.add_row(
            "templates/",
            "[dim]ℹ️[/dim]",
            "Optional: not found (some phases may need it)",
        )

    # 3. config.yaml
    config_path, config_source = resolve_effective_config(working_dir)
    configured_executors: set[str] = set()
    security_config: dict[str, Any] | None = {}
    if config_source != "missing":
        try:
            cm = ConfigManager(config_path)
            if config_source == "global":
                cm.config_source = "global"
            data = cm.load()
            security_config = data
            roles = data.get("roles") or {}
            configured_executors = {
                _effective_executor(settings) for settings in roles.values()
            }
            valid_msg = (
                "Valid global configuration loaded (global)"
                if config_source == "global"
                else "Valid configuration loaded"
            )
            table.add_row(
                "config.yaml",
                "[green]✅[/green]",
                valid_msg,
            )
        except ConfigError as exc:
            security_config = None
            invalid_prefix = (
                "Invalid (global):" if config_source == "global" else "Invalid:"
            )
            table.add_row(
                "config.yaml",
                "[red]❌[/red]",
                f"{invalid_prefix} {exc}",
            )
            all_ok = False
    else:
        table.add_row(
            "config.yaml",
            "[yellow]⚠️[/yellow]",
            "Not found (will use API executor defaults)",
        )

    if not configured_executors:
        configured_executors = {"api"}

    # 4. Herdr CLI (hc) — only required when a role uses the herdr executor.
    hc_path = shutil.which("hc")
    hc_required = "herdr" in configured_executors
    if hc_path:
        table.add_row(
            "hc (Herdr CLI)",
            "[green]✅[/green]",
            f"Found at {hc_path}",
        )
    elif hc_required:
        table.add_row(
            "hc (Herdr CLI)",
            "[red]❌[/red]",
            "Not in PATH but a role uses executor=herdr",
        )
        all_ok = False
    else:
        table.add_row(
            "hc (Herdr CLI)",
            "[dim]ℹ️[/dim]",
            "Optional — only needed for executor=herdr",
        )

    # 5. API Keys — required only when a role uses the API executor.
    api_keys = {
        "NVIDIA_NIM_API_KEY": "NVIDIA NIM",
        "OPENAI_API_KEY": "OpenAI",
        "ANTHROPIC_API_KEY": "Anthropic",
    }
    api_required = "api" in configured_executors
    local_executors = sorted(configured_executors & LOCAL_EXECUTORS)
    local_label = " / ".join(EXECUTOR_LABELS[name] for name in local_executors)
    for env_var, label in api_keys.items():
        if os.environ.get(env_var):
            detail = f"{env_var} is set"
            if not api_required:
                detail += f" (not needed with {local_label})"
            table.add_row(
                f"{label} API Key",
                "[green]✅[/green]" if api_required else "[dim]ℹ️[/dim]",
                detail,
            )
        elif api_required:
            table.add_row(
                f"{label} API Key",
                "[yellow]⚠️[/yellow]",
                f"{env_var} not set (needed for API executor)",
            )
        else:
            table.add_row(
                f"{label} API Key",
                "[dim]ℹ️[/dim]",
                f"{env_var} not needed with {local_label}",
            )

    # 6. Extended offline checks (US-007). Rows are appended before Hygiene and
    # never import, execute or contact the integrations being inspected.
    _STATUS_STYLES = {
        "pass": "[green]✅[/green]",
        "info": "[dim]ℹ️[/dim]",
        "fail": "[red]❌[/red]",
    }
    for check in extended_checks(
        working_dir,
        configured_executors,
        os.environ,
        which=shutil.which,
    ):
        table.add_row(
            check.name,
            _STATUS_STYLES[check.status],
            check.detail,
        )
        if check.status == "fail":
            all_ok = False

    # 6b. Opt-in security posture (US-015); informational rows never change
    # Doctor readiness or execute/probe the integrations being described.
    if security:
        for check in security_checks(
            security_config,
            os.environ,
            root=working_dir,
        ):
            table.add_row(
                check.name,
                _STATUS_STYLES[check.status],
                check.detail,
            )

    # 7. Local artifact hygiene
    audit_moves = plan_audit_archive(working_dir / "specs")
    scratch_moves = plan_scratch_archive(working_dir)
    if audit_moves or scratch_moves:
        table.add_row(
            "Hygiene",
            "[yellow]⚠️[/yellow]",
            f"{len(audit_moves)} old audit(s), {len(scratch_moves)} scratch "
            "file(s); run poseidon clean",
        )
        if strict:
            all_ok = False
    else:
        table.add_row(
            "Hygiene",
            "[green]✅[/green]",
            "No local artifacts to archive",
        )

    console.print(table)
    console.print()

    if all_ok:
        console.print(
            "[bold green]🎉 Your environment is ready for Poseidon![/bold green]"
        )
    else:
        console.print(
            "[bold red]⚠️ Please fix the issues above before running Poseidon.[/bold red]"
        )
        raise typer.Exit(code=1)


def _checks_error(code: str, detail: str) -> NoReturn:
    typer.echo(json.dumps({"ok": False, "error": code, "detail": detail}))
    raise typer.Exit(code=2)


def _read_manifest(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        _checks_error("manifest-invalid", f"cannot read manifest: {exc}")
    if not isinstance(data, dict):
        _checks_error("manifest-invalid", "manifest must be a JSON object")
    if not isinstance(data.get("run_id"), str) or not data["run_id"]:
        _checks_error("manifest-invalid", "manifest run_id must be a non-empty string")
    event_count = data.get("event_count")
    if (
        isinstance(event_count, bool)
        or not isinstance(event_count, int)
        or event_count < 0
    ):
        _checks_error(
            "manifest-invalid", "manifest event_count must be a non-negative integer"
        )
    return data


def _journal_events(
    run_id: str,
) -> tuple[list[dict[str, Any]] | None, str | None]:
    journal = get_working_dir() / ".poseidon" / "logs" / "poseidon.log.jsonl"
    try:
        lines = journal.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return None, "journal missing"
    events: list[dict[str, Any]] = []
    for line in lines:
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict) and event.get("run_id") == run_id:
            events.append(event)
    if not events:
        return None, "no events for run_id"
    return events, None


def _merge_manifest_result(results: list[CheckResult], problem: str) -> None:
    for index, result in enumerate(results):
        if result.id == "manifest":
            detail = f"{result.detail}; {problem}" if result.detail else problem
            results[index] = CheckResult("manifest", False, detail)
            return
    results.append(CheckResult("manifest", False, problem))


@checks_app.command("verify")
def checks_verify(
    spec: Annotated[Path, typer.Argument(help="Path to the .spec.md file.")],
    manifest_path: Annotated[
        Path | None,
        typer.Option("--manifest", help="Run manifest JSON produced by a run."),
    ] = None,
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Print machine-readable JSON on stdout."),
    ] = False,
) -> None:
    """Verify the checks sidecar that is a sibling of a spec."""
    _configure_utf8_output()

    try:
        checks_path = checks_path_for_spec(spec)
    except ChecksError as exc:
        _checks_error("checks-invalid", str(exc))

    if not spec.is_file():
        _checks_error("spec-missing", f"spec not found: {spec}")
    try:
        spec.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        _checks_error("spec-missing", f"spec not readable: {spec}")
    if not checks_path.is_file():
        _checks_error("checks-missing", f"checks file not found: {checks_path}")

    try:
        checks = load_checks(checks_path)
    except ChecksError as exc:
        _checks_error("checks-invalid", str(exc))

    manifest: dict[str, Any] | None = None
    events: list[dict[str, Any]] | None = None
    journal_problem: str | None = None
    if manifest_path is not None:
        manifest = _read_manifest(manifest_path)
        if manifest["event_count"] == 0:
            events = []
        else:
            events, journal_problem = _journal_events(manifest["run_id"])

    results = verify_checks(
        checks,
        root=get_working_dir(),
        spec_path=spec,
        manifest=manifest,
        events=events,
    )
    if journal_problem is not None:
        _merge_manifest_result(results, journal_problem)

    passed = sum(1 for result in results if result.ok)
    failed = len(results) - passed
    if json_output:
        payload = {
            "ok": failed == 0,
            "checks": [
                {"id": result.id, "ok": result.ok, "detail": result.detail}
                for result in results
            ],
            "passed": passed,
            "failed": failed,
        }
        typer.echo(json.dumps(payload))
    else:
        for result in results:
            if result.ok:
                typer.echo(f"PASS {result.id}")
            else:
                typer.echo(f"FAIL {result.id}: {result.detail}")
        typer.echo(f"checks={len(results)} passed={passed} failed={failed}")
    if failed:
        raise typer.Exit(code=1)


@lens_app.command("replay")
def lens_replay(
    run_ids: list[str] = typer.Argument(None, help="Exactly one RUN_ID"),  # noqa: B008
) -> None:
    """Print a recorded run, its evidence and its checks results."""
    _configure_utf8_output()
    run_ids = run_ids or []
    if len(run_ids) != 1:
        print("lens: invalid arguments", file=sys.stderr)
        raise typer.Exit(code=1)

    try:
        report = replay_report(get_working_dir().resolve(), run_ids[0])
        for line in report.lines:
            print(line)
    except PoseidonError as exc:
        print(f"lens: {exc}", file=sys.stderr)
        raise typer.Exit(code=1) from None
    if report.exit_code:
        raise typer.Exit(code=report.exit_code)


@lens_app.command("live")
def lens_live(
    run: Annotated[
        str | None, typer.Option("--run", help="Filter by exact run_id.")
    ] = None,
    from_start: Annotated[
        bool, typer.Option("--from-start", help="Process existing events first.")
    ] = False,
    count: Annotated[
        int, typer.Option("--count", help="Stop after N events; 0 runs forever.")
    ] = 0,
) -> None:
    """Follow the journal tail and print new events read-only."""
    _configure_utf8_output()
    if count < 0:
        print(f"lens: invalid count: {count}", file=sys.stderr)
        raise typer.Exit(code=1)

    try:
        root = get_working_dir().resolve()
        path = journal_path(root)
        if not path.is_file():
            raise PoseidonError("journal missing")
        offset = 0 if from_start else path.stat().st_size
        print(f"LIVE {run if run is not None else '*'}")
        printed = 0
        while True:
            events, offset = _tail_once(path, offset, run)
            for event in events:
                printed += 1
                print(format_event(printed, event))
                if count and printed >= count:
                    return
            time.sleep(_LENS_POLL_SECONDS)
    except KeyboardInterrupt:
        return
    except PoseidonError as exc:
        print(f"lens: {exc}", file=sys.stderr)
        raise typer.Exit(code=1) from None


def _emit_decision_error(
    *,
    command: str,
    error: str,
    detail: str,
    exit_code: int,
    json_output: bool,
) -> NoReturn:
    if json_output:
        payload = build_decision_payload(
            command=command,
            ok=False,
            exit_code=exit_code,
            spec=None,
            spec_status=None,
            verdict=None,
            gate="blocked",
            next_action="none",
            blockers=[],
            requires_navigator_approval=False,
            actor=None,
            reason=None,
            artifact=None,
            error=error,
            detail=detail,
        )
        sys.stdout.write(render_decision_json(payload))
    else:
        sys.stderr.write(f"Error: {detail}\n")
    raise typer.Exit(code=exit_code)


def _precheck_actor_and_text(
    *,
    command: str,
    raw_actor: str,
    actor_flag: str,
    raw_text: str | None,
    text_flag: str,
    json_output: bool,
) -> None:
    if any(ch in raw_actor for ch in ("\r", "\n", "\x00")):
        _emit_decision_error(
            command=command,
            error="invalid-arguments",
            detail=f"{actor_flag} contains invalid characters",
            exit_code=2,
            json_output=json_output,
        )
    if not raw_actor.strip():
        _emit_decision_error(
            command=command,
            error="invalid-arguments",
            detail=f"{actor_flag} must not be blank",
            exit_code=2,
            json_output=json_output,
        )
    if raw_text is not None and not raw_text.strip():
        _emit_decision_error(
            command=command,
            error="invalid-arguments",
            detail=f"{text_flag} must not be blank",
            exit_code=2,
            json_output=json_output,
        )


@app.command("approve")
def approve_command(
    spec: Annotated[
        str,
        typer.Option("--spec", help="Path to the audited spec file."),
    ],
    approved_by: Annotated[
        str,
        typer.Option("--approved-by", help="Navigator name recording approval."),
    ],
    reason: Annotated[
        str | None,
        typer.Option("--reason", help="Optional approval rationale."),
    ] = None,
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Emit canonical schema-v1 JSON on stdout."),
    ] = False,
) -> None:
    """Approve an audited spec (audited -> approved) offline."""
    _configure_utf8_output()
    _precheck_actor_and_text(
        command="approve",
        raw_actor=approved_by,
        actor_flag="--approved-by",
        raw_text=reason,
        text_flag="--reason",
        json_output=json_output,
    )
    root = get_working_dir().resolve()
    resolved, spec_err = resolve_confined_spec(spec, root)
    if spec_err is not None or resolved is None:
        err_code = spec_err or "spec-not-found"
        detail = build_status_error_payload(err_code)["detail"]
        _emit_decision_error(
            command="approve",
            error=err_code,
            detail=detail,
            exit_code=2,
            json_output=json_output,
        )
    try:
        result = approve_spec(
            resolved,
            approved_by=approved_by,
            reason=reason,
            root=root,
        )
    except InputValidationError as exc:
        _emit_decision_error(
            command="approve",
            error="invalid-arguments",
            detail=str(exc),
            exit_code=2,
            json_output=json_output,
        )
    except GateError as exc:
        _emit_decision_error(
            command="approve",
            error="gate-blocked",
            detail=sanitize_run_detail(str(exc)),
            exit_code=1,
            json_output=json_output,
        )
    except IllegalTransitionError as exc:
        _emit_decision_error(
            command="approve",
            error="illegal-transition",
            detail=sanitize_run_detail(str(exc)),
            exit_code=1,
            json_output=json_output,
        )
    except ArtifactSaveError as exc:
        _emit_decision_error(
            command="approve",
            error="artifact-save-failed",
            detail=sanitize_run_detail(str(exc)),
            exit_code=1,
            json_output=json_output,
        )
    if json_output:
        payload = build_decision_payload(
            command="approve",
            ok=True,
            exit_code=0,
            spec=result["path"],
            spec_status=result["status"],
            verdict=None,
            gate=result["gate"],
            next_action=result["next_action"],
            blockers=result["blockers"],
            requires_navigator_approval=result["requires_navigator_approval"],
            actor=result["actor"],
            reason=result["reason"],
            artifact=None,
            error=None,
            detail=None,
        )
        sys.stdout.write(render_decision_json(payload))
    else:
        sys.stdout.write(
            f"Approved {result['path']} -> {result['status']} (by {result['actor']})\n"
        )


@app.command("observe")
def observe_command(
    spec: Annotated[
        str,
        typer.Option("--spec", help="Path to the approved or implemented spec file."),
    ],
    verdict: Annotated[
        str,
        typer.Option("--verdict", help="Observation verdict: approved, failed, or blocked."),
    ],
    observed_by: Annotated[
        str,
        typer.Option("--observed-by", help="Navigator name recording observation."),
    ],
    notes: Annotated[
        str | None,
        typer.Option("--notes", help="Optional observation notes."),
    ] = None,
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Emit canonical schema-v1 JSON on stdout."),
    ] = False,
) -> None:
    """Record a human ODD observation (approved|implemented -> observed on approved)."""
    _configure_utf8_output()
    _precheck_actor_and_text(
        command="observe",
        raw_actor=observed_by,
        actor_flag="--observed-by",
        raw_text=notes,
        text_flag="--notes",
        json_output=json_output,
    )
    if any(ch in verdict for ch in ("\r", "\n", "\x00")) or (
        verdict.strip().lower() not in OBSERVE_VERDICTS
    ):
        _emit_decision_error(
            command="observe",
            error="invalid-arguments",
            detail="--verdict must be one of: approved, failed, blocked",
            exit_code=2,
            json_output=json_output,
        )
    root = get_working_dir().resolve()
    resolved, spec_err = resolve_confined_spec(spec, root)
    if spec_err is not None or resolved is None:
        err_code = spec_err or "spec-not-found"
        detail = build_status_error_payload(err_code)["detail"]
        _emit_decision_error(
            command="observe",
            error=err_code,
            detail=detail,
            exit_code=2,
            json_output=json_output,
        )
    try:
        result = observe_spec(
            resolved,
            verdict=verdict,
            observed_by=observed_by,
            notes=notes,
            root=root,
        )
    except InputValidationError as exc:
        _emit_decision_error(
            command="observe",
            error="invalid-arguments",
            detail=str(exc),
            exit_code=2,
            json_output=json_output,
        )
    except GateError as exc:
        _emit_decision_error(
            command="observe",
            error="gate-blocked",
            detail=sanitize_run_detail(str(exc)),
            exit_code=1,
            json_output=json_output,
        )
    except IllegalTransitionError as exc:
        _emit_decision_error(
            command="observe",
            error="illegal-transition",
            detail=sanitize_run_detail(str(exc)),
            exit_code=1,
            json_output=json_output,
        )
    except ArtifactSaveError as exc:
        _emit_decision_error(
            command="observe",
            error="artifact-save-failed",
            detail=sanitize_run_detail(str(exc)),
            exit_code=1,
            json_output=json_output,
        )
    if json_output:
        payload = build_decision_payload(
            command="observe",
            ok=True,
            exit_code=0,
            spec=result["path"],
            spec_status=result["status"],
            verdict=result["verdict"],
            gate=result["gate"],
            next_action=result["next_action"],
            blockers=result["blockers"],
            requires_navigator_approval=result["requires_navigator_approval"],
            actor=result["actor"],
            reason=result["reason"],
            artifact=result["artifact"],
            error=None,
            detail=None,
        )
        sys.stdout.write(render_decision_json(payload))
    else:
        sys.stdout.write(
            f"Observed {result['path']} -> {result['status']} "
            f"(verdict={result['verdict']}, artifact={result['artifact']}, "
            f"by {result['actor']})\n"
        )


if __name__ == "__main__":
    app()
