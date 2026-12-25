"""a live system: its kind, the days of every account, and items that go on to the next day

A database is demo or live, and that never changes. A live one refuses to empty its tables, whatever the code says.

The undo stops in a live system, because its closed days would be lost.
"""
import sqlalchemy as sa
from alembic import op

revision = '0012'
down_revision = '0011'
branch_labels = None
depends_on = None

IMMEDIATE = sa.text("SET CONSTRAINTS ALL IMMEDIATE")
LATER = {'deferrable': True, 'initially': 'DEFERRED'}
MONEY = sa.Numeric(precision=20, scale=2)
MOMENT = sa.DateTime(timezone=True)
KEPT = ("event", "movement", "movement_change", "expected_flow", "match", "case", "case_event", "decision_card",
        "proposal", "proposal_result", "plan", "statement", "source_file", "outcome", "app_state", "user")


def upgrade() -> None:
    op.get_bind().execute(IMMEDIATE)
    op.create_table('system_kind',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('kind', sa.String(length=10), nullable=False),
    sa.CheckConstraint("id = 1 AND kind IN ('demo', 'live')", name='system_kind_one'),
    sa.PrimaryKeyConstraint('id'),
    schema='clem'
    )
    # A database that already has people comes from before this choice, so it is a demo.
    op.execute("""INSERT INTO clem.system_kind (id, kind) SELECT 1, 'demo' WHERE EXISTS (SELECT FROM clem."user")""")
    op.execute('''CREATE TRIGGER system_kind_fixed BEFORE UPDATE OR DELETE ON clem.system_kind
                  FOR EACH ROW EXECUTE FUNCTION clem.refuse_change()''')
    op.execute('''CREATE FUNCTION clem.refuse_emptying() RETURNS trigger LANGUAGE plpgsql AS $$
                  BEGIN
                    IF TG_TABLE_NAME = 'system_kind' OR EXISTS (SELECT FROM clem.system_kind WHERE kind = 'live') THEN
                      RAISE EXCEPTION 'This is a live system, so % is never emptied', TG_TABLE_NAME;
                    END IF;
                    RETURN NULL;
                  END $$''')
    op.create_table('account_day',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('account_id', sa.Integer(), nullable=False),
    sa.Column('day', sa.Date(), nullable=False),
    sa.Column('opening', MONEY, nullable=False),
    sa.Column('closing', MONEY, nullable=True),
    sa.Column('state', sa.String(length=20), nullable=False),
    sa.Column('bank_figure', MONEY, nullable=True),
    sa.Column('statement_id', sa.Integer(), nullable=True),
    sa.Column('correction', MONEY, nullable=False, server_default='0'),
    sa.Column('closed_at', MOMENT, nullable=True),
    sa.Column('answered_by', sa.String(length=80), nullable=True),
    sa.Column('answered_at', MOMENT, nullable=True),
    sa.Column('answer_reason', sa.Text(), nullable=True),
    sa.ForeignKeyConstraint(['account_id'], ['clem.account.id'], **LATER),
    sa.ForeignKeyConstraint(['statement_id'], ['clem.statement.id'], **LATER),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('account_id', 'day'),
    schema='clem'
    )
    op.create_index('uq_account_day_open', 'account_day', ['account_id'], unique=True, schema='clem',
                    postgresql_where=sa.text('closing IS NULL'))
    # After the close, only the word about the bank may still change. The figures never do.
    op.execute('''CREATE FUNCTION clem.keep_closed_day() RETURNS trigger LANGUAGE plpgsql AS $$
                  BEGIN
                    IF TG_OP = 'DELETE' OR (OLD.closing IS NOT NULL AND
                        (NEW.account_id, NEW.day, NEW.opening, NEW.closing, NEW.correction, NEW.closed_at)
                        IS DISTINCT FROM
                        (OLD.account_id, OLD.day, OLD.opening, OLD.closing, OLD.correction, OLD.closed_at)) THEN
                      RAISE EXCEPTION 'A closed day is history and cannot be changed';
                    END IF;
                    RETURN NEW;
                  END $$''')
    op.execute('''CREATE TRIGGER account_day_keep BEFORE UPDATE OR DELETE ON clem.account_day
                  FOR EACH ROW EXECUTE FUNCTION clem.keep_closed_day()''')
    for table in (*KEPT, "account_day", "system_kind"):
        op.execute(f'''CREATE TRIGGER {table}_not_emptied BEFORE TRUNCATE ON clem."{table}"
                       FOR EACH STATEMENT EXECUTE FUNCTION clem.refuse_emptying()''')
    op.add_column('expected_flow', sa.Column('carried_from', sa.Date(), nullable=True), schema='clem')
    op.add_column('account', sa.Column('file_due_by', sa.String(length=5), nullable=True), schema='clem')


def downgrade() -> None:
    link = op.get_bind()
    link.execute(IMMEDIATE)
    if link.scalar(sa.text("SELECT count(*) FROM clem.system_kind WHERE kind = 'live'")):
        raise RuntimeError("The undo stopped: this is a live system, and its closed days would be lost.")
    op.drop_column('account', 'file_due_by', schema='clem')
    op.drop_column('expected_flow', 'carried_from', schema='clem')
    for table in KEPT:
        op.execute(f'DROP TRIGGER {table}_not_emptied ON clem."{table}"')
    op.drop_table('account_day', schema='clem')
    op.drop_table('system_kind', schema='clem')
    op.execute('DROP FUNCTION clem.keep_closed_day()')
    op.execute('DROP FUNCTION clem.refuse_emptying()')
