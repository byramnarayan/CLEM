"""
File:    app/api/v1/agent/service.py
Feature: AI agent (6)
Purpose: The front door of this feature. Other parts of CLEM import from here, and the work is done in services/.
"""
from app.api.v1.agent.services.agent_jobs import AgentJobs, agent_jobs, read_new_replies, run_investigation
from app.api.v1.agent.services.investigator import (
    FIRST_TOOLS,
    MUST_READ,
    READ_TOOLS,
    RULES,
    SUBMIT,
    Report,
    investigate,
)
from app.api.v1.agent.services.replies import ASK, CATEGORIES, WORDS, by_words, read_reply

__all__ = [
    "AgentJobs",
    "run_investigation",
    "read_new_replies",
    "agent_jobs",
    "Report",
    "investigate",
    "RULES",
    "MUST_READ",
    "FIRST_TOOLS",
    "SUBMIT",
    "READ_TOOLS",
    "by_words",
    "read_reply",
    "CATEGORIES",
    "WORDS",
    "ASK",
]
