
import logging
from datetime import datetime, timezone
from typing import Optional

from bson import ObjectId

from backend.database import mongodb


logger = logging.getLogger(__name__)


VALID_ACTION_TYPES = {
    "task",
    "reminder",
    "follow_up",
    "renewal",
    "deadline",
}

VALID_PRIORITIES = {
    "low",
    "medium",
    "high",
}

VALID_STATUSES = {
    "suggested",
    "pending",
    "completed",
    "dismissed",
}


def get_actions_collection():
    if mongodb.db is None:
        raise RuntimeError("MongoDB is not connected.")

    return mongodb.db["actions"]


def serialize_action(action: dict) -> dict:
    if not action:
        return {}

    action["_id"] = str(action["_id"])

    if action.get("source_record_id"):
        action["source_record_id"] = str(
            action["source_record_id"]
        )

    return action


async def create_action(
    title: str,
    source_record_id: str,
    description: Optional[str] = None,
    action_type: str = "task",
    due_date: Optional[datetime] = None,
    priority: str = "medium",
    confidence: Optional[float] = None,
) -> dict:

    if not title or not title.strip():
        raise ValueError("Action title cannot be empty.")

    if not ObjectId.is_valid(source_record_id):
        raise ValueError("Invalid source record ID.")

    if action_type not in VALID_ACTION_TYPES:
        raise ValueError("Invalid action type.")

    if priority not in VALID_PRIORITIES:
        raise ValueError("Invalid priority.")

    if confidence is not None and not 0 <= confidence <= 1:
        raise ValueError("Confidence must be between 0 and 1.")

    collection = get_actions_collection()
    now = datetime.now(timezone.utc)

    action = {
        "title": title.strip(),
        "description": description.strip() if description else None,
        "action_type": action_type,
        "due_date": due_date,
        "priority": priority,
        "status": "suggested",
        "source_record_id": ObjectId(source_record_id),
        "confidence": confidence,
        "created_at": now,
        "updated_at": now,
        "completed_at": None,
    }

    result = await collection.insert_one(action)

    saved_action = await collection.find_one(
        {"_id": result.inserted_id}
    )

    logger.info("Created action: %s", result.inserted_id)

    return serialize_action(saved_action)


async def get_actions(
    status: Optional[str] = None,
    limit: int = 100,
) -> list:

    collection = get_actions_collection()

    query = {}

    if status:
        if status not in VALID_STATUSES:
            raise ValueError("Invalid action status.")

        query["status"] = status

    cursor = (
        collection
        .find(query)
        .sort("created_at", -1)
        .limit(limit)
    )

    actions = await cursor.to_list(length=limit)

    return [
        serialize_action(action)
        for action in actions
    ]


async def get_action(action_id: str) -> Optional[dict]:

    if not ObjectId.is_valid(action_id):
        return None

    collection = get_actions_collection()

    action = await collection.find_one(
        {"_id": ObjectId(action_id)}
    )

    return serialize_action(action) if action else None


async def _update_action_status(
    action_id: str,
    new_status: str,
) -> Optional[dict]:

    if not ObjectId.is_valid(action_id):
        return None

    collection = get_actions_collection()
    now = datetime.now(timezone.utc)

    update_fields = {
        "status": new_status,
        "updated_at": now,
    }

    if new_status == "completed":
        update_fields["completed_at"] = now
    else:
        update_fields["completed_at"] = None

    result = await collection.update_one(
        {
            "_id": ObjectId(action_id),
            "status": {"$in": ["suggested", "pending"]},
        },
        {"$set": update_fields},
    )

    if result.modified_count == 0:
        return None

    return await get_action(action_id)


async def confirm_action(action_id: str) -> Optional[dict]:
    return await _update_action_status(
        action_id,
        "pending",
    )


async def dismiss_action(action_id: str) -> Optional[dict]:
    return await _update_action_status(
        action_id,
        "dismissed",
    )


async def complete_action(action_id: str) -> Optional[dict]:
    if not ObjectId.is_valid(action_id):
        return None

    collection = get_actions_collection()
    now = datetime.now(timezone.utc)

    result = await collection.update_one(
        {
            "_id": ObjectId(action_id),
            "status": "pending",
        },
        {
            "$set": {
                "status": "completed",
                "completed_at": now,
                "updated_at": now,
            },
        },
    )

    if result.modified_count == 0:
        return None

    return await get_action(action_id)
