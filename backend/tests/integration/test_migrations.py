"""Checks on the schema built by the Alembic migrations (see conftest.db_engine)."""

from datetime import UTC, date, datetime

from sqlalchemy import text

from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from app.models import Base
from app.models.enums import LeaderboardType
from app.models.player_leaderboards import PlayerLeaderboard
from app.models.players import Player
from app.models.team import Team, TeamType
from app.models.tournament import Tournament


def test_migration_history_has_a_single_head(alembic_cfg):
    heads = ScriptDirectory.from_config(alembic_cfg).get_heads()

    assert len(heads) == 1, f"expected one Alembic head, found {heads}"


def test_database_is_at_the_migration_head(db_engine, alembic_cfg):
    head = ScriptDirectory.from_config(alembic_cfg).get_current_head()

    with db_engine.connect() as connection:
        current = MigrationContext.configure(connection).get_current_revision()

    assert current == head


def test_migrated_schema_matches_the_models(db_engine):
    with db_engine.connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)

    assert diff == [], f"models and migrations differ: {diff}"


def test_every_updated_at_column_has_the_updated_at_trigger(db_engine):
    with db_engine.connect() as connection:
        tables = set(
            connection.scalars(
                text(
                    "SELECT table_name FROM information_schema.columns "
                    "WHERE table_schema = 'public' AND column_name = 'updated_at'"
                )
            )
        )
        triggers = set(
            connection.execute(
                text(
                    "SELECT c.relname, t.tgname FROM pg_trigger t "
                    "JOIN pg_class c ON c.oid = t.tgrelid "
                    "JOIN pg_proc p ON p.oid = t.tgfoid "
                    "WHERE NOT t.tgisinternal AND p.proname = 'set_updated_at'"
                )
            ).tuples()
        )

    assert tables, "no table has an updated_at column"
    missing = {table for table in tables if (table, f"trg_{table}_updated_at") not in triggers}
    assert missing == set()


def test_player_leaderboards_update_sets_updated_at(db_session):
    tournament = Tournament(
        external_api_id=1,
        name="World Cup",
        season="2022",
        logo_url=None,
        start_date=date(2022, 11, 20),
        end_date=date(2022, 12, 18),
    )
    team = Team(
        external_api_id=10,
        name="Argentina",
        short_name="ARG",
        type=TeamType.NATIONAL,
        logo_url=None,
        country="Argentina",
    )
    player = Player(external_api_id=100, display_name="L. Messi", photo_url=None)
    db_session.add_all([tournament, team, player])
    db_session.flush()

    # NOW() is fixed for the whole test transaction, so start from an older timestamp
    stale = datetime(2020, 1, 1, tzinfo=UTC)
    row = PlayerLeaderboard(
        tournament_id=tournament.id,
        team_id=team.id,
        player_id=player.id,
        category=LeaderboardType.GOALS,
        rank=1,
        value=7,
        updated_at=stale,
    )
    db_session.add(row)
    db_session.flush()

    db_session.execute(
        text("UPDATE player_leaderboards SET value = 8 WHERE id = :id"), {"id": row.id}
    )
    updated_at = db_session.scalar(
        text("SELECT updated_at FROM player_leaderboards WHERE id = :id"), {"id": row.id}
    )

    assert updated_at > stale
