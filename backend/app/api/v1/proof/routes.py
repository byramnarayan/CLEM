"""
File:    app/api/v1/proof/routes.py
Feature: Proof (9)
Moved:   from app/api/routes/proof.py. Only the imports changed.
"""
from fastapi import APIRouter

from app.api.deps import CurrentUser
from app.api.schemas.requests import Answer
from app.api.v1.cases.services.roles import need
from app.api.v1.proof.schemas import CovariateAsk, PayDaysSet
from app.api.v1.proof.service import proof_jobs, proof_view
from app.api.v1.proof.services.covariate_test import answer, ask, covariate_view, save_pay_days
from app.core.database import read_together
from app.worker.engine import changing

router = APIRouter(prefix="/proof", tags=["Model proof"])


@router.get("")
def proof(user: CurrentUser) -> dict:
    """Saved test results. Opening this never calls a model."""
    return proof_view()


@router.get("/covariates")
def covariates(user: CurrentUser) -> dict:
    """Does more knowledge about the day help the forecast of each account? The tests, and what people decided."""
    return read_together(lambda session: covariate_view(session, user))[0] | {"running": proof_jobs.busy}


@router.post("/pay-days")
def pay_days(body: PayDaysSet, user: CurrentUser) -> dict:
    with changing() as session:
        save_pay_days(session, user, body.days)
    return {"ok": True}


@router.post("/covariates/{account_id}/test")
def test_covariates(account_id: int, user: CurrentUser) -> dict:
    need(user, "manage_learning")
    proof_jobs.start_covariates(account_id, user.name)
    return {"started": True}


@router.post("/covariates/{account_id}/ask")
def ask_covariates(account_id: int, body: CovariateAsk, user: CurrentUser) -> dict:
    """Turning it on needs a senior. Turning it off works at once."""
    with changing() as session:
        ask(session, user, account_id, body.turn_on, body.reason)
    return {"ok": True}


@router.post("/covariates/{account_id}/answer")
def answer_covariates(account_id: int, body: Answer, user: CurrentUser) -> dict:
    with changing() as session:
        answer(session, user, account_id, body.approve, body.reason)
    return {"ok": True}


@router.post("/{kind}/run")
def run(kind: str, user: CurrentUser) -> dict:
    """Starts a test in the background. The agent test uses the AI service's daily requests."""
    need(user, "manage_learning")
    proof_jobs.start(kind, user)
    return {"started": True}
