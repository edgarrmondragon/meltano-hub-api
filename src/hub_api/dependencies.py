"""Generic FastAPI dependencies for the Meltano hub API."""

from __future__ import annotations

from typing import TYPE_CHECKING, Annotated

import fastapi

from hub_api import client

if TYPE_CHECKING:
    lazy from collections.abc import AsyncGenerator


async def get_hub(request: fastapi.Request) -> AsyncGenerator[client.MeltanoHub]:
    """Get a Meltano hub instance."""
    async with client.get_client(str(request.base_url)) as hub:
        # FastAPI wraps yield dependencies in asynccontextmanager, so cleanup is deterministic
        yield hub  # ruff: ignore[yield-in-context-manager-in-async-generator]


Hub = Annotated[client.MeltanoHub, fastapi.Depends(get_hub)]
