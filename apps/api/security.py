import hashlib
import hmac
import time
from dataclasses import dataclass
from threading import Lock

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Principal:
    tenant_id: str
    actor_id: str
    role: str


def digest(value: str):
    return hashlib.sha256(value.encode()).hexdigest()


def authenticate_voice(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if not credentials or not credentials.credentials:
        raise HTTPException(401, "Bearer credential required", headers={"WWW-Authenticate": "Bearer"})
    for key, info in request.app.state.settings.api_keys.items():
        if hmac.compare_digest(key.encode(), credentials.credentials.encode()):
            return Principal(**info)
    raise HTTPException(401, "Invalid credential", headers={"WWW-Authenticate": "Bearer"})


def authenticate(principal: Principal = Depends(authenticate_voice)):
    if principal.role == "tts":
        raise HTTPException(403, "This credential is scoped to voice delivery")
    return principal


def require_role(principal, *roles):
    if principal.role not in roles:
        raise HTTPException(403, "Credential does not have the required role")


class RateLimiter:
    def __init__(self, limit, redis_url=None):
        self.limit = limit
        self.buckets = {}
        self.lock = Lock()
        self.redis = None
        if redis_url:
            import redis
            self.redis = redis.Redis.from_url(redis_url, socket_timeout=2)

    def allowed(self, key):
        bucket = int(time.time() // 60)
        if self.redis:
            try:
                counter = f"bharat:rate:{digest(key)}:{bucket}"
                with self.redis.pipeline() as pipe:
                    pipe.incr(counter)
                    pipe.expire(counter, 70)
                    count, _ = pipe.execute()
                return count <= self.limit
            except Exception:
                raise HTTPException(503, "Rate-limit service unavailable") from None
        with self.lock:
            self.buckets = {k: v for k, v in self.buckets.items() if v[0] == bucket}
            _, count = self.buckets.get(key, (bucket, 0))
            self.buckets[key] = (bucket, count + 1)
            return count < self.limit
