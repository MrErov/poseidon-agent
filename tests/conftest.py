from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _disable_graphify_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """Evita accesos de red externos salvo que un test configure Graphify."""
    monkeypatch.delenv("GRAPHIFY_MCP_URL", raising=False)
    monkeypatch.delenv("GRAPHIFY_MCP_TOKEN", raising=False)


@pytest.fixture(autouse=True)
def _isolate_global_config_by_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Isolate tests from any real user-global ~/.poseidon/config.yaml."""
    monkeypatch.setenv(
        "POSEIDON_GLOBAL_CONFIG",
        str(tmp_path / "__no_global_poseidon_config__" / "config.yaml"),
    )
