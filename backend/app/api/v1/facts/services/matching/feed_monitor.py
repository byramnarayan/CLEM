"""
File:    app/api/v1/facts/services/matching/feed_monitor.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Says whether each bank feed is working. A quiet account is normal, so we use heartbeats.
Moved:   from app/facts/feeds/monitor.py. Only the imports changed.
"""
from datetime import datetime, timedelta

from app.models import Feed


def feed_state(feed: Feed, now: datetime) -> str:
    silent = now - feed.last_heartbeat > timedelta(minutes=feed.limit_minutes)
    return "silent" if silent else "healthy"


def check_feeds(feeds: list[Feed], now: datetime) -> list[tuple[Feed, str]]:
    """Updates each feed and returns the ones that changed."""
    changed = []
    for feed in feeds:
        if feed.by_file:
            continue  # people load these files, so there is no signal that could stop
        state = feed_state(feed, now)
        if state != feed.state:
            feed.state = state
            changed.append((feed, state))
    return changed
