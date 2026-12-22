import os
from dataclasses import dataclass
from enum import Enum

from dotenv import load_dotenv

load_dotenv()


class SecurityLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    EXTREME = "extreme"


@dataclass(frozen=True)
class SecurityProfile:
    raid_joins: int
    duplicate_messages: int
    mention_limit: int
    links_per_message: int
    link_messages: int
    nuke_actions: int


SECURITY_PROFILES = {
    SecurityLevel.LOW: SecurityProfile(raid_joins=10, duplicate_messages=5, mention_limit=10,
                                       links_per_message=5, link_messages=5, nuke_actions=5),
    SecurityLevel.MEDIUM: SecurityProfile(raid_joins=8, duplicate_messages=4, mention_limit=8,
                                          links_per_message=4, link_messages=4, nuke_actions=4),
    SecurityLevel.HIGH: SecurityProfile(raid_joins=6, duplicate_messages=3, mention_limit=6,
                                        links_per_message=4, link_messages=3, nuke_actions=3),
    SecurityLevel.EXTREME: SecurityProfile(raid_joins=4, duplicate_messages=3, mention_limit=5,
                                           links_per_message=3, link_messages=2, nuke_actions=2),
}


def _read_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    try:
        parsed = int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer.") from exc
    if parsed < 0:
        raise ValueError(f"{name} cannot be negative.")
    return parsed


def _read_id_list(name: str) -> frozenset[int]:
    raw_value = os.getenv(name, "")
    try:
        ids = frozenset(int(value.strip()) for value in raw_value.split(",") if value.strip())
    except ValueError as exc:
        raise ValueError(f"{name} must contain comma-separated Discord IDs.") from exc
    if any(value <= 0 for value in ids):
        raise ValueError(f"{name} must contain positive Discord IDs.")
    return ids


DISCORD_TOKEN = os.getenv("DISCORD_TOKEN", "").strip()
DATABASE_PATH = os.getenv("DATABASE_PATH", "data/orange_guard.sqlite3").strip()
if not DATABASE_PATH:
    DATABASE_PATH = "data/orange_guard.sqlite3"
SYNC_GUILD_ID = _read_int("SYNC_GUILD_ID", 0)
BOT_OWNER_IDS = _read_id_list("BOT_OWNER_IDS")