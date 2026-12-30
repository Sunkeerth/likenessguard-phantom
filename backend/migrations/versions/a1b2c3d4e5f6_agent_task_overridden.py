"""agent_task_overridden

Revision ID: a1b2c3d4e5f6
Revises: 7c116302d7fc
Create Date: 2026-12-12 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, Sequence[str], None] = '7c116302d7fc'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('agent_tasks', sa.Column('overridden', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column('agent_tasks', sa.Column('overridden_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('agent_tasks', 'overridden_at')
    op.drop_column('agent_tasks', 'overridden')
