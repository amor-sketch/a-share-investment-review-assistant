import hashlib
from functools import lru_cache
from typing import cast

from redis import Redis
from redis.exceptions import RedisError

from app.core.config import Settings, get_settings


class LoginRateLimiter:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client: Redis = Redis.from_url(settings.redis_url, decode_responses=True)

    @staticmethod
    def _key(email: str, ip_address: str) -> str:
        identity = hashlib.sha256(f"{email.lower()}|{ip_address}".encode()).hexdigest()
        return f"auth:login-failures:{identity}"

    def is_blocked(self, email: str, ip_address: str) -> bool:
        try:
            count = cast(
                str | bytes | int | None,
                self.client.get(self._key(email, ip_address)),
            )
            return int(count or 0) >= self.settings.login_attempt_limit
        except RedisError:
            return self.settings.is_production

    def record_failure(self, email: str, ip_address: str) -> None:
        key = self._key(email, ip_address)
        try:
            with self.client.pipeline() as pipe:
                pipe.incr(key)
                pipe.expire(key, self.settings.login_attempt_window_seconds)
                pipe.execute()
        except RedisError:
            if self.settings.is_production:
                raise

    def reset(self, email: str, ip_address: str) -> None:
        try:
            self.client.delete(self._key(email, ip_address))
        except RedisError:
            if self.settings.is_production:
                raise


@lru_cache
def get_login_rate_limiter() -> LoginRateLimiter:
    return LoginRateLimiter(get_settings())
