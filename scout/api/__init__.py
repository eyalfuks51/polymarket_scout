"""FastAPI application factory for Polymarket Scout API."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from scout.api.routes import router


def create_app() -> FastAPI:
    """Create and configure the FastAPI application.

    Returns:
        Configured FastAPI instance with CORS and all routes registered.
    """
    application = FastAPI(
        title="Polymarket Scout API",
        description="Read-only API for Polymarket Scout dashboard",
        version="0.1.0",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"],
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    application.include_router(router, prefix="/api")

    return application


# Module-level app instance for uvicorn
app = create_app()
