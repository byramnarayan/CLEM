"""save stress scenarios, and the parts of a combined funding plan"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('stress_scenario',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('number', sa.Integer(), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('reason', sa.String(length=400), nullable=False),
    sa.Column('review_on', sa.Date(), nullable=False),
    sa.Column('problems', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('saved_by', sa.String(length=80), nullable=False),
    sa.Column('saved_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('number', 'version'),
    schema='clem'
    )
    op.create_table('stress_run',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('scenario_id', sa.Integer(), nullable=False),
    sa.Column('run_by', sa.String(length=80), nullable=False),
    sa.Column('run_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('problems', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('picture', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('result', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['scenario_id'], ['clem.stress_scenario.id'], deferrable=True, initially='DEFERRED'),
    sa.PrimaryKeyConstraint('id'),
    schema='clem'
    )
    op.create_index(op.f('ix_clem_stress_run_scenario_id'), 'stress_run', ['scenario_id'], unique=False, schema='clem')
    op.add_column('proposal', sa.Column('parts', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
                  schema='clem')


def downgrade() -> None:
    op.drop_column('proposal', 'parts', schema='clem')
    op.drop_table('stress_run', schema='clem')
    op.drop_table('stress_scenario', schema='clem')
