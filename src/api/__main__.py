"""Run the API server with configured defaults."""

import uvicorn

from src.config import config


def main():
    """Start Uvicorn using API_HOST/API_PORT from config."""
    uvicorn.run(
        "src.api.app:app",
        host=config.api_host,
        port=config.api_port,
    )


if __name__ == "__main__":
    main()
