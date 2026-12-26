import json
import logging
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app import __version__, integration, routes, service
from app.business import get_business
from app.db import get_engine
from app.settings import get_settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
# httpx logs full URLs at INFO, and the notification URL can contain a secret.
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("nexa")

MAX_BODY = 1_000_000
SLOW_SECONDS = 1
STATIC = Path(__file__).parent / "static"


def _cleanup_loop(stop: threading.Event) -> None:
    while True:
        try:
            service.cleanup()
        except Exception:
            logger.exception("Cleanup failed")
        if stop.wait(3600):
            return


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Fail at startup, with a clear message, instead of on the first customer.
    settings, business = get_settings(), get_business()
    get_engine()
    stop = threading.Event()
    threading.Thread(target=_cleanup_loop, args=(stop,), daemon=True).start()
    if settings.integration_webhook_url:
        threading.Thread(target=integration.delivery_loop, args=(stop,), daemon=True).start()
    channels = {
        "WhatsApp Cloud API": settings.cloud_enabled,
        "QR connector": settings.connector_enabled,
        "simulator": settings.simulator_on,
    }
    team = {"built-in panel": settings.panel_on, "your platform": bool(settings.integration_webhook_url)}
    logger.info(
        "Nexa %s for %s. Channels: %s. Team answers in: %s. AI: %s",
        __version__,
        business.company,
        ", ".join(name for name, on in channels.items() if on) or "none",
        ", ".join(name for name, on in team.items() if on) or "nowhere",
        settings.ai_provider,
    )
    yield
    stop.set()
    integration.wake.set()


app = FastAPI(title="Nexa", version=__version__, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def protect(request: Request, call_next):
    if request.method in ("POST", "PUT", "PATCH"):
        # Count the real bytes: Content-Length can be missing or wrong.
        body = bytearray()
        async for chunk in request.stream():
            body += chunk
            if len(body) > MAX_BODY:
                return JSONResponse({"detail": "Body too large"}, status_code=413)
        request._body = bytes(body)
    started = time.perf_counter()
    response = await call_next(request)
    elapsed = time.perf_counter() - started
    if elapsed > SLOW_SECONDS:
        # Only the first part of the path: the calendar link carries a secret.
        logger.warning("Slow request: %s /%s took %.1fs", request.method, request.url.path.split("/")[1], elapsed)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    )
    if not request.url.path.startswith("/static"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(json.JSONDecodeError)
async def invalid_json(_: Request, __: json.JSONDecodeError):
    return JSONResponse({"detail": "Invalid JSON"}, status_code=400)


@app.get("/", include_in_schema=False)
def home():
    settings = get_settings()
    return RedirectResponse("/simulator" if settings.simulator_on else "/panel" if settings.panel_on else "/health")


app.include_router(routes.router)
app.mount("/static", StaticFiles(directory=STATIC), name="static")
