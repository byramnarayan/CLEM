"""
File:    app/api/v1/cases/services/roles.py
Feature: Case handling (5)
Purpose: Who may do what. Checked on the server for every action.
Moved:   from app/cases/roles.py. Only the imports changed.
"""
from app.core.errors import NotAllowed
from app.models import User

ROLE_NAMES = {
    "analyst": "Analyst",
    "treasurer": "Treasurer",
    "checker": "Checker",
    "senior": "On-call senior",
    "data_owner": "Data owner",
    "model_owner": "Model owner",
    "admin": "Admin",
}

MAY: dict[str, tuple[str, ...]] = {
    "propose": ("treasurer", "senior"),
    "approve": ("checker", "senior"),
    "confirm_funding": ("senior",),  # what the lender said about money that nobody can see
    "review": ("analyst", "treasurer", "senior"),  # confirm, dismiss, correct a mark
    "check_statement": ("senior",),  # the bank confirmed a statement that does not add up
    "match": ("analyst", "treasurer", "senior"),
    "give_feedback": tuple(role for role in ROLE_NAMES if role != "admin"),
    "change_setting": ("treasurer", "checker", "senior"),
    "load_files": ("data_owner", "analyst", "senior"),
    "approve_reference": ("senior",),  # a new account, bank or alias, or a new opening balance
    "load_holidays": ("senior",),  # one wrong date moves the day of every account on that calendar
    "approve_covariates": ("senior",),  # the model owner asks to give the forecast more knowledge
    "save_scenario": ("treasurer", "senior"),
    "manage_learning": ("model_owner",),
    "change_limit": ("treasurer", "senior"),
    "manage_people": ("admin",),  # and nothing else, so nobody gives themselves power over money
    "approve_people": ("admin", "senior"),
}


def may(user: User, action: str) -> bool:
    return user.role in MAY[action]


def need(user: User, action: str) -> None:
    if not may(user, action):
        allowed = " or ".join(ROLE_NAMES[r] for r in MAY[action])
        raise NotAllowed(f"Your role cannot do this. It needs: {allowed}.")
