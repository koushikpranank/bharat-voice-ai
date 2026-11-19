"""Keep trial text encrypted so reviewers can check pronunciation against actual words."""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("voice_trials", sa.Column("text_encrypted", sa.Text(), nullable=True))


def downgrade():
    op.drop_column("voice_trials", "text_encrypted")
