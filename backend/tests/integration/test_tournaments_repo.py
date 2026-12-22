from datetime import date

import pytest

from app.api.v1.repositories import tournaments as tournaments_repo
from app.models.tournament import Tournament

START = date(2026, 6, 11)
END = date(2026, 7, 19)


@pytest.fixture
def tournament(db_session):
    tournament = Tournament(
        id=1,
        external_api_id=1,
        name="Test Cup",
        season="2026",
        start_date=START,
        end_date=END,
    )
    db_session.add(tournament)
    db_session.flush()
    return tournament


def refreshable_ids(db_session, today: date, margin_days: int = 0) -> set[int]:
    rows = tournaments_repo.get_refreshable_tournaments(
        db_session, today=today, margin_days=margin_days
    )
    return {row.id for row in rows}


def test_tournament_on_end_date_is_refreshable(db_session, tournament):
    assert refreshable_ids(db_session, END) == {1}


def test_tournament_one_day_after_end_date_is_refreshable(db_session, tournament):
    # a final played on end_date is picked up by the next daily run
    assert refreshable_ids(db_session, date(2026, 7, 20)) == {1}


def test_tournament_two_days_after_end_date_is_not_refreshable(db_session, tournament):
    assert refreshable_ids(db_session, date(2026, 7, 21)) == set()


def test_margin_days_does_not_extend_window_after_end_date(db_session, tournament):
    assert refreshable_ids(db_session, date(2026, 7, 21), margin_days=30) == set()


def test_margin_days_includes_tournament_before_start(db_session, tournament):
    assert refreshable_ids(db_session, date(2026, 6, 10), margin_days=1) == {1}
    assert refreshable_ids(db_session, date(2026, 6, 9), margin_days=1) == set()
