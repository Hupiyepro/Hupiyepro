from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import router as api_router
from app.config import get_settings

settings = get_settings()

app = FastAPI(title="HUBIYE PRO API", version="0.1.0")
_SENSITIVE_VALIDATION_FIELDS = {
    "password",
    "password_hash",
    "confirm_password",
    "current_password",
    "new_password",
}


def _redact_sensitive_validation_input(value):
    if isinstance(value, dict):
        return {
            key: "[redacted]"
            if str(key).casefold() in _SENSITIVE_VALIDATION_FIELDS
            else _redact_sensitive_validation_input(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact_sensitive_validation_input(item) for item in value]
    return value


@app.exception_handler(RequestValidationError)
async def redact_sensitive_validation_errors(
    _request: Request,
    exception: RequestValidationError,
) -> JSONResponse:
    errors = jsonable_encoder(exception.errors())
    for error in errors:
        if "input" in error:
            location = {str(part).casefold() for part in error.get("loc", ())}
            error["input"] = (
                "[redacted]"
                if location & _SENSITIVE_VALIDATION_FIELDS
                else _redact_sensitive_validation_input(error["input"])
            )
    return JSONResponse(status_code=422, content={"detail": errors})


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(api_router, prefix="/api/v1")
