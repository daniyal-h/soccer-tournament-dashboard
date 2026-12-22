from sqlalchemy.orm import Session

from app.api.v1.clients.football_api import football_get
from app.api.v1.services import refresh_runner
from app.api.v1.services import standings as standings_service
from app.constants.external_apis import API_FOOTBALL_STANDINGS_ENDPOINT
from app.models.enums import JobName
from app.models.tournament import Tournament
from app.schemas.standings import StandingRefreshRow


def transform_standings_response(response: dict) -> list[StandingRefreshRow]:
    standings_data = []
    standings_groups = response["league"].get("standings", [])

    for group_rows in standings_groups:
        for row in group_rows:
            raw_group = row.get("group") or ""
            group = raw_group.split()[-1] if raw_group else ""

            if len(group) != 1 or not group.isalpha():
                continue

            all_stats = row.get("all") or {}
            goals = all_stats.get("goals") or {}

            standings_data.append(
                StandingRefreshRow(
                    external_team_id=row["team"]["id"],
                    group=group.upper(),
                    position=row.get("rank") or 0,
                    points=row.get("points") or 0,
                    wins=all_stats.get("win") or 0,
                    draws=all_stats.get("draw") or 0,
                    losses=all_stats.get("lose") or 0,
                    goals_for=goals.get("for") or 0,
                    goals_against=goals.get("against") or 0,
                )
            )

    return standings_data


def get_standings_for_tournament(tournament: Tournament) -> list[StandingRefreshRow]:
    """
    Retrieve standings through an API call for the given tournament.
    Return transformed data to be upserted.
    """
    data = football_get(
        API_FOOTBALL_STANDINGS_ENDPOINT,
        {
            "league": tournament.external_api_id,
            "season": tournament.season,
        },
    )

    responses = data.get("response", [])

    if not responses:
        return []

    return transform_standings_response(responses[0])


def refresh_standings(db: Session, margin_days: int) -> dict:
    """
    Get all refreshable tournaments with the given margin.
    Loop through each tournament and retrieve updated standings from Football-API.
    Upsert into Standings for each tournament.
    Handle single failures to augment summary, return 200 except for major error.
    Return the summary.
    Track job in refresh jobs table.
    """

    def refresh_tournament(tournament: Tournament) -> int | None:
        rows = get_standings_for_tournament(tournament)

        if not rows:
            return None

        standings_service.update_standings(db, tournament.id, rows)
        return len(rows)

    return refresh_runner.run_tournament_refresh(
        db, JobName.STANDINGS_REFRESH, "Standings", margin_days, refresh_tournament
    )
