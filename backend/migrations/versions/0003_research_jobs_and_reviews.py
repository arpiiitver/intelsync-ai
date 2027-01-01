"""research jobs and reviews"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('jobs', sa.Column('log', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False))
    op.add_column('jobs', sa.Column('attempts', sa.Integer(), server_default=sa.text('0'), nullable=False))
    op.add_column('jobs', sa.Column('heartbeat_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('reviews', sa.Column('kind', sa.Enum('sector', 'value', 'person', 'departure', name='reviewkind', native_enum=False, create_constraint=True, length=32), nullable=False))
    op.create_index(op.f('ix_reviews_evidence_id'), 'reviews', ['evidence_id'], unique=False)
    _set_suppression_kinds("'email', 'phone', 'linkedin', 'domain', 'person'")


def _set_suppression_kinds(kinds):
    op.drop_constraint(op.f('ck_suppression_list_suppressionkind'), 'suppression_list', type_='check')
    op.create_check_constraint(op.f('ck_suppression_list_suppressionkind'), 'suppression_list', f"kind IN ({kinds})")


def downgrade() -> None:
    op.execute("DELETE FROM suppression_list WHERE kind = 'person'")
    _set_suppression_kinds("'email', 'phone', 'linkedin', 'domain'")
    op.drop_index(op.f('ix_reviews_evidence_id'), table_name='reviews')
    op.drop_column('reviews', 'kind')
    op.drop_column('jobs', 'heartbeat_at')
    op.drop_column('jobs', 'attempts')
    op.drop_column('jobs', 'log')
