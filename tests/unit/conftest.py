"""Local conftest for pure unit tests that don't touch the database.

Overrides the parent conftest's `migrate_db` and `clean_db` autouse fixtures
with no-ops so these tests can run without Postgres.
"""
import pytest
import pytest_asyncio


@pytest.fixture(scope="session")
def migrate_db():
    yield  # no migrations needed for pure unit tests


@pytest_asyncio.fixture(autouse=True)
async def clean_db(migrate_db):
    yield  # no truncation needed; nothing was written
