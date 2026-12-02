"""Typed, cached access to the runtime settings table.

Handlers read switches on nearly every update, so values are cached in Redis
with a short TTL. Writes invalidate the cache immediately, which makes an admin
toggle feel instant while keeping DB reads off the hot path.

Falls back to reading the database directly if Redis is unavailable — a cache
outage must not take the bot down.
"""

from __future__ import annotations

import json

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.logging import get_logger
from app.db.repo import SettingRepo
from app.db.session import session_scope

log = get_logger(__name__)

CACHE_KEY = "mewvia:settings"
CACHE_TTL = 60

_TRUE = frozenset({"1", "true", "yes", "on"})


class SettingsStore:
    def __init__(self, redis: Redis | None = None) -> None:
        self._redis = redis
        #: Used when the shared DB engine has not been initialised (standalone
        #: build) so admin toggles still behave consistently for the process.
        self._local: dict[str, str] = {}

    async def _load_from_db(self) -> dict[str, str]:
        try:
            async with session_scope() as session:
                return await SettingRepo(session).as_dict()
        except Exception as exc:
            log.warning("settings_db_unavailable", error=str(exc))
            return dict(self._local)

    async def all(self) -> dict[str, str]:
        if self._redis is not None:
            try:
                cached = await self._redis.get(CACHE_KEY)
                if cached:
                    parsed: dict[str, str] = json.loads(cached)
                    self._local.update(parsed)
                    return parsed
            except (RedisError, ValueError) as exc:
                log.warning("settings_cache_read_failed", error=str(exc))

        values = await self._load_from_db()
        self._local.update(values)

        if self._redis is not None:
            try:
                await self._redis.set(CACHE_KEY, json.dumps(values), ex=CACHE_TTL)
            except RedisError as exc:
                log.warning("settings_cache_write_failed", error=str(exc))

        return values

    async def invalidate(self) -> None:
        if self._redis is None:
            return
        try:
            await self._redis.delete(CACHE_KEY)
        except RedisError as exc:
            log.warning("settings_cache_invalidate_failed", error=str(exc))

    # ---- typed getters ----

    async def get(self, key: str, default: str = "") -> str:
        return (await self.all()).get(key, default)

    async def get_bool(self, key: str, default: bool = False) -> bool:
        raw = (await self.all()).get(key)
        if raw is None or raw == "":
            return default
        return raw.strip().lower() in _TRUE

    async def get_int(self, key: str, default: int = 0) -> int:
        raw = (await self.all()).get(key)
        if raw is None or raw == "":
            return default
        try:
            return int(raw)
        except ValueError:
            log.warning("setting_not_an_int", key=key, value=raw)
            return default

    # ---- writes ----

    async def set(self, key: str, value: str, *, updated_by: int | None = None) -> None:
        self._local[key] = value
        try:
            async with session_scope() as session:
                await SettingRepo(session).set(key, value, updated_by=updated_by)
        except Exception as exc:
            log.warning("settings_db_write_failed", key=key, error=str(exc))
        await self.invalidate()

    async def set_bool(self, key: str, value: bool, *, updated_by: int | None = None) -> None:
        await self.set(key, "true" if value else "false", updated_by=updated_by)

    async def toggle(self, key: str, *, updated_by: int | None = None) -> bool:
        """Flip a boolean switch and return the new value."""
        new_value = not await self.get_bool(key)
        await self.set_bool(key, new_value, updated_by=updated_by)
        return new_value


_store: SettingsStore | None = None


def init_settings_store(redis: Redis | None) -> SettingsStore:
    global _store
    _store = SettingsStore(redis)
    return _store


def get_settings_store() -> SettingsStore:
    """Return the process-wide store, creating a degraded one on demand.

    The standalone entrypoint leaves startup wiring to the parent application, so
    a lazy store keeps feature handlers working. Redis is optional; DB failures
    degrade to an in-process value map.
    """
    global _store
    if _store is None:
        redis: Redis | None = None
        try:
            from app.cache.redis import get_redis

            redis = get_redis()
        except Exception:
            pass
        _store = SettingsStore(redis)
    return _store
