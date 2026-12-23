import logging

from app.core.config import get_settings


def setup_logging() -> None:
    logging.basicConfig(
        level=get_settings().log_level,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )
    for noisy in ("httpx", "httpx2", "alembic", "huggingface_hub"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
