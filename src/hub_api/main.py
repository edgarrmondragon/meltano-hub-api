"""Hub API."""

from __future__ import annotations

import http
from contextlib import asynccontextmanager
from importlib import metadata
from typing import TYPE_CHECKING

import fastapi
from fastapi import staticfiles
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.utils import is_body_allowed_for_status_code
from starlette.exceptions import HTTPException

from hub_api import api, database, exceptions
from hub_api.constants import API_V1_PREFIX
from hub_api.helpers import compression, etag
from hub_api.schemas import rfc9457

if TYPE_CHECKING:
    lazy from collections.abc import AsyncGenerator

DESCRIPTION = """\
The Meltano Hub API provides access to Meltano's plugin registry. It allows you to search for plugins, \
view their details, and download the necessary files to install them.

- The API is versioned, with the current version being v1.
- The API is read-only, and no authentication is required.
"""


@asynccontextmanager
async def lifespan(app: fastapi.FastAPI) -> AsyncGenerator[None]:  # ruff: ignore[unused-function-parameter]
    etag.init(database.get_db_path())
    yield


app: fastapi.FastAPI = fastapi.FastAPI(
    title="Meltano Hub API",
    description=DESCRIPTION,
    version=metadata.version("hub-api"),
    lifespan=lifespan,
    dependencies=[fastapi.Depends(etag.check_etag)],
    servers=[
        {
            "url": "http://localhost:8000",
            "description": "Local development server",
        },
    ],
    responses={
        http.HTTPStatus.METHOD_NOT_ALLOWED: {
            "description": "Method Not Allowed",
            "model": rfc9457.Problem,
        },
        http.HTTPStatus.UNPROCESSABLE_ENTITY: {
            "description": "Validation Error",
            "model": rfc9457.ValidationErrorProblem,
        },
        http.HTTPStatus.INTERNAL_SERVER_ERROR: {
            "description": "Internal Server Error",
            "model": rfc9457.Problem,
        },
    },
)
app.add_middleware(compression.CompressionMiddleware, minimum_size=1000)
app.add_middleware(etag.ETagMiddleware)

app.include_router(api.v1.api.router, prefix=f"/{API_V1_PREFIX}")
app.mount("/assets", staticfiles.StaticFiles(packages=[("hub_api.static", "assets")]), name="assets")


@app.exception_handler(HTTPException)
def http_exception_handler(request: fastapi.Request, exc: HTTPException, /) -> Response:  # ruff: ignore[unused-function-parameter]
    headers = getattr(exc, "headers", None)
    if not is_body_allowed_for_status_code(exc.status_code):
        return Response(status_code=exc.status_code, headers=headers)

    return JSONResponse(
        status_code=exc.status_code,
        headers=headers,
        media_type=rfc9457.MEDIA_TYPE,
        content=rfc9457.Problem(
            type=f"https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Status/{exc.status_code}",
            status=exc.status_code,
            title=exc.detail,
        ).model_dump(mode="json", fallback=jsonable_encoder),
    )


@app.exception_handler(RequestValidationError)
def request_validation_exception_handler(request: fastapi.Request, exc: RequestValidationError, /) -> JSONResponse:  # ruff: ignore[unused-function-parameter]
    return JSONResponse(
        status_code=http.HTTPStatus.UNPROCESSABLE_ENTITY,
        media_type=rfc9457.MEDIA_TYPE,
        content=rfc9457.ValidationErrorProblem(
            type="https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Status/422",
            status=http.HTTPStatus.UNPROCESSABLE_ENTITY,
            title="Validation error",
            errors=jsonable_encoder(exc.errors()),
        ).model_dump(mode="json", fallback=jsonable_encoder),
    )


@app.exception_handler(exceptions.BadParameterError)
def bad_parameter_exception_handler(request: fastapi.Request, exc: exceptions.BadParameterError) -> Response:  # ruff: ignore[unused-function-parameter]
    return JSONResponse(
        status_code=http.HTTPStatus.BAD_REQUEST,
        media_type=rfc9457.MEDIA_TYPE,
        content=rfc9457.Problem(
            type="https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Status/400",
            status=http.HTTPStatus.BAD_REQUEST,
            title="Bad Parameter",
            detail=exc.args[0],
        ).model_dump(mode="json", fallback=jsonable_encoder),
    )


@app.exception_handler(exceptions.NotFoundError)
def not_found_exception_handler(
    request: fastapi.Request,  # ruff: ignore[unused-function-parameter]
    exc: exceptions.NotFoundError,
) -> JSONResponse:
    return JSONResponse(
        status_code=http.HTTPStatus.NOT_FOUND,
        media_type=rfc9457.MEDIA_TYPE,
        content=rfc9457.Problem(
            type="https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Status/404",
            status=http.HTTPStatus.NOT_FOUND,
            title="Not Found",
            detail=exc.args[0],
        ).model_dump(mode="json", fallback=jsonable_encoder),
    )
