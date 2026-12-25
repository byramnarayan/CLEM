"""holidays of a calendar, and payouts that repeat

Every approved version stays in reference_change. These tables hold only what works now.

The undo stops while there are approved holidays or payouts.
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0013'
down_revision = '0012'
branch_labels = None
depends_on = None

IMMEDIATE = sa.text("SET CONSTRAINTS ALL IMMEDIATE")
LATER = {'deferrable': True, 'initially': 'DEFERRED'}
JSONB = postgresql.JSONB(astext_type=sa.Text())
MONEY = sa.Numeric(precision=20, scale=2)


def upgrade() -> None:
    op.get_bind().execute(IMMEDIATE)
    op.create_table('calendar_holiday',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('calendar_id', sa.Integer(), nullable=False),
    sa.Column('day', sa.Date(), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('closes_early', sa.String(length=5), nullable=True),
    sa.Column('counts', sa.Boolean(), nullable=False),
    sa.Column('known_on', sa.Date(), nullable=False),
    sa.ForeignKeyConstraint(['calendar_id'], ['clem.calendar.id'], **LATER),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('calendar_id', 'day'),
    schema='clem'
    )
    op.create_table('repeating_payment',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('key', sa.String(length=80), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('account_id', sa.Integer(), nullable=False),
    sa.Column('counterparty_id', sa.Integer(), nullable=False),
    sa.Column('direction', sa.String(length=3), nullable=False),
    sa.Column('amount', MONEY, nullable=False),
    sa.Column('at_time', sa.String(length=5), nullable=False),
    sa.Column('hard_deadline', sa.Boolean(), nullable=False),
    sa.Column('late_charge', MONEY, nullable=True),
    sa.Column('repeats', sa.String(length=20), nullable=False),
    sa.Column('on_day', sa.Integer(), nullable=True),
    sa.Column('if_closed', sa.String(length=20), nullable=False),
    sa.Column('starts', sa.Date(), nullable=False),
    sa.Column('ends', sa.Date(), nullable=True),
    sa.Column('cleaned', JSONB, nullable=False, server_default='[]'),
    sa.Column('cleaned_by', sa.String(length=80), nullable=True),
    sa.ForeignKeyConstraint(['account_id'], ['clem.account.id'], **LATER),
    sa.ForeignKeyConstraint(['counterparty_id'], ['clem.counterparty.id'], **LATER),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('key'),
    schema='clem'
    )


def downgrade() -> None:
    link = op.get_bind()
    link.execute(IMMEDIATE)
    found = link.scalar(sa.text("SELECT (SELECT count(*) FROM clem.calendar_holiday) + "
                                "(SELECT count(*) FROM clem.repeating_payment)"))
    if found:
        raise RuntimeError(f"The undo stopped: there are {found} approved holidays and repeating payouts.")
    op.drop_table('repeating_payment', schema='clem')
    op.drop_table('calendar_holiday', schema='clem')
