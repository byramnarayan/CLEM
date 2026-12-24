"""
File:    app/api/v1/router.py
Feature: All
Purpose: Joins the routers of every feature into one list, in the order the web addresses were
         listed before.
"""
from app.api.v1.checks import routes as checks
from app.api.v1.proof import routes as proof
from app.api.v1.simulator import routes as simulator
from app.api.v1.stress import routes as stress
from app.api.v1.value import routes as value

FEATURE_ROUTERS = {
    "checks": checks.router,
    "proof": proof.router,
    "simulator": simulator.router,
    "stress": stress.router,
    "value": value.router,
}
