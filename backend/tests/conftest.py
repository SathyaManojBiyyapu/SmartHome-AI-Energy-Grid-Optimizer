"""Pytest fixtures: isolated temp database for every test session."""

import os
import sys

import pytest

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND not in sys.path:
    sys.path.insert(0, BACKEND)

import database  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def temp_db(tmp_path_factory):
    """Point the app at a throwaway SQLite file for the whole test run."""
    db_path = tmp_path_factory.mktemp("db") / "test_energy.db"
    database.DB_PATH = str(db_path)
    database.init_db()
    yield str(db_path)


@pytest.fixture(scope="session")
def seeded_home():
    """A fully seeded demo home (30 days of realistic data)."""
    import demo
    return demo.seed_demo(days=30)
