"""Offline, deterministic walkthrough of the Keel Nav gates.

``poseidon demo`` runs the real ``PhaseRunner`` and ``SpecStateMachine`` against
a throwaway project. The model is replaced by a local stub, so the command
needs no API key and makes no network call. It ends with the gate blocking
Phase 2 because the audit rejected the spec: that is the product.
"""

from __future__ import annotations

import contextlib
import io
import os
import sys
import tempfile
import time
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule

from poseidon.core import GateError, PhaseRunner
from poseidon.spec_state_machine import SpecStateMachine

_PHASES = (
    "00-context-bootstrap.md",
    "01-sdd-spec-writer.md",
    "02-egm-goldfish-audit.md",
    "03-tdd-cycle.md",
    "04-odd-vertical-slice.md",
    "05-drift-control.md",
)

_SEED_SPEC = """---
status: draft
id: DEMO-001
---

# DEMO-001

Seed spec. Phase 1a replaces this file.
"""

_SPEC = """---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: DEMO-001
spec_version: 0.3.0
created_by: 01-sdd-spec-writer
created_at: 2026-01-01
status: draft
goldfish_audit: pending
drift_report: pending
---

# DEMO-001 · Invite a teammate

## 1. [M] User Story

**As a** team owner, **I want** to invite a teammate, **so that** they can
collaborate on the project.

**Explicit out of scope:**
- Billing and role management.

## 2. [M] Acceptance Criteria

- AC-1: A teammate can accept an invitation.
- AC-2: The owner sees the new member in the list.
- AC-3: The invitation cannot be accepted twice.

## 3. [M] Interface Contracts

`POST /invitations/{token}/accept` returns the new member record.

## 4. [M] Test Plan

- T-1 covers AC-1.
- T-2 covers AC-2.
- T-3 covers AC-3.

## 7. [M] Exit Gate (self-check)

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | Story | [x] |
| G2 | Out of scope | [x] |
| G3 | 3–7 ACs | [x] |
| G4 | Tests | [x] |
| G5 | Contracts | [x] |
| G6 | ≤ 120 lines | [x] |
| G7 | Template sections | [x] |

## 8. [M] Traceability Metadata

us_id: DEMO-001
spec_version: 0.3.0
created_at: 2026-01-01
status: draft
goldfish_audit: pending
drift_report: pending
"""


def _audit() -> str:
    return f"""---
audit: goldfish
version: 0.1.0
spec_id: DEMO-001
spec_version_audited: 0.3.0
verdict: rejected
effective_verdict: rejected
findings_blocking: 1
findings_warning: 0
findings_info: 0
audited_at: {date.today().isoformat()}
audited_by: 02-egm-goldfish-audit
audit_round: 1
---

# GOLDFISH AUDIT: DEMO-001 — Invite a teammate

## Verdict

**rejected** — 1 blocking, 0 warning, 0 info.

## Blocking findings (1)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| B1 | OBSERVABILITY | AC-1 | The first criterion never says what the caller sees after accepting. |

## Warnings (0)

None.

## Info (0)

None.

## 8. Navigator overrides

None.

## Auditor's note

Add the HTTP response and the visible UI state, then re-audit.
"""


def _pause(seconds: float = 0.7) -> None:
    """Slow the walkthrough down only when a person is watching.

    Tests and pipes are not TTYs, so CI stays fast and the output is stable.
    """
    if sys.stdout.isatty():
        time.sleep(seconds)


@contextlib.contextmanager
def _working_directory(path: Path) -> Iterator[None]:
    previous = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(previous)


def _offline_execute(
    messages: list[dict[str, str]],
    executor: str,
    model_name: str | None = None,
    herdr_agent: str | None = None,
    phase_kind: str | None = None,
    artifact_path: Any = None,
    cancel_event: Any = None,
) -> str:
    """Return deterministic stand-ins for the two model calls in the demo."""
    del messages, executor, model_name, herdr_agent, artifact_path, cancel_event
    if phase_kind == "spec":
        return _SPEC
    if phase_kind == "goldfish":
        return _audit()
    raise AssertionError(f"the demo never calls the model for phase kind: {phase_kind}")


def _prepare_sandbox(root: Path) -> Path:
    skills = root / ".meta-skills"
    skills.mkdir(parents=True)
    for phase_file in _PHASES:
        (skills / phase_file).write_text(
            f"# Demo cold memory: {phase_file}\n", encoding="utf-8"
        )

    specs = root / "specs"
    specs.mkdir()
    spec_path = specs / "demo.spec.md"
    spec_path.write_text(_SEED_SPEC, encoding="utf-8")
    return spec_path


def run_demo(console: Console | None = None) -> None:
    """Run the offline walkthrough. It always ends with the gate blocking."""
    output = console or Console()
    graphify_url = os.environ.pop("GRAPHIFY_MCP_URL", None)
    try:
        with tempfile.TemporaryDirectory(prefix="poseidon-demo-") as raw_root:
            root = Path(raw_root)
            spec_path = _prepare_sandbox(root)
            with _working_directory(root):
                _walkthrough(output, spec_path)
    finally:
        if graphify_url is not None:
            os.environ["GRAPHIFY_MCP_URL"] = graphify_url


def _walkthrough(output: Console, spec_path: Path) -> None:
    output.print()
    output.print(Rule("[bold cyan]Poseidon demo · offline[/bold cyan]", align="left"))
    output.print(
        "A throwaway project. The real phase runner, state machine and gates.\n"
        "The model is stubbed: no API key, no network. The gates are real."
    )

    # The runner gets a silent console: the demo prints the facts it can verify
    # (artifact paths, statuses, verdicts) instead of a wall of Markdown.
    quiet = Console(file=io.StringIO(), width=output.width, color_system=None)
    runner = PhaseRunner(console=quiet)
    runner.execution_engine.execute = _offline_execute  # type: ignore[method-assign]
    state = SpecStateMachine()

    output.print()
    output.print(Rule("[bold]1/4 · Phase 1a — Spec Writer[/bold]", align="left"))
    _pause()
    runner.run(
        phase="1a",
        spec_path=str(spec_path),
        model_name="demo/offline",
        executor="api",
    )
    output.print(f"  [green]✓[/green] {_relative(spec_path)} written")
    output.print(f"  status: [bold]{state.read_status(spec_path).value}[/bold]")

    output.print()
    output.print(Rule("[bold]2/4 · Phase 2 — Strict TDD[/bold]", align="left"))
    _pause()
    _blocked(output, runner, spec_path)

    output.print()
    output.print(Rule("[bold]3/4 · Phase 1b — Goldfish Audit[/bold]", align="left"))
    _pause()
    before = state.read_status(spec_path)
    runner.run(
        phase="1b",
        spec_path=str(spec_path),
        model_name="demo/offline",
        executor="api",
    )
    audit_path = _latest_audit(spec_path.parent)
    verdict = PhaseRunner._extract_strict_verdict(
        audit_path.read_text(encoding="utf-8"), "goldfish"
    )
    after = state.read_status(spec_path)
    output.print(f"  [green]✓[/green] {_relative(audit_path)} written")
    output.print(f"  effective_verdict: [bold red]{verdict}[/bold red]")
    output.print("  reason: the acceptance criteria are not observable")
    output.print("  [yellow]Audit rejected. The spec remains in draft.[/yellow]")
    if before == after:
        output.print(f"  status: {after.value} (unchanged)")

    output.print()
    output.print(Rule("[bold]4/4 · Phase 2 — retry[/bold]", align="left"))
    _pause()
    _blocked(output, runner, spec_path)

    output.print()
    output.print(
        Panel(
            "[bold]1 spec[/bold] written\n"
            "[bold]1 audit[/bold] rejected\n"
            "[bold]2 gates[/bold] blocked\n"
            "[bold green]0 lines of code written[/bold green]",
            title="Demo result",
            border_style="cyan",
        )
    )
    output.print(
        "The spec stayed in draft, so Phase 2 never reached the model. "
        "An agent cannot skip the audit by saying it is done."
    )
    output.print(
        "[dim]Stubbed model output. Real runner, gates, verdict parser and state machine.[/dim]"
    )


def _relative(path: Path) -> str:
    return path.relative_to(Path.cwd()).as_posix()


def _latest_audit(specs_dir: Path) -> Path:
    audits = sorted(specs_dir.glob("demo.audit.*.md"))
    if not audits:
        raise AssertionError("the demo audit artifact was not written")
    return audits[-1]


def _blocked(output: Console, runner: PhaseRunner, spec_path: Path) -> None:
    try:
        runner.run(
            phase="2",
            spec_path=str(spec_path),
            model_name="demo/offline",
            executor="api",
        )
    except GateError as exc:
        output.print(
            Panel(
                str(exc),
                title="Gatekeeper",
                title_align="left",
                border_style="red",
                padding=(0, 1),
            )
        )
        output.print("  Phase 2 never reached the model.")
