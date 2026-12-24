"""
File:    app/api/v1/proof/routes.py
Feature: Proof (9)
Moved:   from app/api/routes/proof.py. Only the imports changed.
"""
from fastapi import APIRouter

from app.api.deps import CurrentUser
from app.api.v1.cases.services.roles import need
from app.api.v1.proof.service import proof_jobs, proof_view

router = APIRouter(prefix="/proof", tags=["Model proof"])


@router.get("")
def proof(user: CurrentUser) -> dict:
    """Saved test results. Opening this never calls a model."""
    return proof_view()


@router.post("/{kind}/run")
def run(kind: str, user: CurrentUser) -> dict:
    """Starts a test in the background. The agent test uses the AI service's daily requests."""
    need(user, "manage_learning")
    proof_jobs.start(kind, user)
    return {"started": True}
