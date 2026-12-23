"""add_player_leaderboards_updated_at_trigger

Revision ID: b2c4e6f8a1d3
Revises: 960fc64c848a
Create Date: 2026-12-22 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b2c4e6f8a1d3"
down_revision: Union[str, Sequence[str], None] = "960fc64c848a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# set_updated_at() is created in 9041d854c954 and shared by every table with updated_at
def upgrade() -> None:
    """Upgrade schema."""
    op.execute(
        """
        CREATE TRIGGER trg_player_leaderboards_updated_at
        BEFORE UPDATE ON player_leaderboards
        FOR EACH ROW EXECUTE FUNCTION set_updated_at();
        """
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("DROP TRIGGER IF EXISTS trg_player_leaderboards_updated_at ON player_leaderboards;")
