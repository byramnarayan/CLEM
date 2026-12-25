"""each proposal names its payment, a result for each payment, and approved proposals that never change

Old proposals are linked from the card they were made on. A link that cannot be proven stays empty, and the row is
listed. If saved rows already break one of the new rules, the upgrade lists them, stops and changes nothing.

The undo writes the results back into the old status. It stops when a case has decisions about two payments, because
the older CLEM can show only one.
"""
import logging

import sqlalchemy as sa
from alembic import op

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None

log = logging.getLogger("clem.setup")
IMMEDIATE = sa.text("SET CONSTRAINTS ALL IMMEDIATE")
OPEN_CASE, OPEN_PAYMENT = 'uq_proposal_open_case', 'uq_proposal_open_payment'
LIVE_PAYMENT, LIVE_QUEUE = 'uq_proposal_live_payment', 'uq_proposal_live_queue'
LATER = {'deferrable': True, 'initially': 'DEFERRED'}


def upgrade() -> None:
    op.get_bind().execute(IMMEDIATE)
    op.add_column('proposal', sa.Column('payment_id', sa.Integer(), nullable=True), schema='clem')
    op.add_column('proposal', sa.Column('instruction_id', sa.Integer(), nullable=True), schema='clem')
    op.add_column('proposal', sa.Column('funding_reference', sa.String(length=80), nullable=True), schema='clem')
    op.create_table('case_payment',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('case_id', sa.Integer(), nullable=False),
    sa.Column('payment_id', sa.Integer(), nullable=False),
    sa.Column('card_version', sa.Integer(), nullable=False),
    sa.Column('linked_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('shortfall', sa.Numeric(precision=20, scale=2), nullable=False),
    sa.Column('cost_of_failing', sa.Numeric(precision=20, scale=2), nullable=True),
    sa.Column('result', sa.String(length=20), nullable=True),
    sa.Column('shortfall_happened', sa.Boolean(), nullable=True),
    sa.Column('cost', sa.Numeric(precision=20, scale=2), nullable=True),
    sa.Column('note', sa.Text(), nullable=False),
    sa.Column('event_id', sa.Integer(), nullable=True),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['case_id'], ['clem.case.id'], **LATER),
    sa.ForeignKeyConstraint(['payment_id'], ['clem.expected_flow.id'], **LATER),
    sa.ForeignKeyConstraint(['event_id'], ['clem.event.id'], **LATER),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('case_id', 'payment_id'),
    schema='clem'
    )
    op.create_table('proposal_result',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('proposal_id', sa.Integer(), nullable=False),
    sa.Column('funding_id', sa.Integer(), nullable=True),
    sa.Column('result', sa.String(length=20), nullable=False),
    sa.Column('by', sa.String(length=80), nullable=False),
    sa.Column('contact', sa.String(length=80), nullable=True),
    sa.Column('reason', sa.Text(), nullable=False),
    sa.Column('at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['proposal_id'], ['clem.proposal.id'], **LATER),
    sa.ForeignKeyConstraint(['funding_id'], ['clem.expected_flow.id'], **LATER),
    sa.PrimaryKeyConstraint('id'),
    schema='clem'
    )
    op.create_index(op.f('ix_clem_proposal_result_proposal_id'), 'proposal_result', ['proposal_id'], unique=False,
                    schema='clem')
    op.execute("""CREATE TRIGGER proposal_result_add_only BEFORE UPDATE OR DELETE ON clem.proposal_result
                  FOR EACH ROW EXECUTE FUNCTION clem.refuse_change()""")
    _link_old_proposals()
    _link_old_payments()
    _stop_on_rows_that_break_a_rule()
    op.create_foreign_key('proposal_payment_id_fkey', 'proposal', 'expected_flow', ['payment_id'], ['id'],
                          source_schema='clem', referent_schema='clem', **LATER)
    op.create_foreign_key('proposal_instruction_id_fkey', 'proposal', 'payment_instruction', ['instruction_id'],
                          ['id'], source_schema='clem', referent_schema='clem', **LATER)
    op.create_index(OPEN_CASE, 'proposal', ['case_id'], unique=True, schema='clem',
                    postgresql_where=sa.text("status = 'pending'"))
    op.create_index(OPEN_PAYMENT, 'proposal', ['payment_id'], unique=True, schema='clem',
                    postgresql_where=sa.text("status = 'pending'"))
    op.create_index(LIVE_PAYMENT, 'proposal', ['case_id', 'payment_id', 'card_version'], unique=True, schema='clem',
                    postgresql_where=sa.text("status = 'approved' AND payment_id IS NOT NULL"))
    # Empty values are never equal in a unique index, so a decision without a payment has its own index.
    op.create_index(LIVE_QUEUE, 'proposal', ['case_id', 'card_version'], unique=True, schema='clem',
                    postgresql_where=sa.text("status = 'approved' AND payment_id IS NULL"))
    # NOT VALID: old rows without a proven link stay, and every new open or approved proposal must have one.
    op.execute("""ALTER TABLE clem.proposal ADD CONSTRAINT proposal_is_linked CHECK (
                  status NOT IN ('pending', 'approved') OR payment_id IS NOT NULL OR instruction_id IS NOT NULL)
                  NOT VALID""")
    op.execute("""
        CREATE FUNCTION clem.keep_approved() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'An approved proposal cannot be changed or deleted';
        END $$""")
    op.execute("""CREATE TRIGGER proposal_keep_approved BEFORE UPDATE OR DELETE ON clem.proposal
                  FOR EACH ROW WHEN (OLD.status = 'approved') EXECUTE FUNCTION clem.keep_approved()""")


def _link_old_proposals() -> None:
    link = op.get_bind()
    # The card is saved for ever, so it proves which payment the people looked at.
    link.execute(sa.text("""
        UPDATE clem.proposal p SET payment_id = f.id
        FROM clem.decision_card c, clem.expected_flow f, clem."case" k
        WHERE c.case_id = p.case_id AND c.version = p.card_version AND k.id = p.case_id
          AND c.inputs->>'kind' = 'funding' AND f.id = (c.inputs->'payment'->>'id')::int
          AND f.reference = c.inputs->'payment'->>'reference' AND f.account_id = k.account_id"""))
    link.execute(sa.text("""
        UPDATE clem.proposal p SET instruction_id = i.id, payment_id = i.expected_id
        FROM clem.decision_card c, clem.payment_instruction i, clem."case" k
        WHERE c.case_id = p.case_id AND c.version = p.card_version AND k.id = p.case_id
          AND c.inputs->>'kind' = 'amount' AND i.id = k.instruction_id
          AND i.reference = c.inputs->>'reference'"""))
    # One approved loan or transfer, and one funding with its amount in that case: then they belong together.
    link.execute(sa.text("""
        UPDATE clem.proposal p SET funding_reference = f.reference
        FROM clem.expected_flow f
        WHERE p.option IN ('borrow', 'own_cash') AND p.status IN ('approved', 'failed') AND f.kind = 'funding'
          AND f.direction = 'in' AND f.amount = p.amount
          AND f.reference LIKE 'CLEM-' || p.case_id || '-FUND-%'
          AND (SELECT count(*) FROM clem.proposal o WHERE o.case_id = p.case_id AND o.amount = p.amount
               AND o.option IN ('borrow', 'own_cash') AND o.status IN ('approved', 'failed')) = 1
          AND (SELECT count(*) FROM clem.expected_flow o WHERE o.kind = 'funding' AND o.direction = 'in'
               AND o.amount = p.amount AND o.reference LIKE 'CLEM-' || p.case_id || '-FUND-%') = 1"""))
    _list("Old proposals whose payment cannot be proven", """
        SELECT id, case_id, card_version, option, amount, status FROM clem.proposal
        WHERE payment_id IS NULL AND instruction_id IS NULL ORDER BY id""")
    _list("Old approved loans whose funding cannot be proven", """
        SELECT id, case_id, card_version, option, amount, status FROM clem.proposal
        WHERE funding_reference IS NULL AND option IN ('borrow', 'own_cash') AND status IN ('approved', 'failed')
        ORDER BY id""")


def _link_old_payments() -> None:
    link = op.get_bind()
    link.execute(sa.text("""
        INSERT INTO clem.case_payment (case_id, payment_id, card_version, linked_at, shortfall, cost_of_failing, note)
        SELECT s.case_id, s.payment_id, min(s.version), min(s.made_at),
               (array_agg(s.shortfall ORDER BY s.version DESC))[1], (array_agg(s.cost ORDER BY s.version DESC))[1], ''
        FROM (SELECT c.case_id, c.version, c.made_at, f.id AS payment_id,
                     (c.result->>'shortfall')::numeric AS shortfall,
                     (c.result->>'cost_of_failing')::numeric AS cost
              FROM clem.decision_card c JOIN clem.expected_flow f ON f.id = (c.inputs->'payment'->>'id')::int
                   AND f.reference = c.inputs->'payment'->>'reference'
              WHERE c.inputs->>'kind' = 'funding' AND (c.result->>'shortfall')::numeric > 0) s
        GROUP BY s.case_id, s.payment_id ORDER BY 1, 2"""))
    # The bank record of the payment is the result. A closed case whose payment is still open was not needed.
    link.execute(sa.text("""
        UPDATE clem.case_payment l SET finished_at = coalesce(f.settled_at, k.closed_at),
            result = CASE WHEN f.status IN ('settled', 'failed') THEN f.status ELSE 'safe' END
        FROM clem.expected_flow f, clem."case" k
        WHERE f.id = l.payment_id AND k.id = l.case_id
          AND (f.status IN ('settled', 'failed') OR k.step = 'closed'
               OR (k.step = 'accepting' AND k.confirming_event_id IS NOT NULL))"""))
    # The saved result belongs to one payment only when the case has one payment.
    link.execute(sa.text("""
        UPDATE clem.case_payment l SET cost = o.actual_cost, shortfall_happened = o.shortfall_happened, note = o.note
        FROM clem.outcome o WHERE o.case_id = l.case_id AND l.result IS NOT NULL
          AND (SELECT count(*) FROM clem.case_payment x WHERE x.case_id = l.case_id) = 1"""))


def _stop_on_rows_that_break_a_rule() -> None:
    broken = 0
    for title, columns, status in (("Two open proposals in one case", "case_id", "pending"),
                                   ("Two open proposals for one payment", "payment_id", "pending"),
                                   ("Two approved proposals on one card", "case_id, card_version", "approved")):
        broken += _list(title, f"""
            SELECT * FROM (SELECT id, case_id, card_version, option, amount, status, payment_id,
                                  count(*) OVER (PARTITION BY {columns}) AS same
                           FROM clem.proposal WHERE status = '{status}') p
            WHERE same > 1 {"AND payment_id IS NOT NULL" if columns == "payment_id" else ""} ORDER BY id""", quiet=True)
    if broken:
        raise RuntimeError(f"The upgrade stopped: {broken} saved proposals break a new rule. They are listed above.")


def _list(title: str, query: str, quiet: bool = False) -> int:
    rows = op.get_bind().execute(sa.text(query)).all()
    if rows or not quiet:
        log.warning("%s: %d", title, len(rows))
    for row in rows:
        log.warning("  Proposal %s: case %s, card %s, %s, amount %s, %s", *row[:6])
    return len(rows)


def downgrade() -> None:
    link = op.get_bind()
    link.execute(IMMEDIATE)
    mixed = link.scalars(sa.text("""
        SELECT case_id FROM clem.proposal WHERE status IN ('approved', 'failed') AND payment_id IS NOT NULL
        GROUP BY case_id HAVING count(DISTINCT payment_id) > 1 ORDER BY case_id""")).all()
    if mixed:
        raise RuntimeError(f"The undo stopped: {len(mixed)} cases have decisions about two payments, and the older "
                           f"CLEM can show only one. Cases: {', '.join(map(str, mixed))}.")
    op.execute("DROP TRIGGER proposal_keep_approved ON clem.proposal")
    op.execute("DROP FUNCTION clem.keep_approved()")
    for name in (LIVE_QUEUE, LIVE_PAYMENT, OPEN_PAYMENT, OPEN_CASE):
        op.drop_index(name, table_name='proposal', schema='clem')
    op.execute("ALTER TABLE clem.proposal DROP CONSTRAINT proposal_is_linked")
    op.execute("""UPDATE clem.proposal p SET status = CASE WHEN r.failed THEN 'failed' ELSE 'stale' END
                  FROM (SELECT proposal_id, bool_or(result = 'failed') AS failed FROM clem.proposal_result
                        WHERE result IN ('failed', 'out_of_date', 'replaced') GROUP BY proposal_id) r
                  WHERE r.proposal_id = p.id""")
    op.drop_table('proposal_result', schema='clem')
    op.drop_table('case_payment', schema='clem')
    for name in ('funding_reference', 'instruction_id', 'payment_id'):
        op.drop_column('proposal', name, schema='clem')
