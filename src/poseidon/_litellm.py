"""Lazy access to the optional litellm package.

Importing litellm costs around ten seconds on Windows because it loads every
provider adapter. Most Poseidon commands (``status``, ``doctor``, ``demo``)
never call the API, so the import is deferred until the first attribute access.
"""

from __future__ import annotations

from typing import Any


class LazyLitellm:
    """Proxy that imports litellm only when an attribute is used."""

    def __getattr__(self, name: str) -> Any:
        import litellm

        return getattr(litellm, name)


litellm: Any = LazyLitellm()
