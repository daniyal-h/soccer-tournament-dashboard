"""
Every refresh service rolls back the session after a failure, so the next item and
the job record can still be written (D-5 in the remediation backlog).
"""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.api.v1.repositories import refresh_jobs as refresh_jobs_repo
from app.api.v1.services import matches as matches_service
from app.api.v1.services import (
    refresh_match_events,
    refresh_matches,
    refresh_player_leaderboards,
    refresh_standings,
    refresh_team_rankings,
    refresh_team_squads,
)
from app.api.v1.services import tournaments as tournaments_service

ITEM = SimpleNamespace(id=1, tournament_id=1, external_api_id=10, season="2026")

# (service module, refresh call, loader of items to refresh, per-item step that can fail)
SERVICES = [
    (
        refresh_standings,
        lambda db: refresh_standings.refresh_standings(db, margin_days=1),
        (tournaments_service, "get_refreshable_tournaments"),
        "get_standings_for_tournament",
    ),
    (
        refresh_matches,
        lambda db: refresh_matches.refresh_matches(db, margin_days=1),
        (tournaments_service, "get_refreshable_tournaments"),
        "fetch_matches_for_tournament",
    ),
    (
        refresh_match_events,
        refresh_match_events.refresh_match_events,
        (matches_service, "get_live_matches"),
        "fetch_match_events_for_match",
    ),
    (
        refresh_team_rankings,
        refresh_team_rankings.refresh_team_rankings,
        (tournaments_service, "get_refreshable_tournaments"),
        "derive_team_rankings",
    ),
    (
        refresh_team_squads,
        refresh_team_squads.refresh_team_squads,
        (tournaments_service, "get_refreshable_tournaments"),
        "fetch_team_squads_data_for_tournament",
    ),
    (
        refresh_player_leaderboards,
        refresh_player_leaderboards.refresh_player_leaderboards,
        (tournaments_service, "get_refreshable_tournaments"),
        "fetch_player_leaderboards_for_tournament",
    ),
]

IDS = [module.__name__.rsplit(".", 1)[-1] for module, *_ in SERVICES]


def setup_service(mocker, module, loader, **loader_kwargs):
    """Return a database mock and a parent mock that records the call order."""
    calls = Mock()
    db = calls.db

    # patch the shared modules, so it works whether the service runs its own loop
    # (match events) or uses refresh_runner (the tournament refreshes)
    mocker.patch.object(refresh_jobs_repo, "create_job", return_value=5)
    mocker.patch.object(refresh_jobs_repo, "complete_job", calls.complete_job)

    loader_module, loader_name = loader
    mocker.patch.object(loader_module, loader_name, **loader_kwargs)

    return db, calls


@pytest.mark.parametrize(("module", "refresh", "loader", "step"), SERVICES, ids=IDS)
def test_item_failure_rolls_back_before_job_is_completed(mocker, module, refresh, loader, step):
    db, calls = setup_service(mocker, module, loader, return_value=[ITEM])
    mocker.patch.object(module, step, side_effect=RuntimeError("write failed"))

    result = refresh(db)

    assert result["failures"][0]["reason"] == "write failed"
    db.rollback.assert_called_once_with()

    call_names = [name for name, *_ in calls.mock_calls]
    assert call_names.index("db.rollback") < call_names.index("complete_job")
    calls.complete_job.assert_called_once_with(db, 5, success=False)


@pytest.mark.parametrize(("module", "refresh", "loader", "step"), SERVICES, ids=IDS)
def test_outer_failure_rolls_back_before_job_is_completed(mocker, module, refresh, loader, step):
    db, calls = setup_service(mocker, module, loader, side_effect=RuntimeError("db unavailable"))

    with pytest.raises(RuntimeError, match="db unavailable"):
        refresh(db)

    call_names = [name for name, *_ in calls.mock_calls]
    assert call_names == ["db.rollback", "complete_job"]
    calls.complete_job.assert_called_once_with(db, 5, success=False)
