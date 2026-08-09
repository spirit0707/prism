import redis

from app.config import settings

PAUSE_KEY = "prism:labeling:paused"

_client: redis.Redis | None = None


def _redis() -> redis.Redis:
    global _client
    if _client is None:
        _client = redis.Redis.from_url(settings.redis_url, decode_responses=True)
    return _client


def is_paused() -> bool:
    try:
        return _redis().get(PAUSE_KEY) == "1"
    except redis.RedisError:
        return False


def set_paused(paused: bool) -> None:
    r = _redis()
    if paused:
        r.set(PAUSE_KEY, "1")
    else:
        r.delete(PAUSE_KEY)
