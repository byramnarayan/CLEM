"""plans for each account, the cases that they cover, and accounts whose cash may be moved

No card, proposal or balance changes. The planner itself is a setting, and it is off.

The undo stops while a proposal was made on a plan, because its reason would be lost.
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None

IMMEDIATE = sa.text("SET CONSTRAINTS ALL IMMEDIATE")
LATER = {'deferrable': True, 'initially': 'DEFERRED'}


def upgrade() -> None:
    op.get_bind().execute(IMMEDIATE)
    op.create_table('plan',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('account_id', sa.Integer(), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('made_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('headline', sa.String(length=200), nullable=False),
    sa.Column('facts', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('result', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['account_id'], ['clem.account.id'], **LATER),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('account_id', 'version'),
    schema='clem'
    )
    op.execute('''CREATE TRIGGER plan_add_only BEFORE UPDATE OR DELETE ON clem.plan
                  FOR EACH ROW EXECUTE FUNCTION clem.refuse_change()''')
    op.create_table('plan_case',
    sa.Column('plan_id', sa.Integer(), nullable=False),
    sa.Column('case_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['plan_id'], ['clem.plan.id'], **LATER),
    sa.ForeignKeyConstraint(['case_id'], ['clem.case.id'], **LATER),
    sa.PrimaryKeyConstraint('plan_id', 'case_id'),
    schema='clem'
    )
    op.add_column('proposal', sa.Column('plan_id', sa.Integer(), nullable=True), schema='clem')
    op.create_foreign_key('proposal_plan_id_fkey', 'proposal', 'plan', ['plan_id'], ['id'], source_schema='clem',
                          referent_schema='clem', **LATER)
    op.add_column('account', sa.Column('may_move', sa.Boolean(), nullable=False, server_default='true'), schema='clem')


def downgrade() -> None:
    link = op.get_bind()
    link.execute(IMMEDIATE)
    made = link.scalar(sa.text("SELECT count(*) FROM clem.proposal WHERE plan_id IS NOT NULL"))
    if made:
        raise RuntimeError(f"The undo stopped: {made} proposals were made on a plan for an account.")
    op.drop_column('account', 'may_move', schema='clem')
    op.drop_constraint('proposal_plan_id_fkey', 'proposal', schema='clem', type_='foreignkey')
    op.drop_column('proposal', 'plan_id', schema='clem')
    op.drop_table('plan_case', schema='clem')
    op.drop_table('plan', schema='clem')
