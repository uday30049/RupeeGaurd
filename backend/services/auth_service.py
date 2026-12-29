import os
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from bson import ObjectId
from google.auth.transport.requests import Request
from google.oauth2 import id_token
from pwdlib import PasswordHash
from pymongo.errors import DuplicateKeyError

from backend.database import mongodb


logger = logging.getLogger(__name__)

password_hasher = PasswordHash.recommended()

JWT_SECRET = os.getenv("JWT_SECRET")
JWT_ALGORITHM = "HS256"

ACCESS_TOKEN_EXPIRE_MINUTES = int(
    os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "15")
)

REFRESH_TOKEN_EXPIRE_DAYS = int(
    os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "7")
)

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")

LEGACY_CLAIM_ID = "legacy_data_owner"

LEGACY_COLLECTIONS = [
    "sources",
    "records",
    "actions",
    "relationships",
    "gmail_credentials",
    "gmail_oauth_states",
]


def get_users_collection():
    if mongodb.db is None:
        raise RuntimeError("MongoDB is not connected.")

    return mongodb.db["users"]


def validate_auth_config():
    if not JWT_SECRET:
        raise RuntimeError(
            "JWT_SECRET is missing from the environment."
        )


def serialize_user(user: Optional[dict]) -> Optional[dict]:
    if not user:
        return None

    return {
        "id": str(user["_id"]),
        "email": user["email"],
        "name": user.get("name"),
        "picture": user.get("picture"),
        "created_at": user.get("created_at"),
    }


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(
    plain_password: str,
    hashed_password: str,
) -> bool:
    try:
        return password_hasher.verify(
            plain_password,
            hashed_password,
        )
    except Exception:
        return False


def create_access_token(user_id: str) -> str:
    validate_auth_config()

    now = datetime.now(timezone.utc)

    payload = {
        "sub": user_id,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(
            minutes=ACCESS_TOKEN_EXPIRE_MINUTES
        ),
    }

    return jwt.encode(
        payload,
        JWT_SECRET,
        algorithm=JWT_ALGORITHM,
    )


def create_refresh_token(user_id: str) -> str:
    validate_auth_config()

    now = datetime.now(timezone.utc)

    payload = {
        "sub": user_id,
        "type": "refresh",
        "iat": now,
        "exp": now + timedelta(
            days=REFRESH_TOKEN_EXPIRE_DAYS
        ),
    }

    return jwt.encode(
        payload,
        JWT_SECRET,
        algorithm=JWT_ALGORITHM,
    )


def decode_token(
    token: str,
    expected_type: str,
) -> Optional[str]:
    validate_auth_config()

    try:
        payload = jwt.decode(
            token,
            JWT_SECRET,
            algorithms=[JWT_ALGORITHM],
        )

        if payload.get("type") != expected_type:
            return None

        user_id = payload.get("sub")

        if not user_id or not ObjectId.is_valid(user_id):
            return None

        return user_id

    except jwt.InvalidTokenError:
        return None


async def ensure_user_indexes():
    collection = get_users_collection()

    await collection.create_index(
        "email",
        unique=True,
    )


async def _insert_user_with_legacy_claim(user: dict) -> ObjectId:
    """
    Create a user and atomically assign legacy data to the
    first registered account.

    The user insertion, legacy ownership marker, and migration
    all happen in one MongoDB transaction.
    """

    if mongodb.client is None or mongodb.db is None:
        raise RuntimeError("MongoDB is not connected.")

    users = mongodb.db["users"]
    metadata = mongodb.db["app_metadata"]

    async def insert_without_claim() -> ObjectId:
        async with mongodb.client.start_session() as session:
            async with await session.start_transaction():
                result = await users.insert_one(
                    user,
                    session=session,
                )

        return result.inserted_id

    try:
        async with mongodb.client.start_session() as session:
            async with await session.start_transaction():
                result = await users.insert_one(
                    user,
                    session=session,
                )

                user_id = str(result.inserted_id)

                claim = await metadata.find_one(
                    {"_id": LEGACY_CLAIM_ID},
                    session=session,
                )

                if claim is None:
                    await metadata.insert_one(
                        {
                            "_id": LEGACY_CLAIM_ID,
                            "user_id": user_id,
                            "claimed_at": datetime.now(timezone.utc),
                        },
                        session=session,
                    )

                    for collection_name in LEGACY_COLLECTIONS:
                        collection = mongodb.db[collection_name]

                        await collection.update_many(
                            {
                                "$or": [
                                    {"user_id": {"$exists": False}},
                                    {"user_id": None},
                                ]
                            },
                            {
                                "$set": {
                                    "user_id": user_id,
                                }
                            },
                            session=session,
                        )

                    logger.info(
                        "Legacy Recall data assigned to first account: %s",
                        user_id,
                    )

        return result.inserted_id

    except DuplicateKeyError:
        existing_user = await users.find_one(
            {"email": user["email"]}
        )

        if existing_user:
            raise ValueError(
                "An account with this email already exists."
            )

        return await insert_without_claim()


async def create_user(
    email: str,
    password: str,
    name: Optional[str] = None,
) -> dict:
    collection = get_users_collection()

    normalized_email = email.strip().lower()

    if not normalized_email:
        raise ValueError("Email is required.")

    if len(password) < 8:
        raise ValueError(
            "Password must contain at least 8 characters."
        )

    await ensure_user_indexes()

    now = datetime.now(timezone.utc)

    user = {
        "email": normalized_email,
        "password_hash": hash_password(password),
        "name": name.strip() if name else None,
        "picture": None,
        "google_id": None,
        "auth_provider": "email",
        "created_at": now,
        "updated_at": now,
    }

    try:
        user_id = await _insert_user_with_legacy_claim(user)

    except ValueError:
        raise

    except Exception:
        logger.exception("User registration failed.")
        raise

    saved_user = await collection.find_one(
        {"_id": user_id}
    )

    return saved_user


async def authenticate_user(
    email: str,
    password: str,
) -> Optional[dict]:
    collection = get_users_collection()

    normalized_email = email.strip().lower()

    user = await collection.find_one(
        {"email": normalized_email}
    )

    if not user:
        return None

    password_hash = user.get("password_hash")

    if not password_hash:
        return None

    if not verify_password(password, password_hash):
        return None

    return user


async def authenticate_google_user(
    credential: str,
) -> dict:
    if not GOOGLE_CLIENT_ID:
        raise RuntimeError(
            "GOOGLE_CLIENT_ID is missing from the environment."
        )

    try:
        google_user = id_token.verify_oauth2_token(
            credential,
            Request(),
            GOOGLE_CLIENT_ID,
        )

    except ValueError:
        raise ValueError(
            "Invalid Google sign-in credential."
        )

    email = google_user.get("email", "").strip().lower()

    if not email or not google_user.get("email_verified"):
        raise ValueError(
            "Google account must have a verified email address."
        )

    google_id = google_user.get("sub")

    if not google_id:
        raise ValueError(
            "Google did not return a valid account identifier."
        )

    collection = get_users_collection()

    await ensure_user_indexes()

    now = datetime.now(timezone.utc)

    existing_user = await collection.find_one(
        {"email": email}
    )

    if existing_user:
        existing_google_id = existing_user.get("google_id")

        if existing_google_id and existing_google_id != google_id:
            raise ValueError(
                "This email is already linked to a different Google account."
            )

        update_fields = {
            "updated_at": now,
        }

        if not existing_google_id:
            update_fields["google_id"] = google_id

        if not existing_user.get("name"):
            update_fields["name"] = google_user.get("name")

        if not existing_user.get("picture"):
            update_fields["picture"] = google_user.get("picture")

        await collection.update_one(
            {
                "_id": existing_user["_id"],
                "$or": [
                    {"google_id": google_id},
                    {"google_id": None},
                    {"google_id": {"$exists": False}},
                ],
            },
            {
                "$set": update_fields,
            },
        )

        updated_user = await collection.find_one(
            {"_id": existing_user["_id"]}
        )

        if not updated_user:
            raise ValueError(
                "Unable to retrieve the Google account."
            )

        if updated_user.get("google_id") != google_id:
            raise ValueError(
                "This email is already linked to a different Google account."
            )

        return updated_user

    user = {
        "email": email,
        "password_hash": None,
        "name": google_user.get("name"),
        "picture": google_user.get("picture"),
        "google_id": google_id,
        "auth_provider": "google",
        "created_at": now,
        "updated_at": now,
    }

    try:
        user_id = await _insert_user_with_legacy_claim(user)

        logger.info(
            "Created Recall Google account for %s",
            email,
        )

        return await collection.find_one(
            {"_id": user_id}
        )

    except ValueError:
        raise

    except Exception:
        existing_user = await collection.find_one(
            {"email": email}
        )

        if not existing_user:
            raise

        existing_google_id = existing_user.get("google_id")

        if existing_google_id and existing_google_id != google_id:
            raise ValueError(
                "This email is already linked to a different Google account."
            )

        await collection.update_one(
            {
                "_id": existing_user["_id"],
                "$or": [
                    {"google_id": google_id},
                    {"google_id": None},
                    {"google_id": {"$exists": False}},
                ],
            },
            {
                "$set": {
                    "google_id": google_id,
                    "updated_at": now,
                }
            },
        )

        updated_user = await collection.find_one(
            {"_id": existing_user["_id"]}
        )

        if not updated_user or updated_user.get("google_id") != google_id:
            raise ValueError(
                "This email is already linked to a different Google account."
            )

        return updated_user


async def get_user_by_id(user_id: str) -> Optional[dict]:
    if not ObjectId.is_valid(user_id):
        return None

    collection = get_users_collection()

    return await collection.find_one(
        {"_id": ObjectId(user_id)}
    )


def create_token_pair(user: dict) -> dict:
    user_id = str(user["_id"])

    return {
        "access_token": create_access_token(user_id),
        "refresh_token": create_refresh_token(user_id),
        "token_type": "bearer",
        "user": serialize_user(user),
    }