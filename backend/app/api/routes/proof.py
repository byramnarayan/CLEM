from fastapi import APIRouter

from app.api.deps import CurrentUser
from app.api.views.proof import proof_view
from app.cases.roles import need
from app.proof.service import proof_jobs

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
