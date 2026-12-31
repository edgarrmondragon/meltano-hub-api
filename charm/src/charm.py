#!/usr/bin/env python3
"""Charm for hub-api."""

from __future__ import annotations

import ops

PORT = 8000


class HubApiCharm(ops.CharmBase):
    def __init__(self, framework: ops.Framework) -> None:
        super().__init__(framework)
        framework.observe(self.on["api"].pebble_ready, self._start)

    def _start(self, event: ops.PebbleReadyEvent) -> None:
        event.workload.add_layer(
            "api",
            {
                "services": {
                    "api": {
                        "override": "replace",
                        "command": "/app/bin/hub-api",
                        "startup": "enabled",
                        "environment": {
                            "DB_PATH": "/app/plugins.db",
                            "HUB_API_HOST": "0.0.0.0",  # ruff: ignore[hardcoded-bind-all-interfaces]
                            "HUB_API_PORT": str(PORT),
                            "HUB_API_INTERFACE": "asgi",
                            "HUB_API_LOG_ACCESS_ENABLED": "1",
                        },
                    }
                },
                "checks": {
                    "api-ready": {
                        "override": "replace",
                        "level": "ready",
                        "tcp": {"port": PORT},
                    }
                },
            },
            combine=True,
        )
        event.workload.replan()
        self.unit.set_ports(PORT)
        self.unit.status = ops.ActiveStatus()


if __name__ == "__main__":
    ops.main(HubApiCharm)
