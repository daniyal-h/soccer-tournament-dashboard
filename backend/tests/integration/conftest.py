from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from testcontainers.postgres import PostgresContainer

from alembic import command
from alembic.config import Config
from app.core.database import get_db
from app.main import app

# same major version as Neon (production) and Docker Compose
POSTGRES_IMAGE = "postgres:18"

ALEMBIC_DIR = Path(__file__).resolve().parents[2] / "alembic"


def alembic_config() -> Config:
    # no ini file, so env.py skips fileConfig and leaves the test session's logging alone
    config = Config()
    config.set_main_option("script_location", str(ALEMBIC_DIR))
    return config


@pytest.fixture(scope="session")
def alembic_cfg() -> Config:
    return alembic_config()


@pytest.fixture(scope="session")
def db_container():
    with PostgresContainer(POSTGRES_IMAGE) as pg:
        yield pg


@pytest.fixture(scope="session")
def db_engine(db_container):
    url = db_container.get_connection_url()
    # build the schema from the migrations, as in every deployed environment, so a
    # broken migration fails the suite. env.py reads DATABASE_URL from the environment
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("DATABASE_URL", url)
        command.upgrade(alembic_config(), "head")
    engine = create_engine(url)
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(db_engine):
    connection = db_engine.connect()
    transaction = connection.begin()
    # commit and rollback in the code under test use a savepoint, so a rollback
    # after a failed write keeps the test's seeded data and the outer rollback
    # still discards everything
    session = sessionmaker(bind=connection, join_transaction_mode="create_savepoint")()
    yield session
    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture
def client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def admin_headers():
    return {"Authorization": "Bearer test_token"}
