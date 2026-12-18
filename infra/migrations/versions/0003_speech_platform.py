import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("speech_platform_records",
                    sa.Column("tenant_id", sa.String(100), primary_key=True),
                    sa.Column("id", sa.String(160), primary_key=True),
                    sa.Column("kind", sa.String(30), nullable=False),
                    sa.Column("data", sa.JSON(), nullable=False),
                    sa.Column("version", sa.Integer(), nullable=False),
                    sa.Column("state", sa.String(30), nullable=False),
                    sa.Column("available_at", sa.Float(), nullable=False),
                    sa.Column("lease_until", sa.Float(), nullable=False),
                    sa.Column("attempts", sa.Integer(), nullable=False),
                    sa.Column("created_at", sa.Float(), nullable=False))
    for field in ("kind", "state", "available_at"):
        op.create_index(f"ix_speech_platform_records_{field}", "speech_platform_records", [field])


def downgrade():
    op.drop_table("speech_platform_records")
