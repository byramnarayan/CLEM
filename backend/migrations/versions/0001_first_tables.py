"""first tables"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None

ADD_ONLY = ("event", "decision_card", "case_event", "forecast", "feedback")


def upgrade() -> None:
    op.create_table('app_state',
    sa.Column('key', sa.String(length=40), nullable=False),
    sa.Column('value', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.PrimaryKeyConstraint('key'),
    schema='clem'
    )
    op.create_table('counterparty',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('group_name', sa.String(length=40), nullable=False),
    sa.Column('clearing_agent', sa.String(length=80), nullable=False),
    sa.Column('tolerance_minutes', sa.Integer(), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('name'),
    schema='clem'
    )
    op.create_table('event',
    sa.Column('id', sa.Integer(), autoincrement=False, nullable=False),
    sa.Column('source', sa.String(length=40), nullable=False),
    sa.Column('message_id', sa.String(length=80), nullable=False),
    sa.Column('type', sa.String(length=40), nullable=False),
    sa.Column('happened_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('learned_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('raw', sa.Text(), nullable=True),
    sa.Column('corrects_id', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['corrects_id'], ['clem.event.id'], initially='DEFERRED', deferrable=True),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('source', 'message_id'),
    schema='clem'
    )
    op.create_table('feed',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=40), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('limit_minutes', sa.Integer(), nullable=False),
    sa.Column('last_heartbeat', sa.DateTime(timezone=True), nullable=False),
    sa.Column('state', sa.String(length=20), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('code'),
    schema='clem'
    )
    op.create_table('model_version',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('params', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('metrics', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('trained_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('trained_by', sa.String(length=80), nullable=False),
    sa.Column('decided_by', sa.String(length=80), nullable=True),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('note', sa.Text(), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('version'),
    schema='clem'
    )
    op.create_table('setting',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('key', sa.String(length=60), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('value', sa.Numeric(precision=20, scale=6), nullable=True),
    sa.Column('set_by', sa.String(length=80), nullable=False),
    sa.Column('approved_by', sa.String(length=80), nullable=False),
    sa.Column('valid_from', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('key', 'version'),
    schema='clem'
    )
    op.create_table('sim_event',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('due_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('kind', sa.String(length=30), nullable=False),
    sa.Column('label', sa.String(length=60), nullable=False),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('done', sa.Boolean(), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    schema='clem'
    )
    op.create_table('user',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('username', sa.String(length=40), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('role', sa.String(length=30), nullable=False),
    sa.Column('password_hash', sa.String(length=200), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('username'),
    schema='clem'
    )
    op.create_table('account',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=40), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('correspondent', sa.String(length=80), nullable=False),
    sa.Column('currency', sa.String(length=3), nullable=False),
    sa.Column('opening_balance', sa.Numeric(precision=20, scale=2), nullable=False),
    sa.Column('has_unscheduled', sa.Boolean(), nullable=False),
    sa.Column('feed_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['feed_id'], ['clem.feed.id'], initially='DEFERRED', deferrable=True),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('code'),
    schema='clem'
    )
    op.create_table('bank_message',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('event_id', sa.Integer(), nullable=False),
    sa.Column('counterparty_id', sa.Integer(), nullable=True),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('received_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('category', sa.String(length=40), nullable=True),
    sa.Column('category_by', sa.String(length=60), nullable=True),
    sa.ForeignKeyConstraint(['counterparty_id'], ['clem.counterparty.id'], initially='DEFERRED', deferrable=True),
    sa.ForeignKeyConstraint(['event_id'], ['clem.event.id'], initially='DEFERRED', deferrable=True),
    sa.PrimaryKeyConstraint('id'),
    schema='clem'
    )
    op.create_table('feedback',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('case_ref', sa.String(length=200), nullable=False),
    sa.Column('case_key', sa.String(length=80), nullable=False),
    sa.Column('old_value', sa.String(length=80), nullable=False),
    sa.Column('new_value', sa.String(length=80), nullable=False),
    sa.Column('reason_code', sa.String(length=40), nullable=False),
    sa.Column('reason_text', sa.Text(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=True),
    sa.Column('user_name', sa.String(length=80), nullable=False),
    sa.Column('at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('features', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('context', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('source', sa.String(length=20), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['clem.user.id'], initially='DEFERRED', deferrable=True),
    sa.PrimaryKeyConstraint('id'),
    schema='clem'
    )
    op.create_table('limit_suggestion',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('counterparty_id', sa.Integer(), nullable=False),
    sa.Column('old_minutes', sa.Integer(), nullable=False),
    sa.Column('new_minutes', sa.Integer(), nullable=False),
    sa.Column('evidence', sa.Text(), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('made_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('decided_by', sa.String(length=80), nullable=True),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint('new_minutes BETWEEN 5 AND 60', name='limit_range'),
    sa.ForeignKeyConstraint(['counterparty_id'], ['clem.counterparty.id'], initially='DEFERRED', deferrable=True),
    sa.PrimaryKeyConstraint('id'),
    schema='clem'
    )
    op.create_table('receipt_history',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('counterparty_id', sa.Integer(), nullable=False),
    sa.Column('due_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('delay_minutes', sa.Integer(), nullable=False),
    sa.Column('amount', sa.Numeric(precision=20, scale=2), nullable=False),
    sa.Column('source', sa.String(length=20), nullable=False),
    sa.ForeignKeyConstraint(['counterparty_id'], ['clem.counterparty.id'], initially='DEFERRED', deferrable=True),
    sa.PrimaryKeyConstraint('id'),
    schema='clem'
    )
    op.create_index(op.f('ix_clem_receipt_history_counterparty_id'), 'receipt_history', ['counterparty_id'], unique=False, schema='clem')  # noqa: E501
    op.create_table('setting_change',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('key', sa.String(length=60), nullable=False),
    sa.Column('old_value', sa.Numeric(precision=20, scale=6), nullable=True),
    sa.Column('new_value', sa.Numeric(precision=20, scale=6), nullable=False),
    sa.Column('reason', sa.String(length=400), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('proposed_by_id', sa.Integer(), nullable=False),
    sa.Column('proposed_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('decided_by_id', sa.Integer(), nullable=True),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint('decided_by_id <> proposed_by_id', name='setting_two_people'),
    sa.ForeignKeyConstraint(['decided_by_id'], ['clem.user.id'], initially='DEFERRED', deferrable=True),
    sa.ForeignKeyConstraint(['proposed_by_id'], ['clem.user.id'], initially='DEFERRED', deferrable=True),
    sa.PrimaryKeyConstraint('id'),
    schema='clem'
    )
    op.create_table('expected_flow',
    sa.Column('id', sa.Integer(), autoincrement=False, nullable=False),
    sa.Column('reference', sa.String(length=60), nullable=False),
    sa.Column('account_id', sa.Integer(), nullable=False),
    sa.Column('counterparty_id', sa.Integer(), nullable=False),
    sa.Column('direction', sa.String(length=3), nullable=False),
    sa.Column('kind', sa.String(length=40), nullable=False),
    sa.Column('amount', sa.Numeric(precision=20, scale=2), nullable=False),
    sa.Column('due_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('hard_deadline', sa.Boolean(), nullable=False),
    sa.Column('late_charge', sa.Numeric(precision=20, scale=2), nullable=True),
    sa.Column('settled_amount', sa.Numeric(precision=20, scale=2), nullable=False),
    sa.Column('settled_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.ForeignKeyConstraint(['account_id'], ['clem.account.id'], initially='DEFERRED', deferrable=True),
    sa.ForeignKeyConstraint(['counterparty_id'], ['clem.counterparty.id'], initially='DEFERRED', deferrable=True),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('reference'),
    schema='clem'
    )
    op.create_index('ix_expected_open', 'expected_flow', ['status', 'due_at'], unique=False, schema='clem')
    op.create_table('feedback_result',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('feedback_id', sa.Integer(), nullable=False),
    sa.Column('supported', sa.Boolean(), nullable=False),
    sa.Column('note', sa.Text(), nullable=False),
    sa.ForeignKeyConstraint(['feedback_id'], ['clem.feedback.id'], initially='DEFERRED', deferrable=True),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('feedback_id'),
    schema='clem'
    )
    op.create_table('forecast',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('account_id', sa.Integer(), nullable=False),
    sa.Column('made_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('model', sa.String(length=60), nullable=False),
    sa.Column('slots', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['account_id'], ['clem.account.id'], initially='DEFERRED', deferrable=True),
    sa.PrimaryKeyConstraint('id'),
    schema='clem'
    )
    op.create_table('movement',
    sa.Column('id', sa.Integer(), autoincrement=False, nullable=False),
    sa.Column('event_id', sa.Integer(), nullable=False),
    sa.Column('account_id', sa.Integer(), nullable=False),
    sa.Column('counterparty_id', sa.Integer(), nullable=True),
    sa.Column('direction', sa.String(length=3), nullable=False),
    sa.Column('amount', sa.Numeric(precision=20, scale=2), nullable=False),
    sa.Column('reference', sa.String(length=80), nullable=False),
    sa.Column('booked_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.ForeignKeyConstraint(['account_id'], ['clem.account.id'], initially='DEFERRED', deferrable=True),
    sa.ForeignKeyConstraint(['counterparty_id'], ['clem.counterparty.id'], initially='DEFERRED', deferrable=True),
    sa.ForeignKeyConstraint(['event_id'], ['clem.event.id'], initially='DEFERRED', deferrable=True),
    sa.PrimaryKeyConstraint('id'),
    schema='clem'
    )
    op.create_table('unscheduled_day',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('account_id', sa.Integer(), nullable=False),
    sa.Column('day', sa.Date(), nullable=False),
    sa.Column('slots', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['account_id'], ['clem.account.id'], initially='DEFERRED', deferrable=True),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('account_id', 'day'),
    schema='clem'
    )
    op.create_table('match',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('expected_id', sa.Integer(), nullable=False),
    sa.Column('movement_id', sa.Integer(), nullable=False),
    sa.Column('rule', sa.String(length=120), nullable=False),
    sa.Column('amount', sa.Numeric(precision=20, scale=2), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.ForeignKeyConstraint(['expected_id'], ['clem.expected_flow.id'], initially='DEFERRED', deferrable=True),
    sa.ForeignKeyConstraint(['movement_id'], ['clem.movement.id'], initially='DEFERRED', deferrable=True),
    sa.PrimaryKeyConstraint('id'),
    schema='clem'
    )
    op.create_table('payment_instruction',
    sa.Column('id', sa.Integer(), autoincrement=False, nullable=False),
    sa.Column('event_id', sa.Integer(), nullable=False),
    sa.Column('account_id', sa.Integer(), nullable=False),
    sa.Column('counterparty_id', sa.Integer(), nullable=True),
    sa.Column('expected_id', sa.Integer(), nullable=True),
    sa.Column('amount', sa.Numeric(precision=20, scale=2), nullable=False),
    sa.Column('reference', sa.String(length=80), nullable=False),
    sa.Column('release_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('hard_deadline', sa.Boolean(), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.ForeignKeyConstraint(['account_id'], ['clem.account.id'], initially='DEFERRED', deferrable=True),
    sa.ForeignKeyConstraint(['counterparty_id'], ['clem.counterparty.id'], initially='DEFERRED', deferrable=True),
    sa.ForeignKeyConstraint(['event_id'], ['clem.event.id'], initially='DEFERRED', deferrable=True),
    sa.ForeignKeyConstraint(['expected_id'], ['clem.expected_flow.id'], initially='DEFERRED', deferrable=True),
    sa.PrimaryKeyConstraint('id'),
    schema='clem'
    )
    op.create_table('case',
    sa.Column('id', sa.Integer(), autoincrement=False, nullable=False),
    sa.Column('key', sa.String(length=80), nullable=False),
    sa.Column('type', sa.String(length=30), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('step', sa.String(length=20), nullable=False),
    sa.Column('owner_id', sa.Integer(), nullable=False),
    sa.Column('account_id', sa.Integer(), nullable=True),
    sa.Column('expected_id', sa.Integer(), nullable=True),
    sa.Column('movement_id', sa.Integer(), nullable=True),
    sa.Column('instruction_id', sa.Integer(), nullable=True),
    sa.Column('feed_id', sa.Integer(), nullable=True),
    sa.Column('payment_id', sa.Integer(), nullable=True),
    sa.Column('critical', sa.Boolean(), nullable=False),
    sa.Column('critical_by', sa.String(length=20), nullable=False),
    sa.Column('rule_critical', sa.Boolean(), nullable=False),
    sa.Column('priority', sa.Numeric(precision=6, scale=3), nullable=False),
    sa.Column('features', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('clock_ends_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('clock_label', sa.String(length=80), nullable=True),
    sa.Column('reminded', sa.Boolean(), nullable=False),
    sa.Column('escalated', sa.Boolean(), nullable=False),
    sa.Column('opened_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('closed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('confirming_event_id', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['account_id'], ['clem.account.id'], initially='DEFERRED', deferrable=True),
    sa.ForeignKeyConstraint(['confirming_event_id'], ['clem.event.id'], initially='DEFERRED', deferrable=True),
    sa.ForeignKeyConstraint(['expected_id'], ['clem.expected_flow.id'], initially='DEFERRED', deferrable=True),
    sa.ForeignKeyConstraint(['feed_id'], ['clem.feed.id'], initially='DEFERRED', deferrable=True),
    sa.ForeignKeyConstraint(['instruction_id'], ['clem.payment_instruction.id'], initially='DEFERRED', deferrable=True),
    sa.ForeignKeyConstraint(['movement_id'], ['clem.movement.id'], initially='DEFERRED', deferrable=True),
    sa.ForeignKeyConstraint(['owner_id'], ['clem.user.id'], initially='DEFERRED', deferrable=True),
    sa.ForeignKeyConstraint(['payment_id'], ['clem.expected_flow.id'], initially='DEFERRED', deferrable=True),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('key'),
    schema='clem'
    )
    op.create_table('case_event',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('case_id', sa.Integer(), nullable=False),
    sa.Column('move', sa.String(length=30), nullable=False),
    sa.Column('by', sa.String(length=80), nullable=False),
    sa.Column('at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('evidence', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['case_id'], ['clem.case.id'], initially='DEFERRED', deferrable=True),
    sa.PrimaryKeyConstraint('id'),
    schema='clem'
    )
    op.create_index(op.f('ix_clem_case_event_case_id'), 'case_event', ['case_id'], unique=False, schema='clem')
    op.create_table('decision_card',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('case_id', sa.Integer(), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('made_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('advice', sa.String(length=20), nullable=False),
    sa.Column('headline', sa.String(length=200), nullable=False),
    sa.Column('option', sa.String(length=30), nullable=True),
    sa.Column('amount', sa.Numeric(precision=20, scale=2), nullable=False),
    sa.Column('decide_by', sa.DateTime(timezone=True), nullable=True),
    sa.Column('probability', sa.Numeric(precision=6, scale=4), nullable=True),
    sa.Column('inputs', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('result', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['case_id'], ['clem.case.id'], initially='DEFERRED', deferrable=True),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('case_id', 'version'),
    schema='clem'
    )
    op.create_index(op.f('ix_clem_decision_card_case_id'), 'decision_card', ['case_id'], unique=False, schema='clem')
    op.create_table('investigation',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('case_id', sa.Integer(), nullable=False),
    sa.Column('made_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('mode', sa.String(length=20), nullable=False),
    sa.Column('model', sa.String(length=80), nullable=True),
    sa.Column('cause', sa.Text(), nullable=False),
    sa.Column('claims', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('rejected_claims', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('draft', sa.Text(), nullable=False),
    sa.Column('tool_calls', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('seconds', sa.Numeric(precision=6, scale=1), nullable=False),
    sa.Column('note', sa.Text(), nullable=False),
    sa.ForeignKeyConstraint(['case_id'], ['clem.case.id'], initially='DEFERRED', deferrable=True),
    sa.PrimaryKeyConstraint('id'),
    schema='clem'
    )
    op.create_index(op.f('ix_clem_investigation_case_id'), 'investigation', ['case_id'], unique=False, schema='clem')
    op.create_table('outcome',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('case_id', sa.Integer(), nullable=False),
    sa.Column('predicted', sa.Numeric(precision=6, scale=4), nullable=True),
    sa.Column('shortfall_happened', sa.Boolean(), nullable=True),
    sa.Column('actual_cost', sa.Numeric(precision=20, scale=2), nullable=False),
    sa.Column('note', sa.Text(), nullable=False),
    sa.Column('recorded_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['case_id'], ['clem.case.id'], initially='DEFERRED', deferrable=True),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('case_id'),
    schema='clem'
    )
    op.create_table('proposal',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('case_id', sa.Integer(), nullable=False),
    sa.Column('card_version', sa.Integer(), nullable=False),
    sa.Column('option', sa.String(length=30), nullable=False),
    sa.Column('amount', sa.Numeric(precision=20, scale=2), nullable=False),
    sa.Column('reason', sa.String(length=400), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('proposed_by_id', sa.Integer(), nullable=False),
    sa.Column('proposed_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('decided_by_id', sa.Integer(), nullable=True),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('decision_reason', sa.String(length=400), nullable=True),
    sa.CheckConstraint('decided_by_id <> proposed_by_id', name='proposal_two_people'),
    sa.ForeignKeyConstraint(['case_id'], ['clem.case.id'], initially='DEFERRED', deferrable=True),
    sa.ForeignKeyConstraint(['decided_by_id'], ['clem.user.id'], initially='DEFERRED', deferrable=True),
    sa.ForeignKeyConstraint(['proposed_by_id'], ['clem.user.id'], initially='DEFERRED', deferrable=True),
    sa.PrimaryKeyConstraint('id'),
    schema='clem'
    )
    op.create_index(op.f('ix_clem_proposal_case_id'), 'proposal', ['case_id'], unique=False, schema='clem')

    # Records are only ever added. The database itself refuses to change or delete them.
    op.execute("""
        CREATE FUNCTION clem.refuse_change() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Rows in % can only be added', TG_TABLE_NAME;
        END $$
    """)
    for table in ADD_ONLY:
        op.execute(f"""
            CREATE TRIGGER {table}_add_only BEFORE UPDATE OR DELETE ON clem.{table}
            FOR EACH ROW EXECUTE FUNCTION clem.refuse_change()
        """)


def downgrade() -> None:
    op.drop_index(op.f('ix_clem_proposal_case_id'), table_name='proposal', schema='clem')
    op.drop_table('proposal', schema='clem')
    op.drop_table('outcome', schema='clem')
    op.drop_index(op.f('ix_clem_investigation_case_id'), table_name='investigation', schema='clem')
    op.drop_table('investigation', schema='clem')
    op.drop_index(op.f('ix_clem_decision_card_case_id'), table_name='decision_card', schema='clem')
    op.drop_table('decision_card', schema='clem')
    op.drop_index(op.f('ix_clem_case_event_case_id'), table_name='case_event', schema='clem')
    op.drop_table('case_event', schema='clem')
    op.drop_table('case', schema='clem')
    op.drop_table('payment_instruction', schema='clem')
    op.drop_table('match', schema='clem')
    op.drop_table('unscheduled_day', schema='clem')
    op.drop_table('movement', schema='clem')
    op.drop_table('forecast', schema='clem')
    op.drop_table('feedback_result', schema='clem')
    op.drop_index('ix_expected_open', table_name='expected_flow', schema='clem')
    op.drop_table('expected_flow', schema='clem')
    op.drop_table('setting_change', schema='clem')
    op.drop_index(op.f('ix_clem_receipt_history_counterparty_id'), table_name='receipt_history', schema='clem')
    op.drop_table('receipt_history', schema='clem')
    op.drop_table('limit_suggestion', schema='clem')
    op.drop_table('feedback', schema='clem')
    op.drop_table('bank_message', schema='clem')
    op.drop_table('account', schema='clem')
    op.drop_table('user', schema='clem')
    op.drop_table('sim_event', schema='clem')
    op.drop_table('setting', schema='clem')
    op.drop_table('model_version', schema='clem')
    op.drop_table('feed', schema='clem')
    op.drop_table('event', schema='clem')
    op.drop_table('counterparty', schema='clem')
    op.drop_table('app_state', schema='clem')
    op.execute("DROP FUNCTION clem.refuse_change()")
