"""Cases, decision cards, approvals and the full history."""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Index, Numeric, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.facts import Event, ExpectedFlow, Movement, PaymentInstruction
from app.models.reference import Account, Feed, Moment, Money, User


class Case(Base):
    __tablename__ = "case"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)  # see events/ids.py
    key: Mapped[str] = mapped_column(String(80), unique=True)  # one case for each problem
    type: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(200))
    step: Mapped[str] = mapped_column(String(20))
    owner_id: Mapped[int] = mapped_column(ForeignKey(User.id))
    account_id: Mapped[int | None] = mapped_column(ForeignKey(Account.id))
    expected_id: Mapped[int | None] = mapped_column(ForeignKey(ExpectedFlow.id))
    movement_id: Mapped[int | None] = mapped_column(ForeignKey(Movement.id))
    instruction_id: Mapped[int | None] = mapped_column(ForeignKey(PaymentInstruction.id))
    feed_id: Mapped[int | None] = mapped_column(ForeignKey(Feed.id))
    # the payment that may be short of cash
    payment_id: Mapped[int | None] = mapped_column(ForeignKey(ExpectedFlow.id))
    critical: Mapped[bool] = mapped_column(default=False)
    critical_by: Mapped[str] = mapped_column(String(20), default="rule")  # rule, model, person
    rule_critical: Mapped[bool] = mapped_column(default=False)  # what the fixed rule says
    priority: Mapped[Decimal] = mapped_column(Numeric(6, 3), default=Decimal(0))
    features: Mapped[dict] = mapped_column(JSONB, default=dict)
    clock_ends_at: Mapped[datetime | None] = mapped_column(Moment)
    clock_label: Mapped[str | None] = mapped_column(String(80))
    reminded: Mapped[bool] = mapped_column(default=False)
    escalated: Mapped[bool] = mapped_column(default=False)
    opened_at: Mapped[datetime] = mapped_column(Moment)
    closed_at: Mapped[datetime | None] = mapped_column(Moment)
    confirming_event_id: Mapped[int | None] = mapped_column(ForeignKey(Event.id))


class Plan(Base):
    """A numbered version of the plan for one account. Never changed. It has no approvals of its own: people decide with
    a proposal on the card of a case, as always."""

    __tablename__ = "plan"
    __table_args__ = (UniqueConstraint("account_id", "version"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey(Account.id))
    version: Mapped[int]
    made_at: Mapped[datetime] = mapped_column(Moment)
    headline: Mapped[str] = mapped_column(String(200))
    facts: Mapped[dict] = mapped_column(JSONB)  # everything needed to build it again
    result: Mapped[dict] = mapped_column(JSONB)


class PlanCase(Base):
    """The cases that one plan covers. Two late receipts can be one problem."""

    __tablename__ = "plan_case"
    plan_id: Mapped[int] = mapped_column(ForeignKey(Plan.id), primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey(Case.id), primary_key=True)


class DecisionCard(Base):
    """A numbered version of the advice. Never changed."""

    __tablename__ = "decision_card"
    __table_args__ = (UniqueConstraint("case_id", "version"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey(Case.id), index=True)
    version: Mapped[int]
    made_at: Mapped[datetime] = mapped_column(Moment)
    advice: Mapped[str] = mapped_column(String(20))
    headline: Mapped[str] = mapped_column(String(200))
    option: Mapped[str | None] = mapped_column(String(30))
    amount: Mapped[Decimal] = mapped_column(Money)
    decide_by: Mapped[datetime | None] = mapped_column(Moment)
    probability: Mapped[Decimal | None] = mapped_column(Numeric(6, 4))
    inputs: Mapped[dict] = mapped_column(JSONB)  # everything needed to rebuild the card
    result: Mapped[dict] = mapped_column(JSONB)


class Proposal(Base):
    __tablename__ = "proposal"
    __table_args__ = (
        CheckConstraint("decided_by_id <> proposed_by_id", name="proposal_two_people"),
        CheckConstraint("status NOT IN ('pending', 'approved') OR payment_id IS NOT NULL OR instruction_id IS NOT NULL",
                        name="proposal_is_linked"),
        Index("uq_proposal_open_case", "case_id", unique=True, postgresql_where=text("status = 'pending'")),
        Index("uq_proposal_open_payment", "payment_id", unique=True, postgresql_where=text("status = 'pending'")),
        Index("uq_proposal_live_payment", "case_id", "payment_id", "card_version", unique=True,
              postgresql_where=text("status = 'approved' AND payment_id IS NOT NULL")),
        # Empty values are never equal in a unique index, so a decision without a payment has its own index.
        Index("uq_proposal_live_queue", "case_id", "card_version", unique=True,
              postgresql_where=text("status = 'approved' AND payment_id IS NULL")),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey(Case.id), index=True)
    card_version: Mapped[int]
    payment_id: Mapped[int | None] = mapped_column(ForeignKey(ExpectedFlow.id))  # the payment that people decided on
    plan_id: Mapped[int | None] = mapped_column(ForeignKey(Plan.id))  # when a plan for the account decided
    # The row in the release queue, for "hold" and "release". That payment may not be in the schedule.
    instruction_id: Mapped[int | None] = mapped_column(ForeignKey(PaymentInstruction.id))
    funding_reference: Mapped[str | None] = mapped_column(String(80))  # of a single loan or transfer. See also parts
    option: Mapped[str] = mapped_column(String(30))
    amount: Mapped[Decimal] = mapped_column(Money)
    parts: Mapped[list | None] = mapped_column(JSONB)  # the steps of a combined plan. None for a single option
    reason: Mapped[str] = mapped_column(String(400), default="")
    # pending, approved, rejected or stale. The database refuses any change of an approved proposal. What happened
    # after the approval is in ProposalResult. Older rows can also say failed.
    status: Mapped[str] = mapped_column(String(20), default="pending")
    proposed_by_id: Mapped[int] = mapped_column(ForeignKey(User.id))
    proposed_at: Mapped[datetime] = mapped_column(Moment)
    decided_by_id: Mapped[int | None] = mapped_column(ForeignKey(User.id))
    decided_at: Mapped[datetime | None] = mapped_column(Moment)
    decision_reason: Mapped[str | None] = mapped_column(String(400))


class ProposalResult(Base):
    """What happened after an approval. Rows are only added."""

    __tablename__ = "proposal_result"
    id: Mapped[int] = mapped_column(primary_key=True)
    proposal_id: Mapped[int] = mapped_column(ForeignKey(Proposal.id), index=True)
    funding_id: Mapped[int | None] = mapped_column(ForeignKey(ExpectedFlow.id))  # which part of the money
    # not_confirmed, lender_says_paid, failed, arrived_late, out_of_date or replaced
    result: Mapped[str] = mapped_column(String(20))
    by: Mapped[str] = mapped_column(String(80))
    contact: Mapped[str | None] = mapped_column(String(80))  # who answered at the lender
    reason: Mapped[str] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(Moment)


class CasePayment(Base):
    """A payment that was short of cash in this case, and what became of it."""

    __tablename__ = "case_payment"
    __table_args__ = (UniqueConstraint("case_id", "payment_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey(Case.id))
    payment_id: Mapped[int] = mapped_column(ForeignKey(ExpectedFlow.id))
    card_version: Mapped[int]  # the first card that showed the gap
    linked_at: Mapped[datetime] = mapped_column(Moment)
    shortfall: Mapped[Decimal] = mapped_column(Money)  # on the last card that showed a gap
    cost_of_failing: Mapped[Decimal | None] = mapped_column(Money)
    result: Mapped[str | None] = mapped_column(String(20))  # settled, failed, or safe: no longer at risk
    shortfall_happened: Mapped[bool | None]
    cost: Mapped[Decimal | None] = mapped_column(Money)
    note: Mapped[str] = mapped_column(Text, default="")
    event_id: Mapped[int | None] = mapped_column(ForeignKey(Event.id))
    finished_at: Mapped[datetime | None] = mapped_column(Moment)


class CaseEvent(Base):
    """One line of a case's history. Never changed."""

    __tablename__ = "case_event"
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey(Case.id), index=True)
    move: Mapped[str] = mapped_column(String(30))
    by: Mapped[str] = mapped_column(String(80))
    at: Mapped[datetime] = mapped_column(Moment)
    text: Mapped[str] = mapped_column(Text)
    evidence: Mapped[list] = mapped_column(JSONB, default=list)


class Outcome(Base):
    """What we predicted, beside what really happened."""

    __tablename__ = "outcome"
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey(Case.id), unique=True)
    predicted: Mapped[Decimal | None] = mapped_column(Numeric(6, 4))
    shortfall_happened: Mapped[bool | None]
    actual_cost: Mapped[Decimal] = mapped_column(Money)
    note: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime] = mapped_column(Moment)


class Investigation(Base):
    __tablename__ = "investigation"
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey(Case.id), index=True)
    made_at: Mapped[datetime] = mapped_column(Moment)
    mode: Mapped[str] = mapped_column(String(20))  # agent, template
    model: Mapped[str | None] = mapped_column(String(80))
    cause: Mapped[str] = mapped_column(Text)
    claims: Mapped[list] = mapped_column(JSONB)
    rejected_claims: Mapped[list] = mapped_column(JSONB, default=list)
    draft: Mapped[str] = mapped_column(Text)
    tool_calls: Mapped[list] = mapped_column(JSONB, default=list)
    records: Mapped[dict | None] = mapped_column(JSONB)  # what each record said then. None for old rows
    seconds: Mapped[Decimal] = mapped_column(Numeric(6, 1))
    note: Mapped[str] = mapped_column(Text, default="")
