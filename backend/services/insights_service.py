
import json
import logging
import re
from datetime import datetime, timezone, timedelta

from bson import ObjectId

from backend.core import get_llm_client_with_fallback
from backend.database import mongodb


logger = logging.getLogger(__name__)


VALID_INSIGHT_TYPES = {
    "missing_information",
    "contradiction",
    "overdue_action",
    "upcoming_deadline",
    "follow_up",
    "pattern",
    "recommendation",
}

VALID_SEVERITIES = {
    "low",
    "medium",
    "high",
}


SENSITIVE_KEYS = {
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


def clean_data(value, depth=0):
    """
    Remove sensitive fields and limit nested data
    before sending information to the LLM.
    """

    if depth > 5:
        return "[Nested data omitted]"

    if isinstance(value, dict):
        cleaned = {}

        for key, item in value.items():
            normalized_key = str(key).lower()

            if any(
                sensitive in normalized_key
                for sensitive in SENSITIVE_KEYS
            ):
                continue

            cleaned[str(key)] = clean_data(
                item,
                depth + 1
            )

        return cleaned

    if isinstance(value, list):
        return [
            clean_data(item, depth + 1)
            for item in value[:30]
        ]

    if isinstance(value, datetime):
        return value.isoformat()

    if isinstance(value, ObjectId):
        return str(value)

    if isinstance(value, str):
        return value[:500]

    if isinstance(value, (int, float, bool)) or value is None:
        return value

    return str(value)[:200]


def parse_json_response(content):
    """Parse JSON returned by the LLM."""

    if isinstance(content, dict):
        return content

    if isinstance(content, list):
        text = "".join(
            item.get("text", "")
            for item in content
            if isinstance(item, dict)
        )
    else:
        text = str(content)

    text = text.strip()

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


def parse_datetime(value):
    """
    Convert supported date values into timezone-aware datetimes.
    """

    if isinstance(value, datetime):
        parsed = value

    elif isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(
                value.replace("Z", "+00:00")
            )
        except ValueError:
            return None

    else:
        return None

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)

    return parsed


def serialize_id(value):
    if isinstance(value, ObjectId):
        return str(value)

    return str(value) if value else None


def create_insight(
    insight_type,
    severity,
    title,
    description,
    recommendation,
    record_ids=None,
    action_ids=None,
    confidence=1.0,
    source="system",
):
    """Create a consistently structured insight."""

    return {
        "type": insight_type,
        "severity": severity,
        "title": title,
        "description": description,
        "recommendation": recommendation,
        "record_ids": record_ids or [],
        "action_ids": action_ids or [],
        "confidence": confidence,
        "source": source,
    }


async def get_insight_context(user_id: str):
    """
    Retrieve records, confirmed relationships and active actions
    belonging only to the authenticated user.

    Actions associated with rejected or missing records are excluded.
    """

    if mongodb.db is None:
        raise RuntimeError("MongoDB is not connected.")

    records_collection = mongodb.db["records"]
    relationships_collection = mongodb.db["relationships"]
    actions_collection = mongodb.db["actions"]

    records_cursor = (
        records_collection
        .find({
            "user_id": user_id,
            "verification_status": {"$ne": "rejected"},
        })
        .sort("created_at", -1)
        .limit(60)
    )

    records = await records_cursor.to_list(length=60)

    valid_record_ids = {
        record["_id"]
        for record in records
    }

    if not valid_record_ids:
        return [], [], []

    relationships_cursor = (
        relationships_collection
        .find({
            "user_id": user_id,
            "status": "confirmed",
            "record_a_id": {"$in": list(valid_record_ids)},
            "record_b_id": {"$in": list(valid_record_ids)},
        })
        .sort("created_at", -1)
        .limit(100)
    )

    actions_cursor = (
        actions_collection
        .find({
            "user_id": user_id,
            "source_record_id": {
                "$in": list(valid_record_ids)
            },
            "status": {"$in": ["suggested", "pending"]},
        })
        .sort("created_at", -1)
        .limit(100)
    )

    relationships = await relationships_cursor.to_list(
        length=100
    )

    actions = await actions_cursor.to_list(length=100)

    return records, relationships, actions


def generate_rule_based_insights(
    records,
    relationships,
    actions,
):
    """
    Generate reliable insights using explicit database fields.
    These checks do not depend on AI interpretation.
    """

    insights = []

    now = datetime.now(timezone.utc)
    upcoming_limit = now + timedelta(days=7)

    # --------------------------------------------------
    # 1. MISSING INFORMATION
    # --------------------------------------------------

    for record in records:

        uncertain_fields = record.get(
            "uncertain_fields",
            []
        )

        if not isinstance(uncertain_fields, list):
            continue

        uncertain_fields = [
            str(field).strip()
            for field in uncertain_fields
            if str(field).strip()
        ]

        if not uncertain_fields:
            continue

        record_id = serialize_id(record.get("_id"))

        title = record.get("title", "Untitled record")

        field_names = ", ".join(
            uncertain_fields[:5]
        )

        insights.append(
            create_insight(
                insight_type="missing_information",
                severity="medium",
                title=f"Information needs clarification: {title}",
                description=(
                    f"This record contains fields whose values "
                    f"could not be determined: {field_names}."
                ),
                recommendation=(
                    "Review the original information and update "
                    "the record if you can provide these details."
                ),
                record_ids=[record_id],
                confidence=1.0,
            )
        )

    # --------------------------------------------------
    # 2. CONFIRMED CONTRADICTIONS
    # --------------------------------------------------

    for relationship in relationships:

        if relationship.get("relationship_type") != "contradicts":
            continue

        record_a_id = serialize_id(
            relationship.get("record_a_id")
        )

        record_b_id = serialize_id(
            relationship.get("record_b_id")
        )

        if not record_a_id or not record_b_id:
            continue

        evidence = relationship.get("evidence", [])

        evidence_text = "; ".join(
            str(item)
            for item in evidence[:3]
        ) if isinstance(evidence, list) else ""

        insights.append(
            create_insight(
                insight_type="contradiction",
                severity="high",
                title="Two confirmed records may contradict each other",
                description=(
                    relationship.get("description")
                    or "A confirmed contradictory relationship exists."
                )
                + (
                    f" Evidence: {evidence_text}"
                    if evidence_text else ""
                ),
                recommendation=(
                    "Review both records and decide which information "
                    "is correct. Update the records if necessary."
                ),
                record_ids=[
                    record_a_id,
                    record_b_id,
                ],
                confidence=float(
                    relationship.get("confidence", 1.0)
                ),
            )
        )

    # --------------------------------------------------
    # 3. OVERDUE ACTIONS AND UPCOMING DEADLINES
    # --------------------------------------------------

    for action in actions:

        if action.get("status") != "pending":
            continue

        due_date = parse_datetime(
            action.get("due_date")
        )

        if due_date is None:
            continue

        action_id = serialize_id(action.get("_id"))

        source_record_id = serialize_id(
            action.get("source_record_id")
        )

        title = action.get("title", "Untitled action")

        if due_date < now:

            insights.append(
                create_insight(
                    insight_type="overdue_action",
                    severity="high",
                    title=f"Overdue: {title}",
                    description=(
                        f"This action was due on "
                        f"{due_date.strftime('%Y-%m-%d')} "
                        f"and is still marked as pending."
                    ),
                    recommendation=(
                        "Review this action and complete it, "
                        "or update its due date if circumstances changed."
                    ),
                    record_ids=(
                        [source_record_id]
                        if source_record_id else []
                    ),
                    action_ids=[action_id],
                    confidence=1.0,
                )
            )

        elif due_date <= upcoming_limit:

            insights.append(
                create_insight(
                    insight_type="upcoming_deadline",
                    severity="medium",
                    title=f"Upcoming deadline: {title}",
                    description=(
                        f"This action is due on "
                        f"{due_date.strftime('%Y-%m-%d')}."
                    ),
                    recommendation=(
                        "Plan time to complete this action before "
                        "its deadline."
                    ),
                    record_ids=(
                        [source_record_id]
                        if source_record_id else []
                    ),
                    action_ids=[action_id],
                    confidence=1.0,
                )
            )

    return insights


async def generate_ai_insights(
    records,
    relationships,
    actions,
):
    """
    Use the LLM to identify meaningful patterns and
    recommendations grounded in the supplied database data.
    """

    if not records:
        return []

    record_context = []

    valid_record_ids = set()

    for record in records:

        record_id = serialize_id(record.get("_id"))

        if not record_id:
            continue

        valid_record_ids.add(record_id)

        record_context.append({
            "id": record_id,
            "type": record.get("type"),
            "title": record.get("title"),
            "status": record.get("status"),
            "verification_status": record.get(
                "verification_status"
            ),
            "attributes": clean_data(
                record.get("attributes", {})
            ),
            "uncertain_fields": record.get(
                "uncertain_fields",
                []
            ),
        })

    relationship_context = []

    for relationship in relationships:

        relationship_context.append({
            "record_a_id": serialize_id(
                relationship.get("record_a_id")
            ),
            "record_b_id": serialize_id(
                relationship.get("record_b_id")
            ),
            "relationship_type": relationship.get(
                "relationship_type"
            ),
            "description": relationship.get("description"),
            "evidence": clean_data(
                relationship.get("evidence", [])
            ),
            "confidence": relationship.get("confidence"),
        })

    action_context = []

    valid_action_ids = set()

    for action in actions:

        action_id = serialize_id(action.get("_id"))

        if not action_id:
            continue

        valid_action_ids.add(action_id)

        action_context.append({
            "id": action_id,
            "title": action.get("title"),
            "description": action.get("description"),
            "action_type": action.get("action_type"),
            "due_date": clean_data(
                action.get("due_date")
            ),
            "priority": action.get("priority"),
            "status": action.get("status"),
            "source_record_id": serialize_id(
                action.get("source_record_id")
            ),
        })

    if not record_context:
        return []

    prompt = f"""
You are the Personal Insights engine of a personal
knowledge and action assistant.

Analyze the supplied records, confirmed relationships,
and active actions.

Your goal is to identify genuinely useful insights
that help the user understand their saved information
and decide what to do next.

RECORDS:
{json.dumps(record_context, ensure_ascii=False, default=str)}

CONFIRMED RELATIONSHIPS:
{json.dumps(relationship_context, ensure_ascii=False, default=str)}

ACTIVE ACTIONS:
{json.dumps(action_context, ensure_ascii=False, default=str)}

Allowed insight types:
- missing_information
- contradiction
- follow_up
- pattern
- recommendation

Rules:

1. Use only the information explicitly present in the input.
2. Never invent facts, dates, amounts, events or relationships.
3. Do not repeat simple overdue-action or upcoming-deadline checks.
4. Do not treat plans or possibilities as completed facts.
5. Suggested relationships are not confirmed relationships.
6. Do not claim that two records contradict each other unless
   the supplied information clearly supports that conclusion.
7. Identify useful connections between records when meaningful.
8. Recommendations must be specific and supported by the data.
9. Do not produce generic productivity advice.
10. Do not produce an insight merely to increase the count.
11. Return an empty array if no useful insights exist.
12. Return at most 8 insights.
13. Every insight must include the exact record IDs and/or
    action IDs that support it.
14. Confidence must be between 0 and 1.
15. Only use IDs provided in the input.

Return ONLY valid JSON in this format:

{{
    "insights": [
        {{
            "type": "pattern",
            "severity": "medium",
            "title": "Short insight title",
            "description": "Explain the insight using evidence.",
            "recommendation": "A practical next step.",
            "record_ids": ["record_id"],
            "action_ids": [],
            "confidence": 0.90
        }}
    ]
}}
"""

    client = get_llm_client_with_fallback()

    response = await client.ainvoke(prompt)

    parsed = parse_json_response(
        response.content
    )

    proposed_insights = parsed.get(
        "insights",
        []
    )

    if not isinstance(proposed_insights, list):
        raise ValueError(
            "Invalid insights response from AI."
        )

    validated_insights = []

    for item in proposed_insights[:8]:

        if not isinstance(item, dict):
            continue

        insight_type = item.get("type")

        severity = item.get("severity")

        if insight_type not in VALID_INSIGHT_TYPES:
            continue

        if severity not in VALID_SEVERITIES:
            continue

        title = str(
            item.get("title", "")
        ).strip()[:200]

        description = str(
            item.get("description", "")
        ).strip()[:1000]

        recommendation = str(
            item.get("recommendation", "")
        ).strip()[:1000]

        if not title or not description or not recommendation:
            continue

        try:
            confidence = float(
                item.get("confidence", 0)
            )
        except (TypeError, ValueError):
            continue

        if not 0.7 <= confidence <= 1:
            continue

        record_ids = item.get("record_ids", [])
        action_ids = item.get("action_ids", [])

        if not isinstance(record_ids, list):
            continue

        if not isinstance(action_ids, list):
            continue

        record_ids = [
            str(item_id)
            for item_id in record_ids
            if str(item_id) in valid_record_ids
        ]

        action_ids = [
            str(item_id)
            for item_id in action_ids
            if str(item_id) in valid_action_ids
        ]

        if not record_ids and not action_ids:
            continue

        validated_insights.append(
            create_insight(
                insight_type=insight_type,
                severity=severity,
                title=title,
                description=description,
                recommendation=recommendation,
                record_ids=record_ids,
                action_ids=action_ids,
                confidence=confidence,
                source="ai",
            )
        )

    return validated_insights


async def get_personal_insights(user_id: str):
    """
    Main entry point for generating Personal Insights.

    Combines deterministic checks with AI-generated insights.
    """

    try:
        records, relationships, actions = (
            await get_insight_context(user_id)
        )

        rule_based_insights = generate_rule_based_insights(
            records,
            relationships,
            actions,
        )

        ai_insights = []

        try:
            ai_insights = await generate_ai_insights(
                records,
                relationships,
                actions,
            )

        except Exception:
            logger.exception(
                "AI insight generation failed for user %s.",
                user_id,
            )

        all_insights = (
            rule_based_insights + ai_insights
        )

        unique_insights = []
        seen = set()

        for insight in all_insights:

            key = (
                insight["type"],
                insight["title"].lower(),
            )

            if key in seen:
                continue

            seen.add(key)
            unique_insights.append(insight)

        severity_order = {
            "high": 0,
            "medium": 1,
            "low": 2,
        }

        unique_insights.sort(
            key=lambda item: severity_order.get(
                item["severity"],
                3
            )
        )

        return {
            "status": "success",
            "count": len(unique_insights),
            "insights": unique_insights,
            "summary": {
                "records_analyzed": len(records),
                "confirmed_relationships_analyzed": len(
                    relationships
                ),
                "active_actions_analyzed": len(actions),
                "rule_based_insights": len(
                    rule_based_insights
                ),
                "ai_insights": len(ai_insights),
            },
        }

    except Exception:
        logger.exception(
            "Personal insights generation failed for user %s.",
            user_id,
        )
        raise
