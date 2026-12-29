
import os
import json
import logging
import asyncio
import urllib.parse
import urllib.request

from datetime import datetime, timezone, timedelta

from google_auth_oauthlib.flow import Flow
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request

from googleapiclient.discovery import build

from backend.database import mongodb


logger = logging.getLogger(__name__)


GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly"
]

CREDENTIALS_COLLECTION = "gmail_credentials"
OAUTH_STATE_COLLECTION = "gmail_oauth_states"


def validate_user_id(user_id: str) -> str:
    """Validate and return the authenticated Recall user ID."""

    if not user_id or not str(user_id).strip():
        raise ValueError("User ID is required.")

    return str(user_id).strip()


def get_google_client_config() -> dict:
    """
    Build Google OAuth configuration from environment variables.
    """

    client_id = os.getenv("GOOGLE_CLIENT_ID")
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET")
    redirect_uri = os.getenv("GOOGLE_REDIRECT_URI")

    if not client_id or not client_secret or not redirect_uri:
        raise ValueError(
            "Google OAuth environment variables are missing."
        )

    return {
        "web": {
            "client_id": client_id,
            "client_secret": client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [redirect_uri]
        }
    }


def create_oauth_flow(state: str = None) -> Flow:
    """
    Create a Google OAuth flow with PKCE enabled.
    """

    config = get_google_client_config()
    redirect_uri = os.getenv("GOOGLE_REDIRECT_URI")

    flow = Flow.from_client_config(
        config,
        scopes=GMAIL_SCOPES,
        state=state,
        autogenerate_code_verifier=True
    )

    flow.redirect_uri = redirect_uri

    return flow


async def create_authorization_url(user_id: str) -> str:
    """
    Generate the Google OAuth authorization URL.

    Associate the OAuth state and PKCE verifier with the
    authenticated Recall user who initiated the connection.
    """

    user_id = validate_user_id(user_id)

    flow = create_oauth_flow()

    authorization_url, state = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent"
    )

    db = mongodb.db

    now = datetime.now(timezone.utc)

    await db[OAUTH_STATE_COLLECTION].delete_many({
        "expires_at": {
            "$lt": now
        }
    })

    await db[OAUTH_STATE_COLLECTION].insert_one({
        "_id": state,
        "user_id": user_id,
        "code_verifier": flow.code_verifier,
        "created_at": now,
        "expires_at": now + timedelta(minutes=10)
    })

    logger.info(
        "Gmail OAuth authorization URL generated for user %s.",
        user_id
    )

    return authorization_url


async def complete_authorization(
    code: str,
    state: str,
    user_id: str
) -> dict:
    """
    Exchange the OAuth authorization code for credentials
    and store them under the authenticated Recall user.

    Verify that the OAuth state belongs to the same user
    who is completing the authorization.
    """

    user_id = validate_user_id(user_id)

    if not code or not state:
        raise ValueError(
            "Authorization code and state are required."
        )

    db = mongodb.db

    state_document = await db[OAUTH_STATE_COLLECTION].find_one({
        "_id": state,
        "user_id": user_id,
        "expires_at": {
            "$gt": datetime.now(timezone.utc)
        }
    })

    if not state_document:
        raise ValueError(
            "Invalid, expired, or unauthorized OAuth state. "
            "Please reconnect Gmail."
        )

    code_verifier = state_document.get("code_verifier")

    if not code_verifier:
        raise ValueError(
            "PKCE code verifier is missing. Please reconnect Gmail."
        )

    flow = create_oauth_flow(state=state)

    # Restore the exact verifier generated during authorization.
    flow.code_verifier = code_verifier

    await asyncio.to_thread(
        flow.fetch_token,
        code=code
    )

    credentials = flow.credentials

    if not credentials or not credentials.valid:
        raise ValueError(
            "Google authorization did not return valid credentials."
        )

    credentials_json = json.loads(credentials.to_json())

    now = datetime.now(timezone.utc)

    await db[CREDENTIALS_COLLECTION].update_one(
        {
            "user_id": user_id
        },
        {
            "$set": {
                "user_id": user_id,
                "credentials": credentials_json,
                "connected_at": now,
                "updated_at": now
            }
        },
        upsert=True
    )

    await db[OAUTH_STATE_COLLECTION].delete_one({
        "_id": state,
        "user_id": user_id
    })

    logger.info(
        "Gmail account connected successfully for user %s.",
        user_id
    )

    return {
        "connected": True,
        "message": "Gmail connected successfully."
    }


async def get_credentials(user_id: str):
    """
    Retrieve the authenticated user's Gmail credentials.

    Refresh expired access tokens when possible.
    """

    user_id = validate_user_id(user_id)

    db = mongodb.db

    document = await db[CREDENTIALS_COLLECTION].find_one({
        "user_id": user_id
    })

    if not document or not document.get("credentials"):
        return None

    credentials = Credentials.from_authorized_user_info(
        document["credentials"],
        GMAIL_SCOPES
    )

    if credentials.expired and credentials.refresh_token:

        await asyncio.to_thread(
            credentials.refresh,
            Request()
        )

        await db[CREDENTIALS_COLLECTION].update_one(
            {
                "user_id": user_id
            },
            {
                "$set": {
                    "credentials": json.loads(
                        credentials.to_json()
                    ),
                    "updated_at": datetime.now(timezone.utc)
                }
            }
        )

    if not credentials.valid:
        return None

    return credentials


async def get_gmail_service(user_id: str):
    """
    Build an authenticated Gmail API service for a Recall user.
    """

    user_id = validate_user_id(user_id)

    credentials = await get_credentials(user_id)

    if not credentials:
        return None

    return await asyncio.to_thread(
        build,
        "gmail",
        "v1",
        credentials=credentials,
        cache_discovery=False
    )


async def is_gmail_connected(user_id: str) -> bool:
    """
    Check whether the user's Gmail connection is valid.
    """

    user_id = validate_user_id(user_id)

    credentials = await get_credentials(user_id)

    return credentials is not None


async def list_recent_messages(
    user_id: str,
    max_results: int = 20
) -> list:
    """
    Fetch recent Gmail message IDs for a specific Recall user.

    The maximum number of messages is capped at 20.
    """

    user_id = validate_user_id(user_id)

    max_results = max(1, min(max_results, 20))

    service = await get_gmail_service(user_id)

    if not service:
        raise ValueError(
            "Gmail is not connected. Please connect your account first."
        )

    response = await asyncio.to_thread(
        lambda: service.users().messages().list(
            userId="me",
            maxResults=max_results
        ).execute()
    )

    return response.get("messages", [])


async def get_message(
    message_id: str,
    user_id: str
) -> dict:
    """
    Retrieve a complete Gmail message belonging to a Recall user.
    """

    user_id = validate_user_id(user_id)

    if not message_id:
        raise ValueError("Message ID cannot be empty.")

    service = await get_gmail_service(user_id)

    if not service:
        raise ValueError(
            "Gmail is not connected. Please connect your account first."
        )

    message = await asyncio.to_thread(
        lambda: service.users().messages().get(
            userId="me",
            id=message_id,
            format="full"
        ).execute()
    )

    return message


def revoke_google_token(token: str) -> bool:
    """
    Revoke a Google OAuth access or refresh token.

    Returns True when Google confirms revocation.
    """

    if not token:
        return False

    revoke_url = "https://oauth2.googleapis.com/revoke"

    request_data = urllib.parse.urlencode({
        "token": token
    }).encode("utf-8")

    request = urllib.request.Request(
        revoke_url,
        data=request_data,
        headers={
            "Content-Type": "application/x-www-form-urlencoded"
        },
        method="POST"
    )

    try:
        with urllib.request.urlopen(
            request,
            timeout=15
        ) as response:
            return response.status == 200

    except Exception:
        logger.exception("Google OAuth token revocation failed.")
        return False


async def disconnect_gmail(user_id: str) -> dict:
    """
    Disconnect only the authenticated user's Gmail account.

    Revoke Google's OAuth token and delete that user's
    locally stored credentials and pending OAuth states.

    Previously imported Recall data is preserved.
    """

    user_id = validate_user_id(user_id)

    db = mongodb.db

    if db is None:
        raise RuntimeError("Database is not connected.")

    document = await db[CREDENTIALS_COLLECTION].find_one({
        "user_id": user_id
    })

    credentials_data = (
        document.get("credentials", {})
        if document else {}
    )

    token = (
        credentials_data.get("refresh_token")
        or credentials_data.get("token")
    )

    await db[CREDENTIALS_COLLECTION].delete_one({
        "user_id": user_id
    })

    await db[OAUTH_STATE_COLLECTION].delete_many({
        "user_id": user_id
    })

    token_revoked = False

    if token:
        token_revoked = await asyncio.to_thread(
            revoke_google_token,
            token
        )

    logger.info(
        "Gmail disconnected for user %s. Google token revoked: %s",
        user_id,
        token_revoked
    )

    return {
        "connected": False,
        "token_revoked": token_revoked
    }
