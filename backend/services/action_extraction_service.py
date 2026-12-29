
import json
import logging
import re
from datetime import datetime, timezone
from typing import Optional

from bson import ObjectId
from langchain.schema import HumanMessage, SystemMessage

from backend.core import get_llm_client_with_fallback
from backend.database import mongodb
from backend.services.action_service import create_action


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


# --------------------------------------------------
# JSON EXTRACTION
# --------------------------------------------------

def extract_json_array(response_text: str) -> list:
    """Extract a JSON array from the LLM response."""

    if not response_text:
        raise ValueError("AI returned an empty response.")

    text = response_text.strip()

    text = re.sub(
        r"^```(?:json)?\s*",
        "",
        text,
        flags=re.IGNORECASE,
    )

    text = re.sub(r"\s*```$", "", text)

    start = text.find("[")
    end = text.rfind("]")

    if start == -1 or end == -1:
        raise ValueError(
            f"AI response did not contain a JSON array: {text[:500]}"
        )

    result = json.loads(text[start:end + 1])

    if not isinstance(result, list):
        raise ValueError("AI returned an invalid action list.")

    return result


# --------------------------------------------------
# DATE PARSING
# --------------------------------------------------

def parse_due_date(value: Optional[str]):
    """Parse an explicitly identified due date."""

    if not value:
        return None

    try:
        parsed_date = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

        if parsed_date.tzinfo is None:
            parsed_date = parsed_date.replace(
                tzinfo=timezone.utc
            )

        return parsed_date

    except (ValueError, TypeError):
        return None


# --------------------------------------------------
# LLM RESPONSE EXTRACTION
# --------------------------------------------------

def get_response_text(response_content) -> str:
    """Normalize different LLM response content formats."""

    if isinstance(response_content, str):
        return response_content

    if isinstance(response_content, list):
        parts = []

        for item in response_content:

            if isinstance(item, dict):
                parts.append(item.get("text", ""))

            elif isinstance(item, str):
                parts.append(item)

        return "\n".join(parts)

    return str(response_content)


# --------------------------------------------------
# ACTION EXTRACTION
# --------------------------------------------------

async def extract_actions_for_record(
    record_id: str,
    user_id: str,
) -> dict:
    """
    Generate AI action suggestions from a saved record
    and its original source content.

    All database access is scoped to the authenticated user.
    """

    if mongodb.db is None:
        raise RuntimeError("MongoDB is not connected.")

    if not ObjectId.is_valid(record_id):
        raise ValueError("Invalid record ID.")

    record_object_id = ObjectId(record_id)

    # --------------------------------------------------
    # STEP 1: FETCH USER-OWNED RECORD
    # --------------------------------------------------

    record = await mongodb.db["records"].find_one(
        {
            "_id": record_object_id,
            "user_id": user_id,
        }
    )

    if record is None:
        raise ValueError("Record not found.")

    if record.get("verification_status") == "rejected":
        return {
            "status": "skipped",
            "message": "Rejected records cannot generate actions.",
            "count": 0,
            "actions": [],
        }

    # --------------------------------------------------
    # STEP 2: FETCH ORIGINAL SOURCE CONTENT
    # --------------------------------------------------

    source_content = ""

    source_id = record.get("source_id")

    if source_id:

        if isinstance(source_id, str) and ObjectId.is_valid(source_id):
            source_id = ObjectId(source_id)

        source = await mongodb.db["sources"].find_one(
            {
                "_id": source_id,
                "user_id": user_id,
            }
        )

        if source:
            source_content = (
                source.get("content")
                or source.get("extracted_text")
                or ""
            )

    if not isinstance(source_content, str):
        source_content = str(source_content)

    # --------------------------------------------------
    # STEP 3: PREPARE RECORD CONTEXT
    # --------------------------------------------------

    record_context = {
        "title": record.get("title"),
        "type": record.get("type"),
        "status": record.get("status"),
        "verification_status": record.get(
            "verification_status"
        ),
        "attributes": record.get("attributes", {}),
        "uncertain_fields": record.get(
            "uncertain_fields",
            []
        ),
        "original_source_content": source_content[:15000],
    }

    # --------------------------------------------------
    # STEP 4: FETCH EXISTING USER-OWNED ACTIONS
    # --------------------------------------------------

    existing_actions = await mongodb.db["actions"].find(
        {
            "user_id": user_id,
            "source_record_id": record_object_id,
        }
    ).to_list(length=100)

    existing_titles = {
        action.get("title", "").strip().lower()
        for action in existing_actions
        if action.get("title")
    }

    # --------------------------------------------------
    # STEP 5: ASK AI TO IDENTIFY ACTIONS
    # --------------------------------------------------

    system_prompt = """
You are an intelligent personal action extraction assistant.

Your job is to identify practical actions that the user
needs to take based on their saved personal information.

Be helpful, but do not invent commitments or deadlines.

Return only a valid JSON array.
"""

    user_prompt = f"""
Analyze the following saved personal information carefully.

Identify tasks, reminders, follow-ups, renewals, and deadlines
that the user may need to act on.

IMPORTANT INSTRUCTIONS:

1. Read BOTH the structured record and original source content.
2. Identify explicit tasks and commitments mentioned by the user.
3. Identify return deadlines, payment deadlines, registration
   deadlines, renewals, appointments, and pending follow-ups.
4. Convert clear future obligations into actionable suggestions.
5. Do not create tasks for activities that are already completed.
6. Do not invent commitments or activities.
7. Do not invent dates. Use null if no clear due date exists.
8. If a deadline is explicitly stated, preserve that date.
9. Do not create unnecessary actions from ordinary facts.
10. Keep action titles short and specific.
11. Use only these action types:
    task, reminder, follow_up, renewal, deadline.
12. Use only these priorities:
    low, medium, high.
13. Confidence must be a number between 0 and 1.
14. Return at most 10 actions.
15. Return a JSON array only, without markdown or explanation.

Examples of actions:

- "I need to submit my insurance claim."
  -> Submit insurance claim.

- "My subscription expires next month."
  -> Review subscription before expiry.

- "I purchased a laptop and need to register its warranty."
  -> Register laptop warranty.

- "I need to return this item before January 10."
  -> Return the item before January 10.

- "I already paid the electricity bill."
  -> Do not generate an action.

Expected JSON format:

[
  {{
    "title": "Register laptop warranty",
    "description": "Register the laptop warranty using the purchase invoice.",
    "action_type": "task",
    "due_date": null,
    "priority": "medium",
    "confidence": 0.95
  }}
]

SAVED RECORD:

{json.dumps(record_context, default=str, indent=2)}
"""

    client = get_llm_client_with_fallback()

    response = await client.ainvoke([
        SystemMessage(content=system_prompt),
        HumanMessage(content=user_prompt),
    ])

    response_text = get_response_text(response.content)

    logger.info(
        "Action extraction AI response for record %s: %s",
        record_id,
        response_text[:3000],
    )

    suggestions = extract_json_array(response_text)

    # --------------------------------------------------
    # STEP 6: VALIDATE AND SAVE ACTIONS
    # --------------------------------------------------

    created_actions = []
    skipped_actions = []

    for suggestion in suggestions[:10]:

        if not isinstance(suggestion, dict):
            continue

        title = suggestion.get("title")

        if not isinstance(title, str) or not title.strip():
            continue

        title = title.strip()

        # Avoid duplicate suggestions for the same record.
        if title.lower() in existing_titles:
            skipped_actions.append({
                "title": title,
                "reason": "Action already exists.",
            })
            continue

        action_type = suggestion.get(
            "action_type",
            "task"
        )

        if action_type not in VALID_ACTION_TYPES:
            action_type = "task"

        priority = suggestion.get(
            "priority",
            "medium"
        )

        if priority not in VALID_PRIORITIES:
            priority = "medium"

        confidence = suggestion.get(
            "confidence",
            0.5
        )

        try:
            confidence = float(confidence)

        except (ValueError, TypeError):
            confidence = 0.5

        confidence = max(
            0.0,
            min(1.0, confidence)
        )

        due_date = parse_due_date(
            suggestion.get("due_date")
        )

        action = await create_action(
            user_id=user_id,
            title=title,
            description=suggestion.get("description"),
            action_type=action_type,
            due_date=due_date,
            priority=priority,
            confidence=confidence,
            source_record_id=record_id,
        )

        created_actions.append(action)

        existing_titles.add(title.lower())

    # --------------------------------------------------
    # STEP 7: RETURN RESULTS
    # --------------------------------------------------

    logger.info(
        "Action extraction completed for record %s. "
        "Created: %d, Skipped: %d",
        record_id,
        len(created_actions),
        len(skipped_actions),
    )

    return {
        "status": "success",
        "message": "Action extraction completed.",
        "record_id": record_id,
        "count": len(created_actions),
        "actions": created_actions,
        "skipped_actions": skipped_actions,
    }
