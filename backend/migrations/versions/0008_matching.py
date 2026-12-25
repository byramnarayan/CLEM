"""how much of an entry belongs to a receipt, bank charges, and the reason of each match

The usual values stay in the database, so a program that does not know the new columns can still write.

Old rows get no excess and no charge, so every balance stays the same.

The undo stops while money is held as an excess or a receipt was closed with a charge. The older CLEM would count the
whole credit, or call the receipt late.
"""
import sqlalchemy as sa
from alembic import op

revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None

IMMEDIATE = sa.text("SET CONSTRAINTS ALL IMMEDIATE")
MATCH = (('rule_code', sa.String(length=30)), ('answered_by', sa.String(length=80)),
         ('answered_at', sa.DateTime(timezone=True)), ('answer_reason', sa.Text()))


def upgrade() -> None:
    op.get_bind().execute(IMMEDIATE)
    for table, name in (('movement', 'excess_amount'), ('expected_flow', 'charge_amount')):
        op.add_column(table, sa.Column(name, sa.Numeric(precision=20, scale=2), nullable=False, server_default='0'),
                      schema='clem')
    op.create_check_constraint('movement_excess', 'movement', 'excess_amount BETWEEN 0 AND amount', schema='clem')
    op.add_column('expected_flow', sa.Column('uetr', sa.String(length=40), nullable=True), schema='clem')
    op.add_column('match', sa.Column('reason', sa.Text(), nullable=False, server_default=''), schema='clem')
    for name, kind in MATCH:
        op.add_column('match', sa.Column(name, kind, nullable=True), schema='clem')


def downgrade() -> None:
    link = op.get_bind()
    link.execute(IMMEDIATE)
    held = link.scalar(sa.text("SELECT count(*) FROM clem.movement WHERE excess_amount > 0"))
    charges = link.scalar(sa.text("SELECT count(*) FROM clem.expected_flow WHERE charge_amount > 0"))
    extra = link.scalar(sa.text("SELECT count(*) FROM clem.case WHERE type = 'overpayment'"))
    if held or charges or extra:
        raise RuntimeError(f"The undo stopped: {held} entries have money under review, {charges} receipts have a bank "
                           f"charge, and {extra} cases are about extra money. The older CLEM cannot show them.")
    for name, _ in reversed(MATCH):
        op.drop_column('match', name, schema='clem')
    op.drop_column('match', 'reason', schema='clem')
    op.drop_column('expected_flow', 'uetr', schema='clem')
    op.drop_constraint('movement_excess', 'movement', schema='clem', type_='check')
    op.drop_column('expected_flow', 'charge_amount', schema='clem')
    op.drop_column('movement', 'excess_amount', schema='clem')
