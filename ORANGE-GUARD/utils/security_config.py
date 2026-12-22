from config import SECURITY_PROFILES, SecurityLevel


async def get_security_level(db, guild_id: int) -> SecurityLevel:
    value = await db.get_setting(guild_id, "security_level")
    if value is None:
        return SecurityLevel.MEDIUM
    try:
        return SecurityLevel(value)
    except ValueError as exc:
        raise RuntimeError(
            f"Invalid saved security level for guild {guild_id}: {value!r}"
        ) from exc


async def get_security_profile(db, guild_id: int):
    return SECURITY_PROFILES[await get_security_level(db, guild_id)]
