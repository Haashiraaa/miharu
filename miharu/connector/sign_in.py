"""Signing in (OAuth 2.1): an app registers itself, the owner types the password on miharu's own
page, and the app gets a key for an hour and one to renew it with. The app never sees the password.

Anyone on the internet can reach this. So a key is only ever handed to a known address: Claude's,
or a program on the owner's own computer (Claude Code). Without that rule a stranger could send the
owner a sign-in link that hands the key to them.
"""

from __future__ import annotations

import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlsplit

from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    AuthorizeError,
    OAuthAuthorizationServerProvider,
    RefreshToken,
    RegistrationError,
    construct_redirect_uri,
)
from mcp.shared.auth import InvalidRedirectUriError, OAuthClientInformationFull, OAuthToken
from pydantic import AnyUrl

from miharu.connector.password import Password
from miharu.connector.store import Store
from miharu.logger import logger

CLAUDE = ("https://claude.ai/api/mcp/auth_callback", "https://claude.com/api/mcp/auth_callback")
LOOPBACK = ("localhost", "127.0.0.1")
ACCESS_S = 3600
REFRESH_S = 60 * 24 * 3600  # since it was last used
ASKING_S = 600  # to type the password
CODE_S = 60
MAX_ASKING = 200
TRIES, TRIES_S = 5, 900  # wrong passwords from one address, in this long
KEPT = (
    "client_id",
    "client_secret",
    "client_id_issued_at",
    "client_secret_expires_at",
    "grant_types",
    "response_types",
    "token_endpoint_auth_method",
    "scope",
)


def is_loopback(uri: str) -> bool:
    parts = urlsplit(uri)
    return parts.scheme == "http" and parts.hostname in LOOPBACK


def without_port(uri: str) -> tuple[str | None, str]:
    parts = urlsplit(uri)
    return parts.hostname, parts.path


class Client(OAuthClientInformationFull):
    """Claude Code listens on another port each time, so for it the port may differ (RFC 8252)."""

    def validate_redirect_uri(self, redirect_uri: AnyUrl | None) -> AnyUrl:
        try:
            return super().validate_redirect_uri(redirect_uri)
        except InvalidRedirectUriError:
            given = str(redirect_uri)
            known = [str(uri) for uri in self.redirect_uris or [] if is_loopback(str(uri))]
            if redirect_uri and is_loopback(given) and without_port(given) in map(without_port, known):
                return redirect_uri
            raise


@dataclass(frozen=True)
class Asking:
    """An app that waits for the owner's yes."""

    client_id: str
    app: str
    params: AuthorizationParams
    until: float


class SignIn(OAuthAuthorizationServerProvider[AuthorizationCode, RefreshToken, AccessToken]):
    def __init__(
        self,
        url: str,
        resource: str,
        password: Password,
        store: Store,
        redirects: list[str],
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.url, self.resource = url, resource
        self.password, self.store, self.clock = password, store, clock
        self.redirects = {*CLAUDE, *redirects}
        self.asking: dict[str, Asking] = {}
        self.codes: dict[str, AuthorizationCode] = {}
        self.wrong: dict[str, list[float]] = {}

    def allowed(self, uri: str) -> bool:
        return uri in self.redirects or is_loopback(uri)

    # ---------- apps ----------

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        saved = self.store.clients.get(client_id)
        return Client.model_validate(saved) if saved else None

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        uris = [str(uri) for uri in client_info.redirect_uris or [] if self.allowed(str(uri))][:10]
        if not uris:
            raise RegistrationError("invalid_redirect_uri", "this address is not in miharu's list")
        about = client_info.model_dump(mode="json", include=set(KEPT))  # a stranger chose the rest
        about |= {"redirect_uris": uris, "client_name": (client_info.client_name or "An app")[:60]}
        self.store.clients[str(client_info.client_id)] = about
        self.store.save(self.clock())

    # ---------- the owner's yes ----------

    async def authorize(self, client: OAuthClientInformationFull, params: AuthorizationParams) -> str:
        if not self.allowed(str(params.redirect_uri)):
            raise AuthorizeError("unauthorized_client", "this address is not in miharu's list")
        if params.resource and params.resource.rstrip("/") not in (self.resource, self.url):
            raise AuthorizeError("invalid_target", "this is another server")
        now = self.clock()
        self.asking = {key: a for key, a in self.asking.items() if a.until > now}
        while len(self.asking) >= MAX_ASKING:
            del self.asking[next(iter(self.asking))]
        key = secrets.token_urlsafe(32)
        app = client.client_name or "An app"
        self.asking[key] = Asking(str(client.client_id), app, params, now + ASKING_S)
        return f"{self.url}/sign-in?request={key}"

    def who_asks(self, key: str) -> Asking | None:
        found = self.asking.get(key)
        return found if found and found.until > self.clock() else None

    def may_try(self, address: str) -> bool:
        """Also keeps strangers from making the server busy with hashing."""
        now = self.clock()
        recent = {a: [t for t in times if now - t < TRIES_S] for a, times in self.wrong.items()}
        self.wrong = {a: times for a, times in recent.items() if times}
        return len(self.wrong.get(address, [])) < TRIES

    def note_wrong(self, address: str) -> None:
        self.wrong.setdefault(address, []).append(self.clock())
        logger.warning("a sign-in with a wrong password")

    def approve(self, key: str) -> str | None:
        """The address to send the owner's browser to, with a code that works once."""
        if (found := self.who_asks(key)) is None:
            return None
        del self.asking[key]
        params, now = found.params, self.clock()
        self.codes = {c: about for c, about in self.codes.items() if about.expires_at > now}
        code = secrets.token_urlsafe(32)
        self.codes[code] = AuthorizationCode(
            code=code,
            scopes=params.scopes or [],
            expires_at=now + CODE_S,
            client_id=found.client_id,
            code_challenge=params.code_challenge,
            redirect_uri=params.redirect_uri,
            redirect_uri_provided_explicitly=params.redirect_uri_provided_explicitly,
            resource=self.resource,
        )
        logger.info(f"signed in: {found.app!r}")
        return construct_redirect_uri(str(params.redirect_uri), code=code, state=params.state)

    def refuse(self, key: str) -> str | None:
        if (found := self.who_asks(key)) is None:
            return None
        del self.asking[key]
        return construct_redirect_uri(
            str(found.params.redirect_uri), error="access_denied", state=found.params.state
        )

    # ---------- keys ----------

    def give(self, client_id: str, scopes: list[str], family: str) -> OAuthToken:
        access, refresh, now = secrets.token_urlsafe(32), secrets.token_urlsafe(32), self.clock()
        about = {"client": client_id, "scopes": scopes, "family": family, "mark": self.password.mark()}
        self.store.add_token(access, kind="access", expires=now + ACCESS_S, **about)
        self.store.add_token(refresh, kind="refresh", expires=now + REFRESH_S, **about)
        self.store.save(now)
        return OAuthToken(
            access_token=access, expires_in=ACCESS_S, refresh_token=refresh, scope=" ".join(scopes) or None
        )

    async def load_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: str
    ) -> AuthorizationCode | None:
        return self.codes.get(authorization_code)

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: AuthorizationCode
    ) -> OAuthToken:
        self.codes.pop(authorization_code.code, None)
        return self.give(authorization_code.client_id, authorization_code.scopes, secrets.token_hex(8))

    def known(self, token: str, kind: str) -> dict | None:
        """None too when the password was changed since: a new one signs everything out."""
        found = self.store.token(token, kind, self.clock())
        return found if found and found["mark"] == self.password.mark() else None

    async def load_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: str
    ) -> RefreshToken | None:
        if (found := self.known(refresh_token, "refresh")) is None:
            return None
        return RefreshToken(
            token=refresh_token,
            client_id=found["client"],
            scopes=found["scopes"],
            expires_at=int(found["expires"]),
            resource=self.resource,
        )

    async def exchange_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: RefreshToken, scopes: list[str]
    ) -> OAuthToken:
        found = self.known(refresh_token.token, "refresh") or {"family": secrets.token_hex(8)}
        self.store.drop(refresh_token.token)
        return self.give(refresh_token.client_id, scopes, found["family"])

    async def load_access_token(self, token: str) -> AccessToken | None:
        if (found := self.known(token, "access")) is None:
            return None
        return AccessToken(
            token=token,
            client_id=found["client"],
            scopes=found["scopes"],
            expires_at=int(found["expires"]),
            resource=self.resource,
        )

    async def revoke_token(self, token: AccessToken | RefreshToken) -> None:
        for kind in ("access", "refresh"):
            if found := self.store.token(token.token, kind, self.clock()):
                self.store.drop_family(found["family"])
        self.store.save(self.clock())
