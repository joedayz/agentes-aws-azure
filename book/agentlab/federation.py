"""Identity across services (chapter 29): audience-bound tokens and token exchange for delegation.

Chapter 26 issued tokens for one gateway inside one process. Once the agent calls an MCP server or another agent,
each hop is a different service, and three rules from MCP authorization and OAuth apply:

- A token is issued for one audience (RFC 8707) and the receiver rejects any other audience.
- No passthrough: a service never forwards the token it received. To call the next service it exchanges it
  (RFC 8693) for a new token with that service as audience and scopes no wider than allowed.
- Delegation is explicit: the exchanged token keeps the user as `sub` and records who acts for them in `act`.

A small HS256 authorization server stands in for Cognito, Entra ID or any OAuth server.
"""
from __future__ import annotations

import secrets
import time
from dataclasses import dataclass, field

import jwt

ISSUER = "https://auth.joedayz.example"


class TokenRejected(Exception):
    def __init__(self, reason: str, status: int = 401):
        super().__init__(reason)
        self.reason, self.status = reason, status


@dataclass
class AuthorizationServer:
    """Issues and exchanges tokens. `grants` says which scopes each audience may receive at most."""
    grants: dict[str, set[str]]
    key: bytes = field(default_factory=lambda: secrets.token_bytes(32))
    ttl_seconds: int = 300
    issued: int = 0

    def issue(self, sub: str, aud: str, scopes: set[str], act: dict | None = None, ttl: int | None = None,
              now: float | None = None) -> str:
        allowed = self.grants.get(aud)
        if allowed is None:
            raise TokenRejected(f"unknown audience {aud}", 400)
        if not scopes <= allowed:
            raise TokenRejected(f"scopes {sorted(scopes - allowed)} are not granted for {aud}", 400)
        now = time.time() if now is None else now
        claims = {"iss": ISSUER, "sub": sub, "aud": aud, "scope": " ".join(sorted(scopes)), "iat": int(now),
                  "exp": int(now + (ttl if ttl is not None else self.ttl_seconds)), "jti": secrets.token_hex(8)}
        if act:
            claims["act"] = act
        self.issued += 1
        return jwt.encode(claims, self.key, algorithm="HS256")

    def exchange(self, subject_token: str, *, received_as: str, actor: str, aud: str, scopes: set[str]) -> str:
        """RFC 8693 token exchange: `actor` (an agent) received `subject_token` as audience `received_as` and
        gets a token for `aud`, still on behalf of the user. Scopes are narrowed by the grants, never widened."""
        claims = self.verify(subject_token, audience=received_as)
        chain = {"sub": actor}
        if "act" in claims:
            chain["act"] = claims["act"]          # nested actors: frontdesk -> support -> shipping
        return self.issue(claims["sub"], aud, scopes, act=chain)

    def verify(self, token: str, audience: str, required_scopes: set[str] | None = None) -> dict:
        try:
            claims = jwt.decode(token, self.key, algorithms=["HS256"], audience=audience, issuer=ISSUER,
                                options={"require": ["exp", "aud", "iss", "sub"]})
        except jwt.ExpiredSignatureError:
            raise TokenRejected("token expired") from None
        except jwt.InvalidAudienceError:
            raise TokenRejected(f"token was not issued for {audience}") from None
        except jwt.InvalidTokenError as exc:
            raise TokenRejected(f"invalid token: {type(exc).__name__}") from None
        missing = (required_scopes or set()) - set(claims.get("scope", "").split())
        if missing:
            raise TokenRejected(f"insufficient scope: needs {sorted(missing)}", 403)
        return claims


def actor_chain(claims: dict) -> list[str]:
    """['support-agent', 'frontdesk'] for a token used by support-agent on behalf of a request from frontdesk."""
    chain, act = [], claims.get("act")
    while act:
        chain.append(act["sub"])
        act = act.get("act")
    return chain
