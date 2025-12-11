# Cavendish Backend

FastAPI backend for the Cavendish experiment runner.

## Setup

### Prerequisites

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) package manager
- Docker

### Installation

```bash
cd backend

# Create virtual environment and install dependencies
uv sync

# For development dependencies
uv sync --dev
```

### Running the Server

```bash
# Development mode with auto-reload
uv run uvicorn cavendish.main:app --reload

# Or directly
uv run python -m uvicorn cavendish.main:app --host 0.0.0.0 --port 8000
```

### Database Migrations

```bash
# Create a new migration
uv run alembic revision --autogenerate -m "description"

# Apply migrations
uv run alembic upgrade head

# Rollback last migration
uv run alembic downgrade -1
```

### Configuration

Environment variables (prefix with `CAVENDISH_`):

| Variable | Default | Description |
|----------|---------|-------------|
| `CAVENDISH_DATABASE_URL` | SQLite in data dir | Database connection URL |
| `CAVENDISH_DATA_DIR` | `~/.local/share/cavendish` | Data storage directory |
| `CAVENDISH_CACHE_DIR` | `~/.cache/cavendish` | Cache directory |
| `CAVENDISH_API_HOST` | `0.0.0.0` | API host |
| `CAVENDISH_API_PORT` | `8000` | API port |
| `CAVENDISH_DEBUG` | `false` | Enable debug mode |
| `CAVENDISH_DOCKER_TIMEOUT` | `300` | Docker operation timeout (seconds) |

### API Documentation

When running, visit:
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc
