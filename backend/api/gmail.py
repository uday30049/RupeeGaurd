
import asyncio
import logging
import base64
import re
import os

from datetime import datetime, timezone

from email.header import decode_header, make_header

from fastapi import APIRouter, HTTPException, Query, Depends
from fastapi.responses import RedirectResponse

from backend.database import mongodb

from backend.services.gmail_service import (
    create_authorization_url,
    complete_authorization,
    is_gmail_connected,
    list_recent_messages,
    get_message,
    disconnect_gmail,
)

from backend.services.extraction_service import extract_information

from backend.services.action_extraction_service import (
    extract_actions_for_record,
)

from backend.api.endpoints import save_extracted_record

from backend.services.auth_dependencies import get_current_user


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/gmail", tags=["Gmail"])

MAX_EMAILS_PER_SYNC = 20
MAX_EMAIL_CONTENT_LENGTH = 4500
MAX_CONCURRENT_EMAILS = 3

FRONTEND_URL = os.getenv(
    "FRONTEND_URL",
    "http://localhost:3000"
).rstrip("/")


PROMOTIONAL_SUBJECTS = [
    "unsubscribe",
    "newsletter",
    "weekly digest",
    "daily digest",
    "special offer",
    "limited time offer",
    "shop now",
    "sale ends",
    "exclusive deal",
    "promotional offer",
    "marketing update",
    "your weekly update",
]

PROMOTIONAL_BODY_INDICATORS = [
    "unsubscribe from this mailing list",
    "manage your email preferences",
    "view this email in your browser",
    "you are receiving this email because",
    "update your preferences",
]

IMPORTANT_SUBJECTS = [
    "receipt",
    "invoice",
    "payment",
    "order",
    "booking",
    "reservation",
    "appointment",
    "interview",
    "application",
    "offer letter",
    "meeting",
    "deadline",
    "subscription",
    "renewal",
    "delivery",
    "confirmation",
    "password",
    "security alert",
    "registration",
]


def get_user_id(current_user: dict) -> str:
    """Extract the authenticated user's MongoDB ID."""

    user_id = current_user.get("_id")

    if not user_id:
        raise HTTPException(
            status_code=401,
            detail="Invalid authenticated user."
        )

    return str(user_id)


def decode_email_header(value: str) -> str:
    if not value:
        return ""

    try:
        return str(make_header(decode_header(value)))
    except Exception:
        return value


def decode_email_body(payload: dict) -> str:
    plain_parts = []
    html_parts = []

    def collect_parts(part):
        mime_type = part.get("mimeType", "")
        body_data = part.get("body", {}).get("data")

        if body_data:
            try:
                decoded = base64.urlsafe_b64decode(
                    body_data + "=" * (-len(body_data) % 4)
                ).decode("utf-8", errors="replace")

                if mime_type == "text/plain":
                    plain_parts.append(decoded)

                elif mime_type == "text/html":
                    html_parts.append(decoded)

            except Exception:
                logger.warning("Could not decode an email MIME part.")

        for child in part.get("parts", []):
            collect_parts(child)

    collect_parts(payload)

    if plain_parts:
        content = "\n".join(plain_parts)

    elif html_parts:
        content = "\n".join(html_parts)

        content = re.sub(
            r"(?is)<(script|style).*?>.*?</\1>",
            " ",
            content
        )

        content = re.sub(r"<[^>]+>", " ", content)
        content = re.sub(r"&nbsp;", " ", content)
        content = re.sub(r"&amp;", "&", content)
        content = re.sub(r"&lt;", "<", content)
        content = re.sub(r"&gt;", ">", content)

    else:
        content = ""

    content = re.sub(r"[ \t]+", " ", content)
    content = re.sub(r"\n\s*\n+", "\n\n", content)

    return content.strip()


def is_irrelevant_email(subject: str, sender: str, body: str) -> bool:
    """
    Filter obvious marketing emails and newsletters.

    Important transactional emails are preserved even when sent
    from automated/no-reply addresses.
    """

    subject_lower = subject.lower()
    sender_lower = sender.lower()
    body_lower = body.lower()

    if any(
        keyword in subject_lower
        for keyword in IMPORTANT_SUBJECTS
    ):
        return False

    if any(
        keyword in subject_lower
        for keyword in PROMOTIONAL_SUBJECTS
    ):
        return True

    promotional_matches = sum(
        indicator in body_lower
        for indicator in PROMOTIONAL_BODY_INDICATORS
    )

    if promotional_matches >= 2:
        return True

    if any(
        keyword in sender_lower
        for keyword in [
            "marketing@",
            "newsletter@",
            "promotions@",
            "offers@",
            "campaign@",
        ]
    ):
        return True

    return False


# --------------------------------------------------
# CONNECT GMAIL
# --------------------------------------------------

@router.get("/connect")
async def connect_gmail(
    current_user: dict = Depends(get_current_user)
):
    try:
        user_id = get_user_id(current_user)

        authorization_url = await create_authorization_url(
            user_id=user_id
        )

        return {
            "authorization_url": authorization_url
        }

    except HTTPException:
        raise

    except Exception:
        logger.exception("Failed to start Gmail authorization")

        raise HTTPException(
            status_code=500,
            detail="Unable to start Gmail connection."
        )


# --------------------------------------------------
# GMAIL OAUTH CALLBACK
# --------------------------------------------------

@router.get("/callback")
async def gmail_callback(
    code: str = Query(None),
    state: str = Query(None),
    error: str = Query(None)
):
    """
    Google redirects here after Gmail authorization.

    This endpoint does not use the normal access-token dependency
    because Google's redirect does not carry our Authorization header.

    Instead, the OAuth state identifies the Recall user who
    originally initiated the Gmail connection.
    """

    if error:
        logger.warning(
            "Google OAuth authorization failed: %s",
            error
        )

        return RedirectResponse(
            url=f"{FRONTEND_URL}/connected-sources?gmail=error"
        )

    if not code or not state:
        return RedirectResponse(
            url=f"{FRONTEND_URL}/connected-sources?gmail=error"
        )

    try:
        db = mongodb.db

        if db is None:
            raise RuntimeError("Database is not connected.")

        state_document = await db["gmail_oauth_states"].find_one({
            "_id": state,
            "expires_at": {
                "$gt": datetime.now(timezone.utc)
            }
        })

        if not state_document:
            raise ValueError(
                "Invalid or expired Gmail OAuth state."
            )

        user_id = state_document.get("user_id")

        if not user_id:
            raise ValueError(
                "OAuth state is not associated with a Recall user."
            )

        await complete_authorization(
            code=code,
            state=state,
            user_id=str(user_id)
        )

        return RedirectResponse(
            url=f"{FRONTEND_URL}/connected-sources?gmail=connected"
        )

    except ValueError as exc:
        logger.warning(
            "Gmail OAuth validation failed: %s",
            exc
        )

        return RedirectResponse(
            url=f"{FRONTEND_URL}/connected-sources?gmail=error"
        )

    except Exception:
        logger.exception("Gmail OAuth callback failed")

        return RedirectResponse(
            url=f"{FRONTEND_URL}/connected-sources?gmail=error"
        )


# --------------------------------------------------
# GMAIL STATUS
# --------------------------------------------------

@router.get("/status")
async def gmail_status(
    current_user: dict = Depends(get_current_user)
):
    try:
        user_id = get_user_id(current_user)

        connected = await is_gmail_connected(
            user_id=user_id
        )

        return {
            "connected": connected
        }

    except HTTPException:
        raise

    except Exception:
        logger.exception("Failed to check Gmail status")

        raise HTTPException(
            status_code=500,
            detail="Unable to check Gmail connection."
        )


# --------------------------------------------------
# DISCONNECT GMAIL
# --------------------------------------------------

@router.post("/disconnect")
async def disconnect_gmail_account(
    current_user: dict = Depends(get_current_user)
):
    try:
        user_id = get_user_id(current_user)

        result = await disconnect_gmail(
            user_id=user_id
        )

        if result["token_revoked"]:
            message = (
                "Gmail disconnected and Google authorization revoked."
            )
        else:
            message = (
                "Gmail disconnected locally, but Google token "
                "revocation could not be confirmed."
            )

        return {
            "status": "success",
            "connected": False,
            "token_revoked": result["token_revoked"],
            "message": message
        }

    except HTTPException:
        raise

    except Exception:
        logger.exception("Failed to disconnect Gmail")

        raise HTTPException(
            status_code=500,
            detail="Unable to disconnect Gmail."
        )


# --------------------------------------------------
# GMAIL SYNC
# --------------------------------------------------

@router.post("/sync")
async def sync_gmail(
    current_user: dict = Depends(get_current_user)
):
    """
    Import up to 20 recent Gmail messages for the authenticated user.

    Each relevant email is:
    1. Saved as a user-specific source.
    2. Extracted into a user-specific structured record.
    3. Analyzed for actionable tasks and follow-ups.

    Existing Gmail message IDs are skipped per user.
    """

    user_id = get_user_id(current_user)

    db = mongodb.db

    if db is None:
        raise HTTPException(
            status_code=500,
            detail="Database is not connected."
        )

    semaphore = asyncio.Semaphore(MAX_CONCURRENT_EMAILS)

    async def process_message(message_info: dict) -> str:
        """
        Possible results:
        imported
        imported_action_failed
        skipped
        filtered
        failed
        """

        async with semaphore:
            message_id = message_info.get("id")

            if not message_id:
                return "skipped"

            try:
                existing_source = await db["sources"].find_one(
                    {
                        "user_id": user_id,
                        "gmail_message_id": message_id
                    },
                    {"_id": 1}
                )

                if existing_source:
                    return "skipped"

                message = await get_message(
                    message_id=message_id,
                    user_id=user_id
                )

                payload = message.get("payload", {})
                headers = payload.get("headers", [])

                header_map = {
                    header.get("name", "").lower(): header.get("value", "")
                    for header in headers
                }

                subject = decode_email_header(
                    header_map.get("subject", "")
                )

                sender = decode_email_header(
                    header_map.get("from", "")
                )

                received_at = message.get("internalDate")

                if received_at:
                    received_at = datetime.fromtimestamp(
                        int(received_at) / 1000,
                        tz=timezone.utc
                    )
                else:
                    received_at = datetime.now(timezone.utc)

                body = decode_email_body(payload)

                if not body:
                    body = message.get("snippet", "")

                if not body.strip():
                    return "skipped"

                if is_irrelevant_email(subject, sender, body):
                    logger.info(
                        "Filtered promotional email for user %s: %s",
                        user_id,
                        subject
                    )
                    return "filtered"

                body = body[:MAX_EMAIL_CONTENT_LENGTH]

                email_content = (
                    f"Email subject: {subject}\n"
                    f"From: {sender}\n"
                    f"Received at: {received_at.isoformat()}\n\n"
                    f"Email content:\n{body}"
                )

                source_result = await db["sources"].insert_one({
                    "user_id": user_id,
                    "type": "email",
                    "title": subject or "Imported Gmail message",
                    "content": email_content,
                    "gmail_message_id": message_id,
                    "sender": sender,
                    "received_at": received_at,
                    "status": "processing",
                    "created_at": datetime.now(timezone.utc)
                })

                # STEP 1: EXTRACT AND SAVE RECORD

                try:
                    extracted_data = await extract_information(
                        email_content
                    )

                    record_id = await save_extracted_record(
                        source_result.inserted_id,
                        extracted_data,
                        user_id=user_id,
                        detect_relationships=False
                    )

                except Exception:
                    logger.exception(
                        "Failed to extract Gmail message %s for user %s",
                        message_id,
                        user_id
                    )

                    await db["sources"].update_one(
                        {
                            "_id": source_result.inserted_id,
                            "user_id": user_id
                        },
                        {
                            "$set": {
                                "status": "extraction_failed"
                            }
                        }
                    )

                    return "failed"

                # STEP 2: GENERATE ACTION SUGGESTIONS

                try:
                    action_result = await extract_actions_for_record(
                        str(record_id),
                        user_id=user_id
                    )

                    logger.info(
                        "Gmail action extraction completed for %s. "
                        "Actions created: %s",
                        message_id,
                        action_result.get("count", 0)
                    )

                    return "imported"

                except Exception:
                    logger.exception(
                        "Action extraction failed for Gmail message %s",
                        message_id
                    )

                    return "imported_action_failed"

            except Exception:
                logger.exception(
                    "Failed to import Gmail message %s for user %s",
                    message_id,
                    user_id
                )
                return "failed"

    try:
        messages = await list_recent_messages(
            user_id=user_id,
            max_results=MAX_EMAILS_PER_SYNC
        )

        results = await asyncio.gather(
            *(process_message(message_info) for message_info in messages)
        )

        action_failed = results.count("imported_action_failed")

        counts = {
            "imported": (
                results.count("imported") + action_failed
            ),
            "actions_extraction_failed": action_failed,
            "filtered": results.count("filtered"),
            "skipped": results.count("skipped"),
            "failed": results.count("failed"),
        }

        return {
            "status": "success",
            "total_fetched": len(messages),
            **counts,
            "message": "Gmail sync completed."
        }

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc)
        )

    except Exception:
        logger.exception(
            "Gmail synchronization failed for user %s",
            user_id
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to synchronize Gmail messages."
        )
