"""
A database error while refreshing one tournament must not affect the others,
and the refresh job must still be finalized (D-5 in the remediation backlog).
"""

from datetime import UTC, date, datetime, timedelta

import pytest

from app.api.v1.services import refresh_runner
from app.api.v1.services import refresh_standings as refresh_standings_service
from app.models.enums import JobName, JobStatus
from app.models.refresh_job import RefreshJob
from app.models.standing import Standing
from app.models.team import Team, TeamType
from app.models.tournament import Tournament


def standings_row(external_team_id: int, rank: int) -> dict:
    return {
        "rank": rank,
        "team": {"id": external_team_id},
        "points": 3,
        "group": "Group A",
        "all": {"win": 1, "draw": 0, "lose": 0, "goals": {"for": 1, "against": 0}},
    }


def standings_response(rows: list[dict]) -> dict:
    return {"response": [{"league": {"standings": [rows]}}]}


@pytest.fixture
def two_tournaments(db_session):
    today = date.today()

    tournaments = [
        Tournament(
            external_api_id=external_api_id,
            name=f"Cup {external_api_id}",
            season=str(today.year),
            start_date=today - timedelta(days=5),
            end_date=today + timedelta(days=5),
        )
        for external_api_id in (11, 12)
    ]
    teams = [
        Team(
            external_api_id=external_api_id,
            name=f"Team {external_api_id}",
            short_name=f"T{external_api_id}",
            type=TeamType.NATIONAL,
            country="Country",
        )
        for external_api_id in (201, 202)
    ]
    db_session.add_all(tournaments + teams)
    db_session.commit()

    return tournaments


def test_database_error_in_one_tournament_leaves_later_tournaments_refreshed(
    db_session, two_tournaments, mocker
):
    failing, healthy = two_tournaments

    mocker.patch.object(
        refresh_runner.tournaments_service,
        "get_refreshable_tournaments",
        return_value=[failing, healthy],
    )

    def fake_football_get(endpoint, params):
        if params["league"] == failing.external_api_id:
            # the same team twice breaks the (tournament_id, team_id) unique index
            return standings_response([standings_row(201, 1), standings_row(201, 2)])

        return standings_response([standings_row(201, 1), standings_row(202, 2)])

    mocker.patch.object(refresh_standings_service, "football_get", side_effect=fake_football_get)

    result = refresh_standings_service.refresh_standings(db_session, margin_days=1)

    assert result["tournaments_refreshed"] == 1
    assert [failure["tournament_id"] for failure in result["failures"]] == [failing.id]

    assert db_session.query(Standing).filter_by(tournament_id=failing.id).count() == 0
    assert db_session.query(Standing).filter_by(tournament_id=healthy.id).count() == 2

    job = db_session.query(RefreshJob).filter_by(job_name=JobName.STANDINGS_REFRESH).one()
    assert job.status == JobStatus.FAILED
    assert job.finished_at is not None
    assert job.finished_at <= datetime.now(UTC)
