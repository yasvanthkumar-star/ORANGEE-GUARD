from collections.abc import AsyncIterator

import pytest_asyncio

from database.database import Database


@pytest_asyncio.fixture
async def database(tmp_path) -> AsyncIterator[Database]:
    db = Database(str(tmp_path / "orange_guard_test.sqlite3"))
    await db.initialize()
    try:
        yield db
    finally:
        await db.close()
