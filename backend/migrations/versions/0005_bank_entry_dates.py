"""dates of bank entries, held entries, and the history of status changes

Old rows are filled from their saved dates. A date that the old reader did not save correctly stays empty, and the
row is listed. Balances do not change: `counted_on` keeps the day on which CLEM already counted the row.

The undo removes the status history, so it stops while there is any. To save the history to a file first, run:
    alembic -x history_file=C:/path/history.csv downgrade 0004
"""
import csv
import logging
from pathlib import Path

import sqlalchemy as sa
from alembic import context, op
from sqlalchemy.dialects import postgresql

from app.core.config import get_settings

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None

log = logging.getLogger("clem.setup")
# PostgreSQL cannot change a table while links to it still wait to be checked.
IMMEDIATE = sa.text("SET CONSTRAINTS ALL IMMEDIATE")
NOT_PROVEN = "booking date not proven: this entry was read before the date check"
# The old MT reader saved the value date as the booking date. The old camt reader turned a date into 00:00 UTC.
FROM_MT = "e.raw IS NOT NULL AND e.raw NOT LIKE '%<%'"
DATE_ONLY = r"""e.raw ~ '<([A-Za-z0-9]+:)?BookgDt>\s*<([A-Za-z0-9]+:)?Dt>'
    AND (m.booked_at AT TIME ZONE 'UTC')::time = '00:00'"""


def upgrade() -> None:
    op.create_table('movement_change',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('movement_id', sa.Integer(), nullable=False),
    sa.Column('old_status', sa.String(length=20), nullable=False),
    sa.Column('new_status', sa.String(length=20), nullable=False),
    sa.Column('by', sa.String(length=80), nullable=False),
    sa.Column('at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('reason', sa.Text(), nullable=False),
    sa.ForeignKeyConstraint(['movement_id'], ['clem.movement.id'], deferrable=True, initially='DEFERRED'),
    sa.PrimaryKeyConstraint('id'),
    schema='clem'
    )
    op.create_index(op.f('ix_clem_movement_change_movement_id'), 'movement_change', ['movement_id'], unique=False,
                    schema='clem')
    op.execute("""CREATE TRIGGER movement_change_add_only BEFORE UPDATE OR DELETE ON clem.movement_change
                  FOR EACH ROW EXECUTE FUNCTION clem.refuse_change()""")
    for column in (
        sa.Column('booking_date', sa.Date(), nullable=True),
        sa.Column('value_date', sa.Date(), nullable=True),
        sa.Column('received_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('date_state', sa.String(length=20), nullable=True),
        sa.Column('date_notes', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('counted_on', sa.Date(), nullable=True),
    ):
        op.add_column('movement', column, schema='clem')
    op.alter_column('movement', 'booked_at', nullable=True, schema='clem')
    _fill_old_rows()
    op.alter_column('movement', 'received_at', nullable=False, schema='clem')
    op.alter_column('movement', 'date_notes', nullable=False, schema='clem')


def _fill_old_rows() -> None:
    link, zone = op.get_bind(), {"zone": get_settings().app_timezone}
    link.execute(IMMEDIATE)
    link.execute(sa.text("""
        UPDATE clem.movement m SET received_at = e.learned_at, date_notes = '[]',
            booking_date = (m.booked_at AT TIME ZONE :zone)::date, counted_on = (m.booked_at AT TIME ZONE :zone)::date
        FROM clem.event e WHERE e.id = m.event_id"""), zone)
    link.execute(sa.text(f"""
        UPDATE clem.movement m SET booked_at = NULL,
            booking_date = (m.booked_at AT TIME ZONE 'UTC')::date
        FROM clem.event e WHERE e.id = m.event_id AND {DATE_ONLY}""").execution_options(no_parameters=True))
    unproven = link.execute(sa.text(f"""
        UPDATE clem.movement m SET booked_at = NULL, booking_date = NULL,
            value_date = (m.booked_at AT TIME ZONE 'UTC')::date, date_notes = jsonb_build_array(CAST(:note AS text))
        FROM clem.event e WHERE e.id = m.event_id AND {FROM_MT}
        RETURNING m.id, e.source, e.message_id, m.reference, m.amount, m.value_date"""), {"note": NOT_PROVEN}).all()
    log.warning("Old bank entries whose booking date cannot be proven: %d", len(unproven))
    for row in sorted(unproven):
        log.warning("  MV-%s from %s, message %s, reference %s, amount %s, value date %s", *row)


def downgrade() -> None:
    link = op.get_bind()
    held = link.scalar(sa.text("""SELECT count(*) FROM clem.movement
                                   WHERE status IN ('held', 'replaced', 'not_counted')"""))
    if held:
        raise RuntimeError(f"The undo stopped: {held} entries do not count today, and the older CLEM would count them.")
    _save_history(link)
    link.execute(IMMEDIATE)
    # The event still has the time that the older CLEM used.
    op.execute("""UPDATE clem.movement m SET booked_at = e.happened_at FROM clem.event e
                  WHERE e.id = m.event_id AND m.booked_at IS NULL""")
    op.alter_column('movement', 'booked_at', nullable=False, schema='clem')
    for name in ('counted_on', 'date_notes', 'date_state', 'received_at', 'value_date', 'booking_date'):
        op.drop_column('movement', name, schema='clem')
    op.drop_index(op.f('ix_clem_movement_change_movement_id'), table_name='movement_change', schema='clem')
    op.drop_table('movement_change', schema='clem')


def _save_history(link) -> None:
    rows = link.execute(sa.text("SELECT * FROM clem.movement_change ORDER BY id")).mappings().all()
    if not rows:
        return
    name = context.get_x_argument(as_dictionary=True).get("history_file")
    if not name:
        raise RuntimeError(f"The undo stopped: movement_change has {len(rows)} rows. "
                           "Give -x history_file=PATH to save them first.")
    with Path(name).open("x", newline="", encoding="utf-8") as file:  # "x" never writes over another file
        writer = csv.DictWriter(file, rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
