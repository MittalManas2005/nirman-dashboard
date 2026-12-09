from __future__ import annotations

import importlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

ROUTERS = [
    "auth",
    "dashboard",
    "ingest",
    "ocr",
    "beneficiaries",
    "review",
    "suggestions",
    "messaging",
    "settings",
    "audit_log",
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    worker = None
    if get_settings().run_worker:
        from .worker import Worker

        worker = Worker()
        worker.start()
    yield
    if worker:
        worker.stop()


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title="Nirmaan One API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in s.cors_origins.split(",") if o.strip()],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for name in ROUTERS:
        try:
            mod = importlib.import_module(f".api.{name}", __package__)
        except ModuleNotFoundError as e:  # router not built yet
            if e.name and e.name.endswith(f"api.{name}"):
                continue
            raise
        app.include_router(mod.router)

    @app.get("/api/health", tags=["system"])
    def health():
        return {"ok": True}

    return app


app = create_app()
