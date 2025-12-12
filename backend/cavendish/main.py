"""FastAPI application entry point."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from cavendish.config import settings
from cavendish.database import init_db
from cavendish.routers import experiments, git_credentials, registries, results, runs


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan handler."""
    # Startup
    settings.ensure_dirs()
    await init_db()
    yield
    # Shutdown (cleanup if needed)


app = FastAPI(
    title="Cavendish",
    description="Experiment registry, runner and data viewer",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS middleware for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(experiments.router, prefix="/experiments", tags=["experiments"])
app.include_router(git_credentials.router, prefix="/git-credentials", tags=["git-credentials"])
app.include_router(registries.router, prefix="/registries", tags=["registries"])
app.include_router(runs.router, prefix="/runs", tags=["runs"])
app.include_router(results.router, prefix="/results", tags=["results"])


@app.get("/health")
async def health_check() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "healthy"}
