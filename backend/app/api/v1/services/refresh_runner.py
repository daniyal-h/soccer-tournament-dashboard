from collections.abc import Callable

from sqlalchemy.orm import Session

from app.api.v1.repositories import refresh_jobs as refresh_jobs_repo
from app.api.v1.services import tournaments as tournaments_service
from app.models.enums import JobName
from app.models.tournament import Tournament
from app.utils.refresh_summary import RefreshSummary

# refreshes one tournament and returns the number of rows written,
# or None when there was nothing to write (the tournament is skipped)
RefreshTournament = Callable[[Tournament], int | None]


def run_tournament_refresh(
    db: Session,
    job_name: JobName,
    resource_name: str,
    margin_days: int,
    refresh_tournament: RefreshTournament,
) -> dict:
    """
    Run a refresh over every refreshable tournament and return its summary.

    The run is tracked in the refresh jobs table. One tournament failing is
    recorded in the summary and the others still run. A failure outside the
    loop marks the job failed and is re-raised. After any failure the session
    is rolled back, so partial work is discarded and the session stays usable.
    """
    job_id = refresh_jobs_repo.create_job(db, job_name)
    summary = RefreshSummary(resource_name=resource_name)

    try:
        # entire command fails, mark job failed and crash
        tournaments = tournaments_service.get_refreshable_tournaments(db, margin_days)
        summary.tournaments_checked = len(tournaments)

        for tournament in tournaments:
            try:
                rows_count = refresh_tournament(tournament)

                if rows_count is None:
                    summary.mark_skipped()
                    continue

                summary.mark_refreshed(rows_count=rows_count)

            except Exception as exc:
                # discard this tournament's partial work so the session stays usable
                db.rollback()
                summary.add_failure(
                    tournament_id=tournament.id,
                    external_api_id=tournament.external_api_id,
                    season=tournament.season,
                    reason=str(exc),
                )

        success = not summary.has_failures()
        result = summary.to_dict()

    except Exception:
        db.rollback()
        refresh_jobs_repo.complete_job(db, job_id, success=False)
        raise

    refresh_jobs_repo.complete_job(db, job_id, success=success)
    return result
