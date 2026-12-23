"""Says whether each bank feed is working. A quiet account is normal, so we use heartbeats."""
from datetime import datetime, timedelta

from app.models import Feed


def feed_state(feed: Feed, now: datetime) -> str:
    silent = now - feed.last_heartbeat > timedelta(minutes=feed.limit_minutes)
    return "silent" if silent else "healthy"


def check_feeds(feeds: list[Feed], now: datetime) -> list[tuple[Feed, str]]:
    """Updates each feed and returns the ones that changed."""
    changed = []
    for feed in feeds:
        state = feed_state(feed, now)
        if state != feed.state:
            feed.state = state
            changed.append((feed, state))
    return changed
