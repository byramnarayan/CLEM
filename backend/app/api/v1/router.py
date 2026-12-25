"""
File:    app/api/v1/router.py
Feature: All
Purpose: Joins the routers of every feature into one list, in the order the web addresses were
         listed before.
"""
from app.api.v1.auth import routes as auth
from app.api.v1.cases import routes as cases
from app.api.v1.checks import routes as checks
from app.api.v1.decision import routes as decision
from app.api.v1.estimates import routes as estimates
from app.api.v1.estimates.learning import routes as learning
from app.api.v1.facts import routes as facts
from app.api.v1.proof import routes as proof
from app.api.v1.report import routes as report
from app.api.v1.settings import routes as settings
from app.api.v1.simulator import routes as simulator
from app.api.v1.stress import routes as stress
from app.api.v1.system import routes as system
from app.api.v1.value import routes as value

FEATURE_ROUTERS = {
    "auth": auth.router,
    "people": auth.people_router,
    "feeds": facts.feeds_router,
    "position": estimates.router,
    "settings": settings.router,
    "system": system.router,
    "cases": cases.router,
    "checks": checks.router,
    "decision": decision.router,
    "facts": facts.router,
    "learning": learning.router,
    "proof": proof.router,
    "report": report.router,
    "simulator": simulator.router,
    "stress": stress.router,
    "value": value.router,
}
