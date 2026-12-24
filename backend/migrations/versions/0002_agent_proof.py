"""keep the records behind each explanation"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('investigation', sa.Column('records', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
                  schema='clem')


def downgrade() -> None:
    op.drop_column('investigation', 'records', schema='clem')
