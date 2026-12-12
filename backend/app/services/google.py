"""Вход через Google: OAuth 2.0 authorization code + PKCE (S256).

Библиотека OAuth не нужна: два HTTP-запроса (обмен кода и userinfo) по HTTPS к
Google. ID-токен не разбираем — данные берём из userinfo, полученного по
только что выданному access-токену.
"""

import base64
import hashlib
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx2 as httpx

from app.core.config import Settings

AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"


@dataclass(frozen=True)
class GoogleProfile:
    subject: str
    email: str
    email_verified: bool
    name: str | None


class GoogleError(Exception):
    pass


def code_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def authorize_url(settings: Settings, state: str, verifier: str) -> str:
    query = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "code_challenge": code_challenge(verifier),
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    return f"{AUTHORIZE_URL}?{urlencode(query)}"


class GoogleClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def fetch_profile(self, code: str, verifier: str) -> GoogleProfile:
        try:
            with httpx.Client(timeout=10) as client:
                token = client.post(
                    TOKEN_URL,
                    data={
                        "code": code,
                        "client_id": self.settings.google_client_id,
                        "client_secret": self.settings.google_client_secret.get_secret_value(),
                        "redirect_uri": self.settings.google_redirect_uri,
                        "grant_type": "authorization_code",
                        "code_verifier": verifier,
                    },
                )
                token.raise_for_status()
                access = token.json()["access_token"]
                info = client.get(USERINFO_URL, headers={"Authorization": f"Bearer {access}"})
                info.raise_for_status()
                data = info.json()
        except (httpx.HTTPError, KeyError, ValueError) as error:
            raise GoogleError from error
        if not data.get("sub") or not data.get("email"):
            raise GoogleError
        return GoogleProfile(
            subject=str(data["sub"]),
            email=str(data["email"]).strip().lower(),
            email_verified=data.get("email_verified") is True,
            name=data.get("name"),
        )
