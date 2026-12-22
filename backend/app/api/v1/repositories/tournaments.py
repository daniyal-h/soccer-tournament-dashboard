from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.constants.external_apis import REFRESH_POST_END_GRACE_DAYS
from app.models.tournament import Tournament


def get_all_tournaments(db: Session) -> list[Tournament]:
    return db.query(Tournament).order_by(Tournament.start_date.desc()).all()


def get_tournament_by_id(db: Session, tournament_id: int) -> Tournament | None:
    return db.query(Tournament).where(Tournament.id == tournament_id).first()


def get_refreshable_tournaments(
    db: Session,
    today: date,
    margin_days: int,
) -> list[Tournament]:
    return (
        db.query(Tournament)
        .where(Tournament.start_date <= today + timedelta(days=margin_days))  # today within margin
        # still running, or ended within the post-end grace period
        .where(Tournament.end_date >= today - timedelta(days=REFRESH_POST_END_GRACE_DAYS))
        .all()
    )
