"""Cloud-compatible Google OAuth 2.0 Web flow (Sign-In + per-user Connect Gmail)."""

from __future__ import annotations

import datetime
from typing import Any, Dict, Optional
from urllib.parse import urlencode

import httpx
from google.auth.transport.requests import Request as GoogleAuthRequest
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from saas.config import GMAIL_SCOPES, LOGIN_SCOPES, Settings
from saas.crypto import SecretBox
from saas.models import GmailConnection

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"
GOOGLE_REVOKE_URL = "https://oauth2.googleapis.com/revoke"


class OAuthError(RuntimeError):
    """Raised when Google Web OAuth exchange or token refresh fails."""


def build_google_auth_url(
    settings: Settings,
    redirect_uri: str,
    scopes: list[str],
    state: str,
    prompt: str = "select_account",
    offline: bool = False,
    login_hint: str = "",
) -> str:
    if not settings.google_oauth_configured:
        raise OAuthError(
            "Google Web OAuth is not configured yet (set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET)."
        )
    params: Dict[str, str] = {
        "client_id": settings.google_client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(scopes),
        "state": state,
        "include_granted_scopes": "false",
        "prompt": prompt,
    }
    if offline:
        params["access_type"] = "offline"
    if login_hint.strip():
        params["login_hint"] = login_hint.strip()
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


def build_login_auth_url(settings: Settings, state: str) -> str:
    return build_google_auth_url(
        settings=settings,
        redirect_uri=settings.google_login_redirect_uri,
        scopes=LOGIN_SCOPES,
        state=state,
        prompt="select_account",
        offline=False,
    )


def build_gmail_connect_url(settings: Settings, state: str, login_hint: str = "") -> str:
    return build_google_auth_url(
        settings=settings,
        redirect_uri=settings.google_gmail_redirect_uri,
        scopes=GMAIL_SCOPES,
        state=state,
        prompt="consent select_account",
        offline=True,
        login_hint=login_hint,
    )


def exchange_code_for_tokens(settings: Settings, code: str, redirect_uri: str) -> Dict[str, Any]:
    if not settings.google_oauth_configured:
        raise OAuthError("Google OAuth client credentials are not configured.")
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "code": code,
                    "client_id": settings.google_client_id,
                    "client_secret": settings.google_client_secret,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
    except httpx.HTTPError as exc:
        raise OAuthError(f"Network error contacting Google OAuth: {exc}") from exc

    if resp.status_code != 200:
        raise OAuthError(f"Google token exchange failed (HTTP {resp.status_code}).")
    data = resp.json()
    if not data.get("access_token"):
        raise OAuthError("Google OAuth response did not include an access token.")
    return data


def fetch_google_userinfo(access_token: str) -> Dict[str, Any]:
    try:
        with httpx.Client(timeout=12.0) as client:
            resp = client.get(
                GOOGLE_USERINFO_URL,
                headers={"Authorization": f"Bearer {access_token}"},
            )
    except httpx.HTTPError as exc:
        raise OAuthError(f"Failed fetching Google user profile: {exc}") from exc
    if resp.status_code != 200:
        raise OAuthError(f"Google userinfo request failed (HTTP {resp.status_code}).")
    return resp.json()


def revoke_google_token(token: str) -> None:
    if not token:
        return
    try:
        with httpx.Client(timeout=8.0) as client:
            client.post(GOOGLE_REVOKE_URL, params={"token": token})
    except httpx.HTTPError:
        pass


def build_user_gmail_service(
    settings: Settings,
    box: SecretBox,
    conn: GmailConnection,
    db_session,
):
    """Build an authenticated Gmail API v1 service strictly for ONE user's GmailConnection.

    Automatically refreshes expired access tokens using the encrypted refresh token and
    persists the refreshed access token back to the database.
    """
    if not conn or not conn.is_active:
        raise OAuthError("Gmail is not connected for your account. Connect Gmail first.")

    access_token = box.decrypt_str(conn.encrypted_access_token) if conn.encrypted_access_token else ""
    refresh_token = box.decrypt_str(conn.encrypted_refresh_token) if conn.encrypted_refresh_token else ""
    scopes = [s.strip() for s in (conn.scopes or "").split() if s.strip()] or list(GMAIL_SCOPES)

    expiry_naive: Optional[datetime.datetime] = None
    if conn.token_expiry:
        expiry_naive = conn.token_expiry.astimezone(datetime.timezone.utc).replace(tzinfo=None)

    creds = Credentials(
        token=access_token or None,
        refresh_token=refresh_token or None,
        token_uri=GOOGLE_TOKEN_URL,
        client_id=settings.google_client_id or None,
        client_secret=settings.google_client_secret or None,
        scopes=scopes,
        expiry=expiry_naive,
    )

    if not creds.valid:
        if not creds.refresh_token or not settings.google_oauth_configured:
            raise OAuthError(
                "Your Gmail connection has expired. Please reconnect your Gmail account."
            )
        try:
            creds.refresh(GoogleAuthRequest())
        except Exception as exc:
            raise OAuthError(
                f"Failed to refresh Gmail token. Please reconnect Gmail. ({type(exc).__name__})"
            ) from exc
        conn.encrypted_access_token = box.encrypt_str(creds.token or "")
        if creds.expiry:
            conn.token_expiry = creds.expiry.replace(tzinfo=datetime.timezone.utc)
        conn.updated_at = datetime.datetime.now(datetime.timezone.utc)
        db_session.flush()

    return build("gmail", "v1", credentials=creds, cache_discovery=False)
