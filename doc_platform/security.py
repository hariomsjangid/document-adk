from dataclasses import dataclass
from functools import lru_cache
import jwt
from fastapi import HTTPException
from .config import settings

@dataclass(frozen=True)
class Principal:
    tenant: str
    subject: str
    roles: frozenset[str]
    groups: frozenset[str] = frozenset()

def deny():
    raise HTTPException(404, "Resource unavailable")

def require(p: Principal, role: str):
    if role not in p.roles:
        raise HTTPException(403, "Insufficient role")

def can_read(p: Principal, d) -> bool:
    return (p.tenant == d.tenant and d.status == "AVAILABLE"
            and (p.subject == d.owner or bool(p.groups.intersection(d.groups))))

def own(p: Principal, d):
    if d is None or p.tenant != d.tenant or p.subject != d.owner:
        deny()

@lru_cache
def key_client(url):
    return jwt.PyJWKClient(url, cache_jwk_set=True, lifespan=300)

def authenticate(authorization: str | None) -> Principal:
    s = settings()
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Bearer token required")
    token = authorization[7:]
    if s.auth_mode == "dev":
        # Explicit local fixtures; no caller-controlled user/tenant headers.
        users = {
          "dev-alice": Principal("tenant-a", "alice", frozenset({"reader", "writer", "analyst", "operator"}), frozenset({"legal"})),
          "dev-bob": Principal("tenant-a", "bob", frozenset({"reader"}), frozenset({"legal"})),
          "dev-mallory": Principal("tenant-b", "mallory", frozenset({"reader", "writer", "analyst"})),
        }
        if token not in users:
            raise HTTPException(401, "Invalid local token")
        return users[token]
    if not s.jwt_jwks_url or not s.jwt_issuer:
        raise HTTPException(503, "Identity provider not configured")
    try:
        key = key_client(s.jwt_jwks_url).get_signing_key_from_jwt(token).key
        claims = jwt.decode(token, key, algorithms=["RS256"], audience=s.jwt_audience,
                            issuer=s.jwt_issuer, options={"require": ["exp", "iss", "aud", "sub", "tenant_id"]})
        if not isinstance(claims["tenant_id"], str) or not isinstance(claims["sub"], str):
            raise ValueError("Invalid identity")
        roles, groups = claims.get("roles", []), claims.get("groups", [])
        if not isinstance(roles, list) or not isinstance(groups, list):
            raise ValueError("Invalid claims")
        return Principal(claims["tenant_id"], claims["sub"], frozenset(roles), frozenset(groups))
    except (jwt.PyJWTError, ValueError, TypeError):
        raise HTTPException(401, "Invalid access token") from None
