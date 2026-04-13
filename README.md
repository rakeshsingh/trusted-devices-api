# Trusted Devices API

A digital identity registry and management solution for devices, now running as a self-hosted FastAPI application with a local SQLite database.

## Prerequisites

- Python 3.12+
- [uv](https://github.com/astral-sh/uv) (recommended for dependency management)

## Setup

1.  **Install dependencies:**

    ```bash
    uv sync
    ```

2.  **Initialize the database:**

    ```bash
    PYTHONPATH=. uv run python scripts/init_db.py
    ```

3.  **Seed the database (optional):**

    ```bash
    uv run python scripts/seed_db.py
    ```

## Running the Application

Start the FastAPI server:

```bash
uv run uvicorn veridevice.main:app --reload
```

The API will be available at `http://127.0.0.1:8000`.
Swagger documentation can be found at `http://127.0.0.1:8000/docs`.

## Running Tests

```bash
PYTHONPATH=. uv run pytest
```
