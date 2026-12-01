from __future__ import annotations

from typing import TYPE_CHECKING

from hub_api import __main__

if TYPE_CHECKING:
    import pytest


def test_main_defaults_to_asgi(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, object]] = []

    def fake_cli(**kwargs: object) -> None:
        calls.append(kwargs)

    monkeypatch.setattr(__main__, "cli", fake_cli)
    __main__.main()

    assert calls == [
        {
            "auto_envvar_prefix": "GRANIAN",
            "default_map": {"app": "hub_api.main:app", "interface": "asgi"},
        },
    ]
