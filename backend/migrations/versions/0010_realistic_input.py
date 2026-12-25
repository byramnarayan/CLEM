"""your own accounts, banks, other names and history, calendars, and a waiting room for rows with a mistake

Nothing that exists changes: every account and bank of today is marked "made-up", and keeps CLEM's own business day.

The undo stops while there is data of your own, or a row that waits in quarantine, because it would be lost.
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0010'
down_revision = '0009'
branch_labels = None
depends_on = None

IMMEDIATE = sa.text("SET CONSTRAINTS ALL IMMEDIATE")
LATER = {'deferrable': True, 'initially': 'DEFERRED'}
JSONB = postgresql.JSONB(astext_type=sa.Text())
MOMENT = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.get_bind().execute(IMMEDIATE)
    calendar = op.create_table('calendar',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=20), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('time_zone', sa.String(length=60), nullable=True),
    sa.Column('opens', sa.String(length=40), nullable=False),
    sa.Column('closes', sa.String(length=5), nullable=True),
    sa.Column('open_days', JSONB, nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('code'),
    schema='clem'
    )
    every_day = [0, 1, 2, 3, 4, 5, 6]
    op.bulk_insert(calendar, [
        {'code': 'CLEM', 'name': "CLEM's own day", 'time_zone': None, 'opens': '00:00', 'closes': None,
         'open_days': every_day},
        {'code': 'IN', 'name': 'India, every day', 'time_zone': 'Asia/Kolkata', 'opens': '00:00', 'closes': None,
         'open_days': every_day},
        # Fedwire Funds Service, read on 2026-12-25: 9:00 p.m. ET of the day before until 7:00 p.m. ET, Monday to
        # Friday. https://www.frbservices.org/resources/financial-services/wires/operating-hours.html
        {'code': 'US', 'name': 'US dollar payments (Fedwire hours)', 'time_zone': 'America/New_York',
         'opens': '21:00 the evening before', 'closes': '19:00', 'open_days': [0, 1, 2, 3, 4]},
    ])
    op.add_column('feed', sa.Column('by_file', sa.Boolean(), nullable=False, server_default='false'), schema='clem')
    op.add_column('account', sa.Column('source', sa.String(length=20), nullable=False, server_default='made-up'),
                  schema='clem')
    op.add_column('account', sa.Column('minimum_balance', sa.Numeric(20, 2), nullable=False, server_default='0'),
                  schema='clem')
    op.add_column('account', sa.Column('calendar_id', sa.Integer(), nullable=True), schema='clem')
    op.create_foreign_key('account_calendar_id_fkey', 'account', 'calendar', ['calendar_id'], ['id'],
                          source_schema='clem', referent_schema='clem', **LATER)
    op.add_column('counterparty', sa.Column('source', sa.String(length=20), nullable=False, server_default='made-up'),
                  schema='clem')
    op.add_column('counterparty', sa.Column('bic', sa.String(length=11), nullable=True), schema='clem')
    op.add_column('counterparty', sa.Column('lei', sa.String(length=20), nullable=True), schema='clem')
    op.create_table('counterparty_alias',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('counterparty_id', sa.Integer(), nullable=False),
    sa.Column('alias', sa.String(length=80), nullable=False),
    sa.Column('clean', sa.String(length=80), nullable=False),
    sa.ForeignKeyConstraint(['counterparty_id'], ['clem.counterparty.id'], **LATER),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('clean'),
    schema='clem'
    )
    # Your own past days stand next to the made-up ones. One day can have both.
    op.add_column('unscheduled_day', sa.Column('source', sa.String(length=20), nullable=False,
                                               server_default='made-up'), schema='clem')
    op.drop_constraint('unscheduled_day_account_id_day_key', 'unscheduled_day', schema='clem', type_='unique')
    op.create_unique_constraint('unscheduled_day_account_id_day_source_key', 'unscheduled_day',
                                ['account_id', 'day', 'source'], schema='clem')
    for name in ('rows_read', 'rows_loaded', 'rows_quarantined'):
        op.add_column('source_file', sa.Column(name, sa.Integer(), nullable=True), schema='clem')
    op.add_column('source_file', sa.Column('kept', sa.Boolean(), nullable=False, server_default='false'),
                  schema='clem')
    op.create_table('reference_change',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('key', sa.String(length=80), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('old', JSONB, nullable=True),
    sa.Column('new', JSONB, nullable=False),
    sa.Column('file_id', sa.Integer(), nullable=True),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('proposed_by_id', sa.Integer(), nullable=False),
    sa.Column('proposed_at', MOMENT, nullable=False),
    sa.Column('decided_by_id', sa.Integer(), nullable=True),
    sa.Column('decided_at', MOMENT, nullable=True),
    sa.Column('reason', sa.Text(), nullable=True),
    sa.CheckConstraint("status <> 'approved' OR (decided_by_id IS NOT NULL AND decided_by_id <> proposed_by_id)",
                       name='reference_two_people'),
    sa.ForeignKeyConstraint(['file_id'], ['clem.source_file.id'], **LATER),
    sa.ForeignKeyConstraint(['proposed_by_id'], ['clem.user.id'], **LATER),
    sa.ForeignKeyConstraint(['decided_by_id'], ['clem.user.id'], **LATER),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('kind', 'key', 'version'),
    schema='clem'
    )
    op.create_index('uq_reference_waiting', 'reference_change', ['kind', 'key'], unique=True, schema='clem',
                    postgresql_where=sa.text("status = 'pending'"))
    op.execute('''CREATE FUNCTION clem.keep_answered() RETURNS trigger LANGUAGE plpgsql AS $$
                  BEGIN
                    IF TG_OP = 'DELETE' OR OLD.status <> 'pending' THEN
                      RAISE EXCEPTION 'A % row is history and cannot be changed', TG_TABLE_NAME;
                    END IF;
                    RETURN NEW;
                  END $$''')
    op.execute('''CREATE TRIGGER reference_change_keep BEFORE UPDATE OR DELETE ON clem.reference_change
                  FOR EACH ROW EXECUTE FUNCTION clem.keep_answered()''')
    op.create_table('quarantine_row',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('file_id', sa.Integer(), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('line', sa.Integer(), nullable=False),
    sa.Column('key', sa.String(length=200), nullable=False),
    sa.Column('values', JSONB, nullable=False),
    sa.Column('number_format', sa.String(length=20), nullable=False),
    sa.Column('problems', JSONB, nullable=False),
    sa.Column('accounts', JSONB, nullable=False),
    sa.Column('state', sa.String(length=20), nullable=False),
    sa.Column('made_at', MOMENT, nullable=False),
    sa.Column('corrected', JSONB, nullable=True),
    sa.Column('answered_by', sa.String(length=80), nullable=True),
    sa.Column('answered_at', MOMENT, nullable=True),
    sa.Column('reason', sa.Text(), nullable=True),
    sa.ForeignKeyConstraint(['file_id'], ['clem.source_file.id'], **LATER),
    sa.PrimaryKeyConstraint('id'),
    schema='clem'
    )
    op.create_index('ix_quarantine_state', 'quarantine_row', ['state', 'kind'], schema='clem')


def downgrade() -> None:
    link = op.get_bind()
    link.execute(IMMEDIATE)
    for what, table in {
        "accounts, banks or names of your own": "reference_change",
        "files with accounts, banks or history": "source_file WHERE kept",
        "rows in quarantine": "quarantine_row WHERE state = 'waiting'",
        "entries from an unknown bank": "movement WHERE date_state = 'HELD_UNKNOWN_BANK'",
    }.items():
        found = link.scalar(sa.text(f"SELECT count(*) FROM clem.{table}"))
        if found:
            raise RuntimeError(f"The undo stopped: there are {found} {what}.")
    op.drop_table('quarantine_row', schema='clem')
    op.drop_table('reference_change', schema='clem')
    op.execute('DROP FUNCTION clem.keep_answered()')
    for name in ('kept', 'rows_quarantined', 'rows_loaded', 'rows_read'):
        op.drop_column('source_file', name, schema='clem')
    op.drop_constraint('unscheduled_day_account_id_day_source_key', 'unscheduled_day', schema='clem', type_='unique')
    op.create_unique_constraint('unscheduled_day_account_id_day_key', 'unscheduled_day', ['account_id', 'day'],
                                schema='clem')
    op.drop_column('unscheduled_day', 'source', schema='clem')
    op.drop_table('counterparty_alias', schema='clem')
    for name in ('lei', 'bic', 'source'):
        op.drop_column('counterparty', name, schema='clem')
    op.drop_constraint('account_calendar_id_fkey', 'account', schema='clem', type_='foreignkey')
    for name in ('calendar_id', 'minimum_balance', 'source'):
        op.drop_column('account', name, schema='clem')
    op.execute("DELETE FROM clem.feed WHERE by_file")
    op.drop_column('feed', 'by_file', schema='clem')
    op.drop_table('calendar', schema='clem')
