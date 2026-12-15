"""Initial additive Vote schema; no previous release or data to transform."""
from alembic import op
import sqlalchemy as sa
revision='0001_vote'
down_revision=None
branch_labels=None
depends_on=None
def upgrade():
    op.create_table('polls',sa.Column('id',sa.String(10),primary_key=True),sa.Column('question',sa.String(180),nullable=False),sa.Column('created_at',sa.BigInteger,nullable=False))
    op.create_table('poll_options',sa.Column('poll_id',sa.String(10),sa.ForeignKey('polls.id'),primary_key=True),sa.Column('id',sa.Integer,primary_key=True),sa.Column('text',sa.String(100),nullable=False))
    op.create_table('votes',sa.Column('poll_id',sa.String(10),primary_key=True),sa.Column('voter_id',sa.String(64),primary_key=True),sa.Column('option_id',sa.Integer,nullable=False),sa.ForeignKeyConstraint(['poll_id','option_id'],['poll_options.poll_id','poll_options.id']))
    op.create_table('create_limits',sa.Column('key',sa.String(64),primary_key=True),sa.Column('window',sa.BigInteger,nullable=False),sa.Column('count',sa.Integer,nullable=False))
    op.create_index('ix_create_limits_window','create_limits',['window'])
    op.create_index('ix_votes_option','votes',['poll_id','option_id'])
def downgrade():
    op.drop_table('create_limits');op.drop_table('votes');op.drop_table('poll_options');op.drop_table('polls')
