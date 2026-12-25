"""Tests use their own database, so your data is never touched.

Set TEST_DATABASE_URL to an empty PostgreSQL database.
"""
import os

os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "postgresql://clem@localhost:5433/clem_test")
os.environ["SESSION_SECRET"] = "only-for-tests"
os.environ["FORECASTER"] = "simple"
os.environ["AGENT_ENABLED"] = "false"
os.environ["DEMO_MODE"] = "true"  # a test that needs it off turns it off
