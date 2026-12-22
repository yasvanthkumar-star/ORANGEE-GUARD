import asyncio
from pathlib import Path
from typing import Optional

import aiosqlite


class Database:
    def __init__(self, path: str) -> None:
        self.path = path
        self._connection: Optional[aiosqlite.Connection] = None
        self._lock = asyncio.Lock()

    async def initialize(self) -> None:
        if self._connection is not None:
            return
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._connection = await aiosqlite.connect(self.path)
        self._connection.row_factory = aiosqlite.Row
        await self._connection.executescript(
            """
            PRAGMA foreign_keys = ON;
            CREATE TABLE IF NOT EXISTS guild_settings (
                guild_id INTEGER NOT NULL,
                key TEXT NOT NULL,
                value TEXT NOT NULL,
                PRIMARY KEY (guild_id, key)
            );
            CREATE TABLE IF NOT EXISTS warnings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                moderator_id INTEGER NOT NULL,
                reason TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS warnings_by_user
                ON warnings (guild_id, user_id, id DESC);
            CREATE TABLE IF NOT EXISTS security_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER NOT NULL,
                event_type TEXT NOT NULL,
                severity TEXT NOT NULL,
                actor_id INTEGER,
                details TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS security_events_by_guild
                ON security_events (guild_id, id DESC);
            CREATE TABLE IF NOT EXISTS trusted_users (
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                added_by INTEGER NOT NULL,
                PRIMARY KEY (guild_id, user_id)
            );
            CREATE TABLE IF NOT EXISTS whitelist_users (
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                added_by INTEGER NOT NULL,
                PRIMARY KEY (guild_id, user_id)
            );
            CREATE TABLE IF NOT EXISTS guild_lockdowns (
                guild_id INTEGER NOT NULL,
                channel_id INTEGER NOT NULL,
                previous_send_messages INTEGER,
                PRIMARY KEY (guild_id, channel_id)
            );
            """
        )
        await self._connection.commit()

    def _db(self) -> aiosqlite.Connection:
        if self._connection is None:
            raise RuntimeError("Database is not initialized.")
        return self._connection

    async def close(self) -> None:
        if self._connection is not None:
            await self._connection.close()
            self._connection = None

    async def get_setting(self, guild_id: int, key: str) -> Optional[str]:
        async with self._lock:
            cursor = await self._db().execute(
                "SELECT value FROM guild_settings WHERE guild_id = ? AND key = ?",
                (guild_id, key),
            )
            row = await cursor.fetchone()
            await cursor.close()
        return None if row is None else str(row["value"])

    async def set_setting(self, guild_id: int, key: str, value: str) -> None:
        async with self._lock:
            await self._db().execute(
                """INSERT INTO guild_settings (guild_id, key, value) VALUES (?, ?, ?)
                   ON CONFLICT(guild_id, key) DO UPDATE SET value = excluded.value""",
                (guild_id, key, value),
            )
            await self._db().commit()

    async def add_warning(
        self, guild_id: int, user_id: int, moderator_id: int, reason: str, created_at: str
    ) -> int:
        async with self._lock:
            cursor = await self._db().execute(
                """INSERT INTO warnings (guild_id, user_id, moderator_id, reason, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (guild_id, user_id, moderator_id, reason, created_at),
            )
            await self._db().commit()
            warning_id = int(cursor.lastrowid)
            await cursor.close()
        return warning_id

    async def get_warnings(self, guild_id: int, user_id: int, limit: int = 10):
        async with self._lock:
            cursor = await self._db().execute(
                """SELECT id, moderator_id, reason, created_at FROM warnings
                   WHERE guild_id = ? AND user_id = ? ORDER BY id DESC LIMIT ?""",
                (guild_id, user_id, limit),
            )
            rows = await cursor.fetchall()
            await cursor.close()
        return rows

    async def record_security_event(
        self,
        guild_id: int,
        event_type: str,
        severity: str,
        actor_id: Optional[int],
        details: str,
        created_at: str,
    ) -> None:
        async with self._lock:
            await self._db().execute(
                """INSERT INTO security_events
                   (guild_id, event_type, severity, actor_id, details, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (guild_id, event_type, severity, actor_id, details, created_at),
            )
            await self._db().commit()

    async def get_security_events(self, guild_id: int, limit: int = 10):
        async with self._lock:
            cursor = await self._db().execute(
                """SELECT event_type, severity, actor_id, details, created_at
                   FROM security_events WHERE guild_id = ? ORDER BY id DESC LIMIT ?""",
                (guild_id, limit),
            )
            rows = await cursor.fetchall()
            await cursor.close()
        return rows

    async def add_trusted_user(self, guild_id: int, user_id: int, added_by: int) -> None:
        async with self._lock:
            await self._db().execute(
                """INSERT INTO trusted_users (guild_id, user_id, added_by) VALUES (?, ?, ?)
                   ON CONFLICT(guild_id, user_id) DO NOTHING""",
                (guild_id, user_id, added_by),
            )
            await self._db().commit()

    async def remove_trusted_user(self, guild_id: int, user_id: int) -> bool:
        async with self._lock:
            cursor = await self._db().execute(
                "DELETE FROM trusted_users WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            )
            await self._db().commit()
            removed = cursor.rowcount > 0
            await cursor.close()
        return removed

    async def is_trusted(self, guild_id: int, user_id: int) -> bool:
        async with self._lock:
            cursor = await self._db().execute(
                "SELECT 1 FROM trusted_users WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            )
            row = await cursor.fetchone()
            await cursor.close()
        return row is not None

    async def list_trusted_users(self, guild_id: int):
        async with self._lock:
            cursor = await self._db().execute(
                "SELECT user_id FROM trusted_users WHERE guild_id = ? ORDER BY user_id",
                (guild_id,),
            )
            rows = await cursor.fetchall()
            await cursor.close()
        return [int(row["user_id"]) for row in rows]

    async def add_whitelisted_user(self, guild_id: int, user_id: int, added_by: int) -> None:
        async with self._lock:
            await self._db().execute(
                """INSERT INTO whitelist_users (guild_id, user_id, added_by) VALUES (?, ?, ?)
                   ON CONFLICT(guild_id, user_id) DO NOTHING""",
                (guild_id, user_id, added_by),
            )
            await self._db().commit()

    async def remove_whitelisted_user(self, guild_id: int, user_id: int) -> bool:
        async with self._lock:
            cursor = await self._db().execute(
                "DELETE FROM whitelist_users WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            )
            await self._db().commit()
            removed = cursor.rowcount > 0
            await cursor.close()
        return removed

    async def is_whitelisted(self, guild_id: int, user_id: int) -> bool:
        async with self._lock:
            cursor = await self._db().execute(
                "SELECT 1 FROM whitelist_users WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            )
            row = await cursor.fetchone()
            await cursor.close()
        return row is not None

    async def list_whitelisted_users(self, guild_id: int):
        async with self._lock:
            cursor = await self._db().execute(
                "SELECT user_id FROM whitelist_users WHERE guild_id = ? ORDER BY user_id",
                (guild_id,),
            )
            rows = await cursor.fetchall()
            await cursor.close()
        return [int(row["user_id"]) for row in rows]

    async def save_lockdown_state(
        self, guild_id: int, channel_id: int, previous_send_messages: Optional[bool]
    ) -> None:
        encoded = None if previous_send_messages is None else int(previous_send_messages)
        async with self._lock:
            await self._db().execute(
                """INSERT OR IGNORE INTO guild_lockdowns
                   (guild_id, channel_id, previous_send_messages) VALUES (?, ?, ?)""",
                (guild_id, channel_id, encoded),
            )
            await self._db().commit()

    async def get_lockdown_states(self, guild_id: int):
        async with self._lock:
            cursor = await self._db().execute(
                """SELECT channel_id, previous_send_messages FROM guild_lockdowns
                   WHERE guild_id = ?""",
                (guild_id,),
            )
            rows = await cursor.fetchall()
            await cursor.close()
        return rows

    async def delete_lockdown_state(self, guild_id: int, channel_id: int) -> None:
        async with self._lock:
            await self._db().execute(
                "DELETE FROM guild_lockdowns WHERE guild_id = ? AND channel_id = ?",
                (guild_id, channel_id),
            )
            await self._db().commit()

    async def clear_lockdown_states(self, guild_id: int) -> None:
        async with self._lock:
            await self._db().execute(
                "DELETE FROM guild_lockdowns WHERE guild_id = ?", (guild_id,)
            )
            await self._db().commit()