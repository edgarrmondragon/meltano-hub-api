"""Run the API server with Granian, defaulting to the ASGI interface and the FastAPI app.

Command-line options and ``HUB_API_*`` environment variables still take precedence over these defaults.
"""

from __future__ import annotations

from granian.cli import cli

DEFAULTS = {
    "app": "hub_api.main:app",
    "interface": "asgi",
}


def main() -> None:
    """Start the Granian server."""
    cli(auto_envvar_prefix="HUB_API", default_map=DEFAULTS)


if __name__ == "__main__":  # pragma: no cover
    main()
