
import json
import logging
import re
from datetime import datetime, timezone

from bson import ObjectId

from backend.core import get_llm_client_with_fallback
from backend.database import mongodb


logger = logging.getLogger(__name__)


RELATIONSHIP_TYPES = {
    "same_subject",
    "related_to",
    "supports",
    "contradicts",
    "follows_up_on",
    "belongs_to",
}


def clean_attributes(value, depth=0):
    """
    Remove sensitive fields and limit nested data
    before sending records to the LLM.
    """

    if depth > 5:
        return "[Nested data omitted]"

    sensitive_keys = {
        "phone",
        "email",
        "address",
        "account_number",
        "bsb_number",
        "register_number",
        "digital_id",
        "password",
        "token",
        "secret",
    }

    if isinstance(value, dict):
        cleaned = {}

        for key, item in value.items():
            normalized_key = str(key).lower()

            if any(
                sensitive in normalized_key
                for sensitive in sensitive_keys
            ):
                continue

            cleaned[str(key)] = clean_attributes(
                item,
                depth + 1
            )

        return cleaned

    if isinstance(value, list):
        return [
            clean_attributes(item, depth + 1)
            for item in value[:30]
        ]

    if isinstance(value, str):
        return value[:500]

    if isinstance(value, (int, float, bool)) or value is None:
        return value

    return str(value)[:200]


def parse_json_response(content):
    """Parse JSON returned by the LLM."""

    if isinstance(content, dict):
        return content

    text = str(content).strip()

    text = re.sub(
        r"^```(?:json)?\s*",
        "",
        text,
        flags=re.IGNORECASE
    )

    text = re.sub(r"\s*```$", "", text)

    try:
        return json.loads(text)

    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")

        if start == -1 or end == -1:
            raise ValueError(
                "LLM did not return valid JSON."
            )

        return json.loads(text[start:end + 1])


async def create_relationships_for_record(
    record_id: str,
    user_id: str,
):
    """
    Find meaningful relationships between a newly saved
    record and existing records belonging to the same user.

    AI-generated relationships are stored as suggestions.
    Original records are never modified.
    """

    if mongodb.db is None:
        raise RuntimeError("MongoDB is not connected.")

    try:
        current_id = ObjectId(record_id)

    except Exception as error:
        raise ValueError("Invalid record ID.") from error

    records_collection = mongodb.db["records"]
    relationships_collection = mongodb.db["relationships"]

    # --------------------------------------------------
    # STEP 1: FETCH USER-OWNED CURRENT RECORD
    # --------------------------------------------------

    current_record = await records_collection.find_one({
        "_id": current_id,
        "user_id": user_id,
    })

    if current_record is None:
        raise ValueError("Record not found.")

    if current_record.get("verification_status") == "rejected":
        return {
            "status": "skipped",
            "reason": "Rejected records are not used for relationships.",
            "created": 0,
        }

    # --------------------------------------------------
    # STEP 2: FIND USER-OWNED CANDIDATE RECORDS
    # --------------------------------------------------

    cursor = records_collection.find({
        "user_id": user_id,
        "_id": {"$ne": current_id},
        "verification_status": {"$ne": "rejected"},
    }).sort(
        "created_at",
        -1
    ).limit(40)

    candidates = await cursor.to_list(length=40)

    if not candidates:
        return {
            "status": "success",
            "created": 0,
            "message": "No existing records to connect.",
        }

    # --------------------------------------------------
    # STEP 3: PREPARE LIMITED RECORD CONTEXT
    # --------------------------------------------------

    current_context = {
        "id": str(current_record["_id"]),
        "type": current_record.get("type"),
        "title": current_record.get("title"),
        "status": current_record.get("status"),
        "attributes": clean_attributes(
            current_record.get("attributes", {})
        ),
    }

    candidate_context = []

    for record in candidates:
        candidate_context.append({
            "id": str(record["_id"]),
            "type": record.get("type"),
            "title": record.get("title"),
            "status": record.get("status"),
            "attributes": clean_attributes(
                record.get("attributes", {})
            ),
        })

    # --------------------------------------------------
    # STEP 4: ASK AI TO IDENTIFY MEANINGFUL CONNECTIONS
    # --------------------------------------------------

    prompt = f"""
You are identifying relationships between a person's
saved personal knowledge records.

Find only meaningful connections supported by the
information explicitly present in the records.

NEW RECORD:
{json.dumps(current_context, ensure_ascii=False)}

EXISTING RECORDS:
{json.dumps(candidate_context, ensure_ascii=False)}

Allowed relationship types:
- same_subject
- related_to
- supports
- contradicts
- follows_up_on
- belongs_to

Rules:
1. Do not invent relationships.
2. Do not connect records merely because they share
   generic words, technologies, or locations.
3. Connect records when they describe the same entity,
   subject, event, project, plan, or a meaningful follow-up.
4. A purchase and its warranty document may be connected.
5. A person's profile and academic record may be connected
   when they clearly describe the same person.
6. Do not treat a plan as a completed fact.
7. Ignore rejected records.
8. Use only the supplied record IDs.
9. Evidence must explain exactly why the records connect.
10. Return an empty array if there are no meaningful connections.
11. Confidence must be between 0 and 1.
12. Return at most 8 relationships.

Return ONLY valid JSON in this format:

{{
  "relationships": [
    {{
      "candidate_id": "existing record ID",
      "relationship_type": "same_subject",
      "description": "Short explanation of the connection.",
      "evidence": [
        "Specific matching information"
      ],
      "confidence": 0.95
    }}
  ]
}}
"""

    client = get_llm_client_with_fallback()

    response = await client.ainvoke(prompt)

    parsed_response = parse_json_response(
        response.content
    )

    proposed_relationships = parsed_response.get(
        "relationships",
        []
    )

    if not isinstance(proposed_relationships, list):
        raise ValueError(
            "Invalid relationship response from AI."
        )

    # --------------------------------------------------
    # STEP 5: VALIDATE AND SAVE RELATIONSHIPS
    # --------------------------------------------------

    candidate_ids = {
        str(record["_id"])
        for record in candidates
    }

    created_count = 0

    for relationship in proposed_relationships[:8]:

        if not isinstance(relationship, dict):
            continue

        candidate_id = relationship.get("candidate_id")

        if candidate_id not in candidate_ids:
            continue

        relationship_type = relationship.get(
            "relationship_type"
        )

        if relationship_type not in RELATIONSHIP_TYPES:
            continue

        try:
            confidence = float(
                relationship.get("confidence", 0)
            )

        except (TypeError, ValueError):
            continue

        if confidence < 0.75 or confidence > 1:
            continue

        description = str(
            relationship.get("description", "")
        ).strip()[:500]

        evidence = relationship.get("evidence", [])

        if not description or not isinstance(evidence, list):
            continue

        evidence = [
            str(item).strip()[:300]
            for item in evidence[:5]
            if str(item).strip()
        ]

        if not evidence:
            continue

        candidate_object_id = ObjectId(candidate_id)

        # Reconfirm the candidate still belongs to this user
        # and has not been rejected.
        candidate_record = await records_collection.find_one({
            "_id": candidate_object_id,
            "user_id": user_id,
            "verification_status": {"$ne": "rejected"},
        })

        if not candidate_record:
            continue

        # Avoid storing the same relationship twice,
        # regardless of which record is processed first.
        existing_relationship = await relationships_collection.find_one({
            "user_id": user_id,
            "$or": [
                {
                    "record_a_id": current_id,
                    "record_b_id": candidate_object_id,
                },
                {
                    "record_a_id": candidate_object_id,
                    "record_b_id": current_id,
                },
            ],
        })

        if existing_relationship:
            continue

        relationship_document = {
            "user_id": user_id,
            "record_a_id": current_id,
            "record_b_id": candidate_object_id,
            "relationship_type": relationship_type,
            "description": description,
            "evidence": evidence,
            "confidence": confidence,
            "status": "suggested",
            "created_at": datetime.now(timezone.utc),
        }

        await relationships_collection.insert_one(
            relationship_document
        )

        created_count += 1

    logger.info(
        "Created %d suggested relationships for record %s (user %s)",
        created_count,
        record_id,
        user_id
    )

    return {
        "status": "success",
        "created": created_count,
    }
