"""All database tables. Import from here."""
from app.core.database import Base
from app.models.cases import (
    Case,
    CaseEvent,
    CasePayment,
    DecisionCard,
    Investigation,
    Outcome,
    Plan,
    PlanCase,
    Proposal,
    ProposalResult,
)
from app.models.estimates import Forecast, ReceiptHistory, UnscheduledDay
from app.models.facts import (
    BankMessage,
    Event,
    ExpectedFlow,
    Match,
    Movement,
    MovementChange,
    PaymentInstruction,
    SourceFile,
    Statement,
)
from app.models.learning import Feedback, FeedbackResult, LimitSuggestion, ModelVersion
from app.models.proof import ModelTest
from app.models.reference import Account, Counterparty, Feed, Setting, SettingChange, User
from app.models.stress import StressRun, StressScenario
from app.models.system import AppState, SimEvent

__all__ = [
    "Account", "AppState", "BankMessage", "Case", "CaseEvent", "CasePayment", "Counterparty", "DecisionCard",
    "Event", "ExpectedFlow", "Feed", "Feedback", "FeedbackResult", "Forecast", "Investigation",
    "LimitSuggestion", "Match", "ModelTest", "ModelVersion", "Movement", "MovementChange", "Outcome",
    "PaymentInstruction", "Plan", "PlanCase", "Proposal", "ProposalResult",
    "ReceiptHistory", "Setting", "SettingChange", "SimEvent", "SourceFile", "Statement", "StressRun",
    "StressScenario", "UnscheduledDay", "User",
]

# Links between tables are checked once, when a change is saved. So rows can be written in any order.
for _table in Base.metadata.tables.values():
    for _link in _table.foreign_key_constraints:
        _link.deferrable, _link.initially = True, "DEFERRED"
