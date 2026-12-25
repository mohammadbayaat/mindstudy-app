import time
from collections import defaultdict
from threading import Lock

WINDOW_SECONDS = 300

class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, list[float]] = defaultdict(list)
        self._lock = Lock()

    def _prune(self, key: str, now: float) -> None:
        self._hits[key] = [t for t in self._hits[key] if now - t < WINDOW_SECONDS]

    def check(self, key: str, limit: int) -> tuple[bool, int]:
        now = time.time()
        with self._lock:
            self._prune(key, now)
            entries = self._hits[key]
            if len(entries) >= limit:
                oldest = entries[0]
                retry_after = max(1, int(WINDOW_SECONDS - (now - oldest)))
                return False, retry_after
            return True, 0

    def hit(self, key: str, limit: int) -> tuple[bool, int]:
        allowed, retry_after = self.check(key, limit)
        if allowed:
            with self._lock:
                self._hits[key].append(time.time())
        return allowed, retry_after

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._hits.clear()
            else:
                self._hits.pop(key, None)

limiter = RateLimiter()

LOGIN_PER_IDENTIFIER = 5
RESET_PER_EMAIL = 3
RESET_PER_IP = 6
LOGIN_PER_IP = 12
REGISTER_PER_IP = 6

def client_ip(request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"

def guard_login(request, identifier: str) -> tuple[bool, int]:
    ip = client_ip(request)
    ok_ip, retry_ip = limiter.hit(f"login-ip:{ip}", LOGIN_PER_IP)
    if not ok_ip:
        return False, retry_ip
    ok_user, retry_user = limiter.hit(f"login-user:{identifier.strip().lower()}", LOGIN_PER_IDENTIFIER)
    if not ok_user:
        return False, retry_user
    return True, 0

def guard_register(request) -> tuple[bool, int]:
    return limiter.hit(f"register-ip:{client_ip(request)}", REGISTER_PER_IP)

def guard_password_reset(request, email: str) -> tuple[bool, int]:
    ip = client_ip(request)
    ok_ip, retry_ip = limiter.hit(f"reset-ip:{ip}", RESET_PER_IP)
    if not ok_ip:
        return False, retry_ip
    ok_mail, retry_mail = limiter.hit(f"reset-mail:{email.strip().lower()}", RESET_PER_EMAIL)
    if not ok_mail:
        return False, retry_mail
    return True, 0

def clear_login_attempts(identifier: str) -> None:
    limiter.reset(f"login-user:{identifier.strip().lower()}")
