"""
File:    app/api/v1/report/routes.py
Feature: Checks and report (11)
Purpose: The Excel report of one case.
Moved:   the report address was in app/api/routes/cases.py. Only the file changed.
"""
from fastapi import APIRouter, Response

from app.api.deps import CurrentUser
from app.api.v1.cases.services.case_view import case_detail
from app.api.v1.report.service import EXCEL, case_report

router = APIRouter(prefix="/cases", tags=["Cases"])


@router.get("/{case_id}/report")
def report(case_id: int, user: CurrentUser) -> Response:
    """The decision, evidence, approvals and history of one case, as an Excel file."""
    return Response(case_report(case_detail(case_id, user, for_report=True)), media_type=EXCEL, headers={
        "Content-Disposition": f'attachment; filename="CLEM-case-{case_id}.xlsx"'})
