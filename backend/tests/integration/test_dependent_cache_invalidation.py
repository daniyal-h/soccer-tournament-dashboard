"""
A refresh write must clear the caches of every resource built from the written rows
(D-4 and FR-2 in the remediation backlog).
"""

import json
from datetime import UTC, date, datetime, timedelta

import pytest

from app.api.v1.repositories import cache as cache_repo
from app.api.v1.services import matches as matches_service
from app.api.v1.services import standings as standings_service
from app.api.v1.services import team_players as team_players_service
from app.api.v1.services import teams as teams_service
from app.models.cache_entry import CacheEntry
from app.models.enums import StageType, StatusType
from app.models.match import Match
from app.models.standing import Standing
from app.models.team import Team, TeamType
from app.models.tournament import Tournament
from app.models.tournament_team import TournamentTeam
from app.schemas.errors import NotFoundError
from app.schemas.matches import MatchRefreshRow
from app.schemas.standings import StandingRefreshRow
from app.schemas.teams import TeamPlayerRefreshRow

KICKOFF = datetime(2026, 6, 20, 18, 0, tzinfo=UTC)


@pytest.fixture
def seeded(db_session):
    today = date.today()

    # two active tournaments, so the tests can check the other one is untouched
    tournaments = [
        Tournament(
            id=tournament_id,
            external_api_id=tournament_id,
            name=f"Cup {tournament_id}",
            season=str(today.year),
            start_date=today - timedelta(days=10),
            end_date=today + timedelta(days=10),
        )
        for tournament_id in (1, 2)
    ]
    teams = [
        Team(
            id=team_id,
            external_api_id=100 + team_id,
            name=name,
            short_name=name[:3].upper(),
            type=TeamType.NATIONAL,
            country=name,
        )
        for team_id, name in ((1, "Argentina"), (2, "Brazil"))
    ]
    db_session.add_all(tournaments + teams)
    db_session.flush()

    db_session.add_all(
        [
            TournamentTeam(tournament_id=tournament_id, team_id=team_id, group="A")
            for tournament_id in (1, 2)
            for team_id in (1, 2)
        ]
    )
    db_session.add_all(
        [
            Standing(
                tournament_id=1,
                team_id=team_id,
                group="A",
                position=team_id,
                points=0,
                wins=0,
                draws=0,
                losses=0,
                goals_for=0,
                goals_against=0,
            )
            for team_id in (1, 2)
        ]
    )
    db_session.add(
        Match(
            id=1,
            external_api_id=5001,
            tournament_id=1,
            team_a_id=1,
            team_b_id=2,
            kickoff_time=KICKOFF,
            stage=StageType.GROUP,
            group="A",
            status=StatusType.SCHEDULED,
        )
    )
    db_session.commit()


def add_cache_entries(db_session, keys: list[str]) -> None:
    expires_at = datetime.now(UTC) + timedelta(hours=1)

    for key in keys:
        cache_repo.set_cache_entry(db_session, key, json.dumps({}), expires_at)


def cache_keys(db_session) -> set[str]:
    return {row.cache_key for row in db_session.query(CacheEntry).all()}


def standing_row(points: int) -> list[StandingRefreshRow]:
    return [
        StandingRefreshRow(
            external_team_id=101,
            group="A",
            position=1,
            points=points,
            wins=points // 3,
            draws=0,
            losses=0,
            goals_for=points // 3,
            goals_against=0,
        ),
        StandingRefreshRow(
            external_team_id=102,
            group="A",
            position=2,
            points=0,
            wins=0,
            draws=0,
            losses=points // 3,
            goals_for=0,
            goals_against=points // 3,
        ),
    ]


def finished_match_row() -> list[MatchRefreshRow]:
    return [
        MatchRefreshRow(
            external_api_id=5001,
            external_team_a_id=101,
            external_team_b_id=102,
            kickoff_time=KICKOFF,
            stage=StageType.GROUP,
            status=StatusType.FINISHED,
            team_a_score=2,
            team_b_score=1,
        )
    ]


def test_team_profile_returns_new_standing_after_standings_refresh(db_session, seeded):
    # cache the profile with the old standing
    before = teams_service.get_team_profile(db_session, 1, 1)
    assert before.standing.points == 0

    standings_service.update_standings(db_session, 1, standing_row(points=3))

    after = teams_service.get_team_profile(db_session, 1, 1)
    assert after.standing.points == 3


def test_team_matches_return_new_result_after_matches_refresh(db_session, seeded):
    before = teams_service.get_team_matches(db_session, 1, 1)
    assert before.data[0].status == StatusType.SCHEDULED

    matches_service.update_matches(db_session, 1, finished_match_row())

    after = teams_service.get_team_matches(db_session, 1, 1)
    assert after.data[0].status == StatusType.FINISHED
    assert after.data[0].team_a_score == 2


def test_standings_refresh_keeps_other_tournaments_team_profiles(db_session, seeded):
    add_cache_entries(db_session, ["team_profile:1:1", "team_profile:2:1"])

    standings_service.update_standings(db_session, 1, standing_row(points=3))

    keys = cache_keys(db_session)
    assert "team_profile:1:1" not in keys
    assert "team_profile:2:1" in keys


def test_matches_refresh_keeps_other_tournaments_team_matches(db_session, seeded):
    add_cache_entries(db_session, ["team_matches:1:1", "team_matches:2:1"])

    matches_service.update_matches(db_session, 1, finished_match_row())

    keys = cache_keys(db_session)
    assert "team_matches:1:1" not in keys
    assert "team_matches:2:1" in keys


def test_squad_refresh_clears_player_dependent_caches_for_its_tournament(db_session, seeded):
    add_cache_entries(
        db_session,
        [
            "team_squad:1:1",
            "player_leaderboard:1:goals",
            "player_leaderboard:2:goals",
            "match_events:1",
            "match_events:999",
        ],
    )

    team_players_service.update_team_players(
        db_session,
        1,
        [
            TeamPlayerRefreshRow(
                external_player_id=9001,
                external_team_id=101,
                display_name="L. Messi",
            )
        ],
    )

    keys = cache_keys(db_session)
    assert "team_squad:1:1" not in keys
    assert "player_leaderboard:1:goals" not in keys
    assert "match_events:1" not in keys
    # another tournament's leaderboard and a match outside the tournament are kept
    assert "player_leaderboard:2:goals" in keys
    assert "match_events:999" in keys


def test_failed_writes_clear_no_caches(db_session, seeded):
    keys_before = [
        "team_profile:1:1",
        "team_matches:1:1",
        "player_leaderboard:1:goals",
        "match_events:1",
    ]
    add_cache_entries(db_session, keys_before)

    unknown_team_standing = [standing_row(points=3)[0].model_copy(update={"external_team_id": 1})]
    unknown_team_match = [finished_match_row()[0].model_copy(update={"external_team_a_id": 1})]
    unknown_team_player = [
        TeamPlayerRefreshRow(external_player_id=9001, external_team_id=1, display_name="X")
    ]

    with pytest.raises(NotFoundError):
        standings_service.update_standings(db_session, 1, unknown_team_standing)

    with pytest.raises(NotFoundError):
        matches_service.update_matches(db_session, 1, unknown_team_match)

    with pytest.raises(NotFoundError):
        team_players_service.update_team_players(db_session, 1, unknown_team_player)

    assert set(keys_before) <= cache_keys(db_session)
