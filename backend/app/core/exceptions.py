"""API error envelope.

All deliberate API errors are raised as ApiError and rendered as:
    {"detail": "<safe message>", "code": "<machine-readable code>"}
Internal exception text and storage paths are never exposed to clients.
"""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class ApiError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def api_error_handler(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message, "code": exc.code},
        )


# --- Common error factories -------------------------------------------------

def not_found(what: str = "Resource") -> ApiError:
    return ApiError(404, "not_found", f"{what} not found.")


def unauthorized(message: str = "Authentication required.") -> ApiError:
    return ApiError(401, "unauthorized", message)


def validation_failed(message: str) -> ApiError:
    return ApiError(422, "validation_error", message)


def conflict(code: str, message: str) -> ApiError:
    return ApiError(409, code, message)
