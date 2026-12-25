"""what the forecast may know about a day: tests of it, for each account, the days on which salaries are paid, and which
of it a forecast used

Nothing is turned on by this. The undo stops while a person turned it on for an account.
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0014'
down_revision = '0013'
branch_labels = None
depends_on = None

IMMEDIATE = sa.text("SET CONSTRAINTS ALL IMMEDIATE")
LATER = {'deferrable': True, 'initially': 'DEFERRED'}
JSONB = postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    op.get_bind().execute(IMMEDIATE)
    op.add_column('forecast', sa.Column('covariates', JSONB, nullable=True), schema='clem')
    op.create_table('covariate_test',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('account_id', sa.Integer(), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('run_by', sa.String(length=80), nullable=False),
    sa.Column('result', JSONB, nullable=False),
    sa.Column('passed', sa.Boolean(), nullable=False),
    sa.Column('decision', sa.String(length=20), nullable=False),
    sa.Column('asked_by_id', sa.Integer(), nullable=True),
    sa.Column('answered_by_id', sa.Integer(), nullable=True),
    sa.Column('answered_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('reason', sa.Text(), nullable=True),
    sa.CheckConstraint("decision <> 'on' OR (passed AND answered_by_id IS NOT NULL AND "
                       "answered_by_id <> asked_by_id)", name='covariates_two_people'),
    sa.ForeignKeyConstraint(['account_id'], ['clem.account.id'], **LATER),
    sa.ForeignKeyConstraint(['asked_by_id'], ['clem.user.id'], **LATER),
    sa.ForeignKeyConstraint(['answered_by_id'], ['clem.user.id'], **LATER),
    sa.PrimaryKeyConstraint('id'),
    schema='clem'
    )
    op.create_table('pay_days',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('days', JSONB, nullable=False),
    sa.Column('known_on', sa.Date(), nullable=False),
    sa.Column('set_by_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['set_by_id'], ['clem.user.id'], **LATER),
    sa.PrimaryKeyConstraint('id'),
    schema='clem'
    )


def downgrade() -> None:
    link = op.get_bind()
    link.execute(IMMEDIATE)
    if link.scalar(sa.text("SELECT count(*) FROM clem.covariate_test WHERE decision = 'on'")):
        raise RuntimeError("The undo stopped: a person turned the extra knowledge on for an account.")
    op.drop_table('pay_days', schema='clem')
    op.drop_table('covariate_test', schema='clem')
    op.drop_column('forecast', 'covariates', schema='clem')
