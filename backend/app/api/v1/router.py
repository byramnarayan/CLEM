"""
File:    app/api/v1/router.py
Feature: All
Purpose: Joins the routers of every feature into one list, in the order the web addresses were
         listed before.
"""
from app.api.v1.stress import routes as stress
from app.api.v1.value import routes as value

FEATURE_ROUTERS = {"stress": stress.router, "value": value.router}
