"""Real Gmail API OAuth 2.0 authentication module.

Security guarantees:
- Never requests, stores, or accepts a Gmail password.
- Uses least-privilege OAuth scopes (gmail.send + userinfo.email + openid).
- Never logs, prints, or returns raw OAuth tokens or client secrets.
- Keeps credentials.json and token.json strictly on local disk (gitignored).
- Supports cloud deployment via GMAIL_CREDENTIALS_JSON / GMAIL_TOKEN_JSON
  environment variables or mounted secret files (e.g., Render Secret Files).
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, Optional

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from config import GMAIL_SCOPES


class GmailAuthError(RuntimeError):
    """Raised when Gmail OAuth configuration or authorization fails."""


def _restrict_file_permissions(path: Path) -> None:
    """Best-effort restriction of token file permissions on POSIX systems."""
    try:
        if path.exists() and os.name != "nt":
            os.chmod(path, 0o600)
    except OSError:
        pass


def is_cloud_headless() -> bool:
    """Return True when running inside a headless cloud host without loopback browser."""
    if os.getenv("RENDER") or os.getenv("DYNO") or os.getenv("RAILWAY_ENVIRONMENT"):
        return True
    if os.getenv("CLOUD_DEPLOY", "").strip().lower() in ("1", "true", "yes"):
        return True
    if os.name != "nt" and not os.getenv("DISPLAY") and os.getenv("PORT"):
        return True
    return False


_is_cloud_headless = is_cloud_headless


def _write_token_safely(token_path: Path, token_json: str) -> None:
    """Persist refreshed token when destination is writable (ignore read-only secret mounts)."""
    try:
        token_path.parent.mkdir(parents=True, exist_ok=True)
        token_path.write_text(token_json, encoding="utf-8")
        _restrict_file_permissions(token_path)
    except OSError:
        # Read-only secret mount (e.g., /etc/secrets/token.json) — keep refreshed creds in memory.
        pass


def _load_json_from_env(env_var: str) -> Optional[Dict[str, Any]]:
    """Safely parse JSON secret from an environment variable without exposing contents."""
    raw = os.getenv(env_var, "").strip()
    if not raw:
        return None
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else None
    except ValueError:
        return None


def load_saved_credentials(token_path: Path) -> Optional[Credentials]:
    """Load OAuth credentials from token file or GMAIL_TOKEN_JSON env var without a browser."""
    creds: Optional[Credentials] = None

    if token_path.exists():
        try:
            creds = Credentials.from_authorized_user_file(str(token_path), GMAIL_SCOPES)
        except (ValueError, OSError):
            creds = None

    if creds is None:
        token_info = _load_json_from_env("GMAIL_TOKEN_JSON")
        if token_info:
            try:
                creds = Credentials.from_authorized_user_info(token_info, GMAIL_SCOPES)
            except (ValueError, KeyError):
                creds = None

    if creds is None:
        return None

    if creds.valid:
        return creds

    if creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            if token_path.exists() or not _load_json_from_env("GMAIL_TOKEN_JSON"):
                _write_token_safely(token_path, creds.to_json())
            return creds
        except RefreshError:
            return None
    return None


def authenticate_with_oauth(
    credentials_path: Path, token_path: Path, open_browser: bool = True
) -> Credentials:
    """Authenticate using real Google OAuth 2.0 Desktop App flow.

    First tries cached/refreshed token (file or GMAIL_TOKEN_JSON env var). If absent or
    invalid on local desktop, starts the loopback OAuth consent flow using credentials.json.
    """
    creds = load_saved_credentials(token_path)
    if creds:
        return creds

    if _is_cloud_headless():
        raise GmailAuthError(
            "Interactive browser OAuth cannot run on a headless cloud server. "
            "Authorize Gmail once on your local computer to generate 'token.json', "
            "then add its contents as the 'GMAIL_TOKEN_JSON' environment secret (or mount "
            "it as a Secret File and set GMAIL_TOKEN_PATH) in your hosting dashboard."
        )

    if not credentials_path.exists():
        client_info = _load_json_from_env("GMAIL_CREDENTIALS_JSON")
        if not client_info:
            raise GmailAuthError(
                f"OAuth client file not found at '{credentials_path.name}'. "
                "Download your OAuth 2.0 Desktop App credentials JSON from Google Cloud Console "
                "and place it in the project root as 'credentials.json'."
            )
        flow_factory = lambda: InstalledAppFlow.from_client_config(client_info, GMAIL_SCOPES)
    else:
        flow_factory = lambda: InstalledAppFlow.from_client_secrets_file(
            str(credentials_path), GMAIL_SCOPES
        )

    try:
        flow = flow_factory()
        creds = flow.run_local_server(
            port=0,
            open_browser=open_browser,
            access_type="offline",
            prompt="consent",
            authorization_prompt_message=(
                "Please visit this URL in your browser to authorize Gmail sending:\n{url}"
            ),
            success_message=(
                "Authorization successful! You may close this tab and return to HR Connect AI."
            ),
        )
    except Exception as exc:
        raise GmailAuthError(f"OAuth 2.0 authorization failed: {exc}") from exc

    _write_token_safely(token_path, creds.to_json())
    return creds


def get_gmail_service(credentials_path: Path, token_path: Path):
    """Return an authenticated Gmail API v1 service instance."""
    creds = load_saved_credentials(token_path)
    if not creds:
        raise GmailAuthError(
            "Gmail is not authenticated yet. Connect Gmail via OAuth 2.0 first."
        )
    return build("gmail", "v1", credentials=creds, cache_discovery=False)


def get_authenticated_email(creds: Credentials) -> str:
    """Fetch the authenticated Google account email without reading inbox messages."""
    try:
        oauth_service = build("oauth2", "v2", credentials=creds, cache_discovery=False)
        info = oauth_service.userinfo().get().execute()
        return str(info.get("email", "")).strip()
    except Exception:
        return ""


def get_auth_status(credentials_path: Path, token_path: Path) -> Dict[str, Any]:
    """Return safe, non-sensitive OAuth connection status for UI display."""
    has_client_env = bool(_load_json_from_env("GMAIL_CREDENTIALS_JSON"))
    has_token_env = bool(_load_json_from_env("GMAIL_TOKEN_JSON"))
    has_client_file_disk = credentials_path.exists()
    has_token_file_disk = token_path.exists()
    has_client_file = has_client_file_disk or has_client_env
    has_token_file = has_token_file_disk or has_token_env
    creds = load_saved_credentials(token_path) if has_token_file else None
    authenticated = bool(creds and creds.valid)
    email = get_authenticated_email(creds) if authenticated else ""
    return {
        "has_client_file": has_client_file,
        "has_token_file": has_token_file,
        "authenticated": authenticated,
        "email": email,
        "credentials_filename": credentials_path.name,
        "scopes": list(GMAIL_SCOPES),
        "is_cloud": is_cloud_headless(),
        "credential_source": "file" if has_client_file_disk else ("env" if has_client_env else "missing"),
        "token_source": "file" if has_token_file_disk else ("env" if has_token_env else "missing"),
    }


def disconnect_gmail(token_path: Path) -> None:
    """Remove the local OAuth token file to disconnect the account."""
    try:
        if token_path.exists():
            token_path.unlink()
    except OSError:
        # Read-only secret mount on cloud host — remove env secret from host dashboard instead.
        pass
