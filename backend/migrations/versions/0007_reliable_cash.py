"""the status and references of bank entries, reversals, loaded files and the statement check

Old rows keep empty references, because nothing in them proves which number the bank used. Balances do not change.

The undo stops while an entry depends on the new rules, or while a person has answered a statement check. The older CLEM
would count that money in another way.
"""
import sqlalchemy as sa
from alembic import op

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None

IMMEDIATE = sa.text("SET CONSTRAINTS ALL IMMEDIATE")
LATER = {'deferrable': True, 'initially': 'DEFERRED'}
LIVE_ENTRY = ("entry_key IS NOT NULL AND status NOT IN ('replaced', 'not_counted') "
              "AND date_state IS DISTINCT FROM 'HELD_CONFLICT'")
MOVEMENT = (('bank_status', sa.String(length=10)), ('servicer_ref', sa.String(length=80)),
            ('uetr', sa.String(length=40)), ('end_to_end_id', sa.String(length=80)),
            ('entry_key', sa.String(length=200)), ('reverses_id', sa.Integer()), ('statement_id', sa.Integer()))
LINKS = (('movement', 'reverses_id', 'movement'), ('movement', 'statement_id', 'statement'),
         ('event', 'file_id', 'source_file'), ('event', 'copy_of_id', 'event'))


def upgrade() -> None:
    op.get_bind().execute(IMMEDIATE)
    op.create_table('source_file',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('fingerprint', sa.String(length=64), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('format', sa.String(length=20), nullable=False),
    sa.Column('loaded_by', sa.String(length=80), nullable=False),
    sa.Column('loaded_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('fingerprint'),
    schema='clem'
    )
    op.create_table('statement',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('account_id', sa.Integer(), nullable=False),
    sa.Column('file_id', sa.Integer(), nullable=True),
    sa.Column('number', sa.String(length=80), nullable=False),
    sa.Column('page', sa.Integer(), nullable=False),
    sa.Column('last_page', sa.Boolean(), nullable=False),
    sa.Column('intraday', sa.Boolean(), nullable=False),
    sa.Column('opens_day', sa.Boolean(), nullable=False),
    sa.Column('opening', sa.Numeric(precision=20, scale=2), nullable=True),
    sa.Column('closing', sa.Numeric(precision=20, scale=2), nullable=True),
    sa.Column('entries_total', sa.Numeric(precision=20, scale=2), nullable=False),
    sa.Column('business_date', sa.Date(), nullable=False),
    sa.Column('state', sa.String(length=20), nullable=False),
    sa.Column('reason', sa.Text(), nullable=False),
    sa.Column('answered_by', sa.String(length=80), nullable=True),
    sa.Column('answered_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('answer_reason', sa.Text(), nullable=True),
    sa.ForeignKeyConstraint(['account_id'], ['clem.account.id'], **LATER),
    sa.ForeignKeyConstraint(['file_id'], ['clem.source_file.id'], **LATER),
    sa.PrimaryKeyConstraint('id'),
    schema='clem'
    )
    op.create_index(op.f('ix_clem_statement_account_id'), 'statement', ['account_id'], unique=False, schema='clem')
    op.add_column('account', sa.Column('opening_balance_date', sa.Date(), nullable=True), schema='clem')
    for name in ('file_id', 'copy_of_id'):
        op.add_column('event', sa.Column(name, sa.Integer(), nullable=True), schema='clem')
    for name, kind in MOVEMENT:
        op.add_column('movement', sa.Column(name, kind, nullable=True), schema='clem')
    op.add_column('movement', sa.Column('is_reversal', sa.Boolean(), nullable=False, server_default=sa.false()),
                  schema='clem')
    op.alter_column('movement', 'is_reversal', server_default=None, schema='clem')
    for table, column, target in LINKS:
        op.create_foreign_key(f'{table}_{column}_fkey', table, target, [column], ['id'], source_schema='clem',
                              referent_schema='clem', **LATER)
    op.create_index('uq_movement_live_entry', 'movement', ['entry_key'], unique=True, schema='clem',
                    postgresql_where=sa.text(LIVE_ENTRY))


def downgrade() -> None:
    link = op.get_bind()
    link.execute(IMMEDIATE)
    entries = link.scalar(sa.text("""
        SELECT count(*) FROM clem.movement WHERE is_reversal OR status IN ('reversal', 'reversed')
        OR status = 'held' AND date_state IN ('HELD_PENDING', 'HELD_INFO', 'HELD_CONFLICT', 'HELD_POSSIBLE_COPY',
                                              'HELD_REVERSAL')"""))
    if entries:
        raise RuntimeError(f"The undo stopped: {entries} entries are pending, copied or reversed, and the older CLEM "
                           "would count them in another way.")
    answers = link.scalar(sa.text("SELECT count(*) FROM clem.statement WHERE answered_by IS NOT NULL"))
    if answers:
        raise RuntimeError(f"The undo stopped: it would lose {answers} answers about statement checks.")
    op.drop_index('uq_movement_live_entry', table_name='movement', schema='clem')
    for table, column, _ in LINKS:
        op.drop_constraint(f'{table}_{column}_fkey', table, schema='clem', type_='foreignkey')
    op.drop_column('movement', 'is_reversal', schema='clem')
    for name, _ in reversed(MOVEMENT):
        op.drop_column('movement', name, schema='clem')
    for name in ('copy_of_id', 'file_id'):
        op.drop_column('event', name, schema='clem')
    op.drop_column('account', 'opening_balance_date', schema='clem')
    op.drop_index(op.f('ix_clem_statement_account_id'), table_name='statement', schema='clem')
    op.drop_table('statement', schema='clem')
    op.drop_table('source_file', schema='clem')
