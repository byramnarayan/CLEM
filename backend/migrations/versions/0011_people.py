"""people with their own email and password, the Admin role, and a second person for every new person

The demo people stay as they are: they have no email, and nobody can change them.

The undo stops while there is a person who is not a demo person, because their name stands in the history.
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None

IMMEDIATE = sa.text("SET CONSTRAINTS ALL IMMEDIATE")
LATER = {'deferrable': True, 'initially': 'DEFERRED'}
JSONB = postgresql.JSONB(astext_type=sa.Text())
MOMENT = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.get_bind().execute(IMMEDIATE)
    op.add_column('user', sa.Column('email', sa.String(length=200), nullable=True), schema='clem')
    op.add_column('user', sa.Column('status', sa.String(length=20), nullable=False, server_default='active'),
                  schema='clem')
    op.add_column('user', sa.Column('session_number', sa.Integer(), nullable=False, server_default='0'), schema='clem')
    op.alter_column('user', 'password_hash', nullable=True, schema='clem')
    op.create_unique_constraint('user_email_key', 'user', ['email'], schema='clem')
    op.create_check_constraint('user_email_small', 'user', 'email = lower(email)', schema='clem')
    op.create_table('user_change',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('old', JSONB, nullable=True),
    sa.Column('new', JSONB, nullable=True),
    sa.Column('reason', sa.Text(), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('proposed_by_id', sa.Integer(), nullable=True),
    sa.Column('proposed_at', MOMENT, nullable=False),
    sa.Column('decided_by_id', sa.Integer(), nullable=True),
    sa.Column('decided_at', MOMENT, nullable=True),
    sa.Column('answer_reason', sa.Text(), nullable=True),
    # One person asks, another one approves, and nobody approves something about themselves.
    sa.CheckConstraint("status <> 'approved' OR (decided_by_id IS NOT NULL AND proposed_by_id IS NOT NULL AND "
                       "decided_by_id <> proposed_by_id AND decided_by_id <> user_id)", name='user_change_two_people'),
    sa.ForeignKeyConstraint(['user_id'], ['clem.user.id'], **LATER),
    sa.ForeignKeyConstraint(['proposed_by_id'], ['clem.user.id'], **LATER),
    sa.ForeignKeyConstraint(['decided_by_id'], ['clem.user.id'], **LATER),
    sa.PrimaryKeyConstraint('id'),
    schema='clem'
    )
    op.create_index('uq_user_change_waiting', 'user_change', ['user_id'], unique=True, schema='clem',
                    postgresql_where=sa.text("status = 'pending'"))
    op.execute('''CREATE TRIGGER user_change_keep BEFORE UPDATE OR DELETE ON clem.user_change
                  FOR EACH ROW EXECUTE FUNCTION clem.keep_answered()''')
    op.create_table('sign_in_link',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('link_fingerprint', sa.String(length=64), nullable=False),
    sa.Column('code_hash', sa.String(length=200), nullable=False),
    sa.Column('valid_until', MOMENT, nullable=False),
    sa.Column('wrong_tries', sa.Integer(), nullable=False, server_default='0'),
    sa.Column('used_at', MOMENT, nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['clem.user.id'], **LATER),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('link_fingerprint'),
    schema='clem'
    )
    op.create_table('sign_in_event',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('at', MOMENT, nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['clem.user.id'], **LATER),
    sa.PrimaryKeyConstraint('id'),
    schema='clem'
    )
    op.create_index('ix_sign_in_event', 'sign_in_event', ['user_id', 'kind', 'at'], schema='clem')
    op.execute('''CREATE TRIGGER sign_in_event_add_only BEFORE UPDATE OR DELETE ON clem.sign_in_event
                  FOR EACH ROW EXECUTE FUNCTION clem.refuse_change()''')
    op.execute('''CREATE TRIGGER user_never_deleted BEFORE DELETE ON clem."user"
                  FOR EACH ROW EXECUTE FUNCTION clem.refuse_change()''')


def downgrade() -> None:
    link = op.get_bind()
    link.execute(IMMEDIATE)
    found = link.scalar(sa.text('SELECT count(*) FROM clem."user" WHERE email IS NOT NULL'))
    if found:
        raise RuntimeError(f"The undo stopped: there are {found} people who are not demo people.")
    op.execute('DROP TRIGGER user_never_deleted ON clem."user"')
    op.drop_table('sign_in_event', schema='clem')
    op.drop_table('sign_in_link', schema='clem')
    op.drop_table('user_change', schema='clem')
    # The demo Admin is not known to older code.
    op.execute("""DELETE FROM clem."user" WHERE role = 'admin'""")
    op.drop_constraint('user_email_small', 'user', schema='clem', type_='check')
    op.drop_constraint('user_email_key', 'user', schema='clem', type_='unique')
    op.alter_column('user', 'password_hash', nullable=False, schema='clem')
    for name in ('session_number', 'status', 'email'):
        op.drop_column('user', name, schema='clem')
