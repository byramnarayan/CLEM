"""Is this the demo, or a live system? It is chosen once, and the database keeps it (see setup.py)."""
from app.core.config import get_settings

DEMO, LIVE = "demo", "live"


def is_live() -> bool:
    return get_settings().clem_kind == LIVE
