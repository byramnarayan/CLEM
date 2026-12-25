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
from app.models.covariates import CovariateTest, PayDays
from app.models.estimates import Forecast, ReceiptHistory, UnscheduledDay
from app.models.facts import (
    BankMessage,
    Event,
    ExpectedFlow,
    Match,
    Movement,
    MovementChange,
    PaymentInstruction,
    QuarantineRow,
    SourceFile,
    Statement,
)
from app.models.learning import Feedback, FeedbackResult, LimitSuggestion, ModelVersion
from app.models.people import SignInEvent, SignInLink, UserChange
from app.models.proof import ModelTest
from app.models.reference import (
    Account,
    Calendar,
    CalendarHoliday,
    Counterparty,
    CounterpartyAlias,
    Feed,
    ReferenceChange,
    RepeatingPayment,
    Setting,
    SettingChange,
    User,
)
from app.models.stress import StressRun, StressScenario
from app.models.system import AccountDay, AppState, SimEvent, SystemKind

__all__ = [
    "Account", "AccountDay", "AppState", "BankMessage", "Calendar", "CalendarHoliday", "Case", "CaseEvent",
    "CasePayment", "Counterparty", "CounterpartyAlias", "CovariateTest", "DecisionCard", "Event", "ExpectedFlow",
    "Feed", "Feedback", "FeedbackResult", "Forecast", "Investigation", "LimitSuggestion", "Match", "ModelTest",
    "ModelVersion", "Movement", "MovementChange", "Outcome", "PayDays", "PaymentInstruction", "Plan", "PlanCase",
    "Proposal", "ProposalResult", "QuarantineRow", "ReceiptHistory", "ReferenceChange", "RepeatingPayment",
    "Setting", "SettingChange", "SignInEvent", "SignInLink", "SimEvent", "SourceFile", "Statement", "StressRun",
    "StressScenario", "SystemKind", "UnscheduledDay", "User", "UserChange",
]

# Links between tables are checked once, when a change is saved. So rows can be written in any order.
for _table in Base.metadata.tables.values():
    for _link in _table.foreign_key_constraints:
        _link.deferrable, _link.initially = True, "DEFERRED"
