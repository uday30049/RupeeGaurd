
import logging
import re
from datetime import datetime, date
from difflib import get_close_matches

from bson import ObjectId

from backend.database import mongodb


logger = logging.getLogger(__name__)

# Keep the threshold flexible. A single useful match in the
# title, attributes, type, or original source can be sufficient.
MIN_RELEVANCE_SCORE = 2
MIN_RELATED_RELEVANCE_SCORE = 2

STOP_WORDS = {
    "a", "an", "the", "is", "was", "were", "are", "am",
    "i", "me", "my", "mine", "you", "your", "we", "our",
    "what", "when", "where", "why", "how", "who",
    "do", "does", "did", "have", "has", "had",
    "can", "could", "would", "should",
    "tell", "show", "find", "get", "give", "list",
    "about", "for", "from", "to", "of", "in", "on",
    "with", "and", "or", "but", "it", "its",
    "please", "anything", "there", "their",
    "information", "saved", "remember", "remembered",
    "am", "are", "been", "being", "me", "mine",
}

# Normalize common variations into a shared concept.
TOKEN_NORMALIZATION = {
    # Purchases
    "purchase": "purchase",
    "purchases": "purchase",
    "purchased": "purchase",
    "purchasing": "purchase",
    "buy": "purchase",
    "buys": "purchase",
    "bought": "purchase",
    "buying": "purchase",
    "shopping": "purchase",

    # Movies
    "movie": "movie",
    "movies": "movie",
    "film": "movie",
    "films": "movie",

    # Plans
    "plan": "plan",
    "plans": "plan",
    "planned": "plan",
    "planning": "plan",

    # Appointments
    "appointment": "appointment",
    "appointments": "appointment",
    "meeting": "appointment",
    "meetings": "appointment",
    "visit": "appointment",
    "visits": "appointment",

    # Tasks
    "task": "task",
    "tasks": "task",
    "reminder": "task",
    "reminders": "task",
    "todo": "task",
    "todos": "task",

    # Deadlines
    "deadline": "deadline",
    "deadlines": "deadline",
    "due": "deadline",
    "expiry": "deadline",
    "expiration": "deadline",
    "expired": "deadline",

    # Other common variations
    "computer": "computer",
    "computers": "computer",
    "laptop": "computer",
    "laptops": "computer",
    "notebook": "computer",
    "notebooks": "computer",

    "warranties": "warranty",
    "warranty": "warranty",
    "guarantee": "warranty",
    "guarantees": "warranty",

    "prices": "price",
    "price": "price",
    "costs": "price",
    "cost": "price",
    "amounts": "price",
    "amount": "price",
}

SYNONYMS = {
    "computer": ["laptop", "notebook"],
    "purchase": ["buy", "bought", "shopping"],
    "warranty": ["guarantee", "coverage"],
    "deadline": ["due", "expiry", "expiration"],
    "movie": ["film"],
    "appointment": ["meeting", "visit"],
    "price": ["cost", "amount"],
    "task": ["reminder", "todo"],
}

BROAD_QUERY_PHRASES = (
    "what have i saved",
    "what information have i saved",
    "what information is saved",
    "what information do i have",
    "what information is stored",
    "what have i stored",
    "show my information",
    "show everything",
    "list everything",
    "what do you remember",
    "what do i have saved",
    "what is saved",
    "what's saved",
    "what have you saved",
    "show my saved information",
    "list my saved information",
)

EMAIL_QUERY_TERMS = {
    "email", "emails", "mail", "mails",
    "inbox", "gmail", "message", "messages",
}

PURCHASE_CATEGORIES = {
    "purchase",
    "booking",
}

IMPORTANT_EVENT_CATEGORIES = {
    "purchase",
    "booking",
    "appointment",
    "deadline",
    "commitment",
    "security_alert",
    "travel",
    "task",
    "job_opportunity",
}

ACTION_CATEGORIES = {
    "deadline",
    "commitment",
    "task",
    "appointment",
    "security_alert",
    "job_opportunity",
}


def normalize_token(token: str) -> str:
    """
    Normalize common word variations and tolerate small typos.
    """

    token = token.lower().strip()

    if token in TOKEN_NORMALIZATION:
        return TOKEN_NORMALIZATION[token]

    # Only use fuzzy matching for sufficiently long words.
    # This avoids matching short, ambiguous words incorrectly.
    if len(token) >= 6:

        close_matches = get_close_matches(
            token,
            TOKEN_NORMALIZATION.keys(),
            n=1,
            cutoff=0.82,
        )

        if close_matches:
            return TOKEN_NORMALIZATION[close_matches[0]]

    return token


def tokenize(text: str) -> set:

    words = re.findall(
        r"[a-zA-Z0-9]+",
        str(text).lower(),
    )

    return {
        normalized
        for word in words
        if len(word) > 1
        and word not in STOP_WORDS
        for normalized in [normalize_token(word)]
    }


def expand_query_tokens(tokens: set) -> set:

    expanded = set(tokens)

    for token in tokens:
        expanded.update(SYNONYMS.get(token, []))

    return expanded


def flatten_value(value) -> str:

    if value is None:
        return ""

    if isinstance(value, dict):
        return " ".join(
            f"{key} {flatten_value(item)}"
            for key, item in value.items()
        )

    if isinstance(value, (list, tuple)):
        return " ".join(
            flatten_value(item)
            for item in value
        )

    return str(value)


def get_record_text(record: dict) -> dict:

    title = str(record.get("title", ""))
    record_type = str(record.get("type", ""))

    attributes = flatten_value(
        record.get("attributes", {})
    )

    full_text = " ".join([
        title,
        record_type,
        attributes,
        str(record.get("status", "")),
    ])

    return {
        "title": tokenize(title),
        "type": tokenize(record_type),
        "attributes": tokenize(attributes),
        "all": tokenize(full_text),
        "full_text": full_text.lower(),
    }


def detect_query_intent(query: str) -> dict:

    text = query.lower()

    intent = {
        "important_events": False,
        "purchases": False,
        "upcoming": False,
        "deadlines": False,
        "actions": False,
        "email": False,
        "movies": False,
        "planned": False,
    }

    if any(term in text for term in (
        "important event",
        "important purchase",
        "important thing",
        "key event",
        "major event",
        "events and purchases",
    )):
        intent["important_events"] = True

    if any(term in text for term in (
        "purchase", "purchases", "purchased",
        "purchasd", "bought", "buy", "buying",
        "shopping", "transaction", "booking",
        "bookings",
    )):
        intent["purchases"] = True

    if any(term in text for term in (
        "plan", "plans", "planned", "planning",
        "intend", "intending", "considering",
        "thinking of",
    )):
        intent["planned"] = True

    if any(term in text for term in (
        "upcoming", "coming up", "future",
        "next", "soon", "upcoming event",
        "upcoming commitment",
    )):
        intent["upcoming"] = True

    if any(term in text for term in (
        "deadline", "deadlines", "due date",
        "expiry", "expiration", "overdue",
    )):
        intent["deadlines"] = True

    if any(term in text for term in (
        "commitment", "commitments",
        "require my attention", "requires attention",
        "need my attention", "action", "actions",
        "follow up", "follow-up", "pending task",
        "unresolved", "to do", "todo",
    )):
        intent["actions"] = True

    if any(term in text for term in (
        "movie", "movies", "film", "films",
    )):
        intent["movies"] = True

    if tokenize(query) & EMAIL_QUERY_TERMS:
        intent["email"] = True

    return intent


def parse_record_date(value):

    if not value:
        return None

    if isinstance(value, datetime):
        return value.date()

    if isinstance(value, date):
        return value

    if isinstance(value, str):
        try:
            return date.fromisoformat(value[:10])
        except (ValueError, TypeError):
            return None

    return None


def calculate_intent_boost(
    record: dict,
    intent: dict,
    current_date: date,
) -> int:

    attributes = record.get("attributes", {})

    if not isinstance(attributes, dict):
        attributes = {}

    category = str(
        attributes.get("event_category", "general")
    ).lower()

    importance = str(
        attributes.get("importance", "medium")
    ).lower()

    requires_action = (
        attributes.get("requires_action") is True
    )

    event_date = parse_record_date(
        attributes.get("event_date")
    )

    deadline = parse_record_date(
        attributes.get("deadline")
    )

    record_status = str(
        record.get("status", "")
    ).lower()

    verification_status = str(
        record.get("verification_status", "unknown")
    ).lower()

    if verification_status == "rejected":
        return -1000

    boost = 0

    if intent["important_events"]:

        if importance == "high":
            boost += 12
        elif importance == "medium":
            boost += 6
        elif importance == "low":
            boost -= 8

        if category in IMPORTANT_EVENT_CATEGORIES:
            boost += 8

        if category in {"promotion", "newsletter"}:
            boost -= 20

    if intent["purchases"]:

        if category in PURCHASE_CATEGORIES:
            boost += 18

        if category == "promotion":
            boost -= 8

    if intent["planned"]:

        if record_status in {"plan", "planned", "possibility"}:
            boost += 12

        if record_status in {"completed", "dismissed"}:
            boost -= 5

        # Purchase plans are more relevant when the user
        # explicitly asks about purchases they are planning.
        if (
            intent["purchases"]
            and category in PURCHASE_CATEGORIES
            and record_status in {"plan", "planned", "possibility"}
        ):
            boost += 8

    if intent["movies"]:

        record_type = str(
            record.get("type", "")
        ).lower()

        if record_type in {"movie", "film"}:
            boost += 12

        if category in {"movie", "film"}:
            boost += 12

    if intent["upcoming"]:

        if event_date:
            if event_date > current_date:
                boost += 16
            elif event_date == current_date:
                boost += 12
            else:
                boost -= 8

        if deadline:
            if deadline > current_date:
                boost += 18
            elif deadline == current_date:
                boost += 14
            elif requires_action:
                boost += 8

        if requires_action:
            boost += 8

        if record_status in {"plan", "possibility"}:
            boost += 4

    if intent["deadlines"]:

        if deadline:
            boost += 14

            if deadline > current_date:
                boost += 10
            elif deadline == current_date:
                boost += 12
            elif requires_action:
                boost += 10

        if category == "deadline":
            boost += 10

        if requires_action:
            boost += 5

    if intent["actions"]:

        if requires_action:
            boost += 16

        if category in ACTION_CATEGORIES:
            boost += 8

        if importance == "high":
            boost += 6

        if deadline and deadline >= current_date:
            boost += 8

        if event_date and event_date >= current_date:
            boost += 5

        if category in {"promotion", "newsletter"}:
            boost -= 12

    return boost


def calculate_relevance(
    query_tokens: set,
    record: dict,
    query_phrase: str,
    intent: dict = None,
) -> int:

    searchable = get_record_text(record)

    score = 0
    lexical_score = 0

    for token in query_tokens:

        if token in searchable["title"]:
            score += 5
            lexical_score += 5

        if token in searchable["attributes"]:
            score += 3
            lexical_score += 3

        if token in searchable["type"]:
            score += 2
            lexical_score += 2

        elif token in searchable["all"]:
            score += 1
            lexical_score += 1

    source_content = str(
        record.get("source_content", "")
    )

    source_title = str(
        record.get("source_title", "")
    )

    source_tokens = tokenize(
        source_content + " " + source_title
    )

    for token in query_tokens:

        if token in source_tokens:
            score += 2
            lexical_score += 2

    normalized_phrase = " ".join(
        query_phrase.lower().split()
    )

    if (
        len(normalized_phrase) > 3
        and normalized_phrase in searchable["full_text"]
    ):
        score += 5
        lexical_score += 5

    if (
        normalized_phrase
        and normalized_phrase in source_content.lower()
    ):
        score += 5
        lexical_score += 5

    if intent is None:
        intent = detect_query_intent(query_phrase)

    # Intent-based retrieval is allowed when the record
    # actually belongs to the requested category.
    # This helps retrieve purchases even when the title
    # doesn't literally contain the word "purchase".
    attributes = record.get("attributes", {})

    if not isinstance(attributes, dict):
        attributes = {}

    category = str(
        attributes.get("event_category", "general")
    ).lower()

    record_type = str(
        record.get("type", "")
    ).lower()

    category_match = False

    if (
        intent["purchases"]
        and category in PURCHASE_CATEGORIES
    ):
        category_match = True

    if (
        intent["movies"]
        and (
            record_type in {"movie", "film"}
            or category in {"movie", "film"}
        )
    ):
        category_match = True

    # Do not allow an arbitrary intent boost to make an
    # unrelated record relevant.
    if lexical_score == 0 and not category_match:
        return 0

    current_date = datetime.now().astimezone().date()

    score += calculate_intent_boost(
        record,
        intent,
        current_date,
    )

    # A category match is independently useful evidence.
    if category_match and lexical_score == 0:
        score += 3

    return score


def serialize_record(record: dict) -> dict:

    record["id"] = str(record.pop("_id"))

    if record.get("source_id"):
        record["source_id"] = str(
            record["source_id"]
        )

    created_at = record.get("created_at")

    if isinstance(created_at, datetime):
        record["created_at"] = created_at.isoformat()

    return record


async def attach_source_content(
    records: list,
    user_id: str,
) -> None:

    if not records:
        return

    sources_collection = mongodb.db["sources"]

    source_ids = set()

    for record in records:

        source_id = record.get("source_id")

        if not source_id:
            continue

        source_ids.add(str(source_id))

        try:
            source_ids.add(ObjectId(str(source_id)))
        except Exception:
            pass

    if not source_ids:
        return

    cursor = sources_collection.find({
        "_id": {"$in": list(source_ids)},
        "user_id": user_id,
    })

    sources = await cursor.to_list(
        length=len(source_ids)
    )

    source_map = {
        str(source["_id"]): source
        for source in sources
    }

    for record in records:

        source_id = record.get("source_id")
        source = source_map.get(str(source_id))

        if not source:
            record["source_type"] = None
            record["source_title"] = None
            record["source_content"] = ""
            continue

        record["source_type"] = source.get("type")
        record["source_title"] = source.get("title")
        record["source_content"] = str(
            source.get("content", "")
        )

    logger.info(
        "Attached original source content to %d records.",
        sum(bool(r.get("source_content")) for r in records),
    )


async def retrieve_related_records(
    seed_records: list,
    limit: int,
    user_id: str,
) -> list:

    if not seed_records:
        return []

    records_collection = mongodb.db["records"]
    relationships_collection = mongodb.db["relationships"]

    seed_ids = [
        record["_id"]
        for record in seed_records
    ]

    relationship_limit = min(limit * 5, 100)

    relationship_cursor = relationships_collection.find({
        "$and": [
            {
                "$or": [
                    {"record_a_id": {"$in": seed_ids}},
                    {"record_b_id": {"$in": seed_ids}},
                ]
            },
            {
                "status": "confirmed",
                "user_id": user_id,
            },
        ]
    }).limit(relationship_limit)

    relationships = await relationship_cursor.to_list(
        length=relationship_limit
    )

    if not relationships:
        return []

    related_ids = set()
    relationship_metadata = {}

    for relationship in relationships:

        record_a_id = relationship.get("record_a_id")
        record_b_id = relationship.get("record_b_id")

        if not isinstance(record_a_id, ObjectId):
            continue

        if not isinstance(record_b_id, ObjectId):
            continue

        if record_a_id in seed_ids:
            seed_id = record_a_id
            related_id = record_b_id

        elif record_b_id in seed_ids:
            seed_id = record_b_id
            related_id = record_a_id

        else:
            continue

        related_ids.add(related_id)

        metadata = {
            "related_record_id": str(related_id),
            "relationship_type": relationship.get(
                "relationship_type"
            ),
            "description": relationship.get("description"),
            "evidence": relationship.get("evidence"),
            "confidence": relationship.get("confidence"),
            "status": relationship.get("status"),
        }

        relationship_metadata.setdefault(
            str(seed_id), []
        ).append(metadata)

        reverse_metadata = {
            **metadata,
            "related_record_id": str(seed_id),
        }

        relationship_metadata.setdefault(
            str(related_id), []
        ).append(reverse_metadata)

    if not related_ids:
        return []

    for record in seed_records:
        record["relationships"] = relationship_metadata.get(
            str(record["_id"]),
            [],
        )

    related_cursor = records_collection.find({
        "_id": {"$in": list(related_ids)},
        "user_id": user_id,
        "verification_status": {"$ne": "rejected"},
    })

    related_records = await related_cursor.to_list(
        length=relationship_limit
    )

    for record in related_records:
        record["relationships"] = relationship_metadata.get(
            str(record["_id"]),
            [],
        )

    await attach_source_content(
        related_records,
        user_id,
    )

    logger.info(
        "Found %d related records from %d confirmed relationships.",
        len(related_records),
        len(relationships),
    )

    return related_records


async def retrieve_records(
    query: str,
    user_id: str,
    limit: int = 10,
) -> list:
    """
    Retrieve relevant personal records belonging to one user.

    Supports flexible natural-language matching while keeping
    unrelated records and rejected records out of results.
    """

    if mongodb.db is None:
        raise RuntimeError("MongoDB is not connected.")

    if not user_id:
        raise ValueError(
            "User ID is required for record retrieval."
        )

    if not query or not query.strip():
        raise ValueError("Search query cannot be empty.")

    if limit < 1 or limit > 100:
        raise ValueError("Limit must be between 1 and 100.")

    collection = mongodb.db["records"]

    try:

        normalized_query = " ".join(
            query.lower().split()
        )

        original_tokens = tokenize(query)

        is_broad_query = (
            any(
                phrase in normalized_query
                for phrase in BROAD_QUERY_PHRASES
            )
            or (
                not original_tokens
                and any(
                    word in normalized_query
                    for word in (
                        "information",
                        "saved",
                        "remember",
                        "stored",
                    )
                )
            )
        )

        base_filter = {
            "user_id": user_id,
            "verification_status": {"$ne": "rejected"},
        }

        # Broad inventory questions intentionally return a
        # representative set of recent records.
        if is_broad_query:

            cursor = collection.find(
                base_filter
            ).sort(
                "created_at", -1
            ).limit(limit)

            records = await cursor.to_list(
                length=limit
            )

            await attach_source_content(
                records,
                user_id,
            )

            logger.info(
                "Broad inventory query returned %d records "
                "for user %s.",
                len(records),
                user_id,
            )

            return [
                serialize_record(record)
                for record in records
            ]

        if not original_tokens:
            logger.info(
                "Query had no searchable tokens: %s",
                query,
            )
            return []

        expanded_tokens = expand_query_tokens(
            original_tokens
        )

        search_string = " ".join(
            sorted(expanded_tokens)
        )

        intent = detect_query_intent(query)

        candidate_records = {}

        # MongoDB text search provides an initial candidate set.
        try:

            await collection.create_index(
                [
                    ("title", "text"),
                    ("type", "text"),
                    ("attributes", "text"),
                ],
                name="record_text_search",
            )

            cursor = collection.find(
                {
                    **base_filter,
                    "$text": {"$search": search_string},
                },
                {
                    "score": {"$meta": "textScore"}
                },
            ).sort(
                [
                    ("score", {"$meta": "textScore"}),
                    ("created_at", -1),
                ]
            ).limit(100)

            text_records = await cursor.to_list(
                length=100
            )

            for record in text_records:
                candidate_records[str(record["_id"])] = record

        except Exception:

            logger.warning(
                "MongoDB text search unavailable. "
                "Using record scanning instead.",
                exc_info=True,
            )

        # Also inspect recent records so that source-content
        # matches and normalized word variations are considered.
        recent_cursor = collection.find(
            base_filter
        ).sort(
            "created_at", -1
        ).limit(500)

        recent_records = await recent_cursor.to_list(
            length=500
        )

        for record in recent_records:
            candidate_records[str(record["_id"])] = record

        candidates = list(candidate_records.values())

        await attach_source_content(
            candidates,
            user_id,
        )

        scored_records = []

        for record in candidates:

            record.pop("score", None)

            relevance = calculate_relevance(
                expanded_tokens,
                record,
                query,
                intent,
            )

            if relevance >= MIN_RELEVANCE_SCORE:
                scored_records.append((
                    relevance,
                    record,
                ))

        scored_records.sort(
            key=lambda item: (
                item[0],
                str(item[1].get("created_at") or ""),
            ),
            reverse=True,
        )

        if not scored_records:

            logger.info(
                "No relevant records found. "
                "Query: %s | Tokens: %s | Candidates: %d",
                query,
                sorted(expanded_tokens),
                len(candidate_records),
            )

            return []

        # Only the strongest relevant records can seed relationships.
        seed_count = min(5, limit)

        seed_records = [
            record
            for _, record in scored_records[:seed_count]
        ]

        related_records = await retrieve_related_records(
            seed_records,
            limit,
            user_id,
        )

        related_scored = []

        for record in related_records:

            relevance = calculate_relevance(
                expanded_tokens,
                record,
                query,
                intent,
            )

            if relevance >= MIN_RELATED_RELEVANCE_SCORE:
                related_scored.append((
                    relevance,
                    record,
                ))

        related_scored.sort(
            key=lambda item: item[0],
            reverse=True,
        )

        results = []
        included_ids = set()

        for record in seed_records:

            record_id = str(record["_id"])

            if record_id in included_ids:
                continue

            included_ids.add(record_id)
            results.append(record)

        related_limit = min(
            3,
            max(0, limit // 4),
        )

        related_added = 0

        for _, record in related_scored:

            if related_added >= related_limit:
                break

            record_id = str(record["_id"])

            if record_id in included_ids:
                continue

            included_ids.add(record_id)
            results.append(record)
            related_added += 1

        for _, record in scored_records[seed_count:]:

            if len(results) >= limit:
                break

            record_id = str(record["_id"])

            if record_id in included_ids:
                continue

            included_ids.add(record_id)
            results.append(record)

        for record in results:

            if "relationships" not in record:
                record["relationships"] = []

        final_results = [
            serialize_record(record)
            for record in results[:limit]
        ]

        logger.info(
            "Retrieved %d relevant records from %d candidates "
            "for user %s | Query: %s | Tokens: %s | Intent: %s",
            len(final_results),
            len(candidate_records),
            user_id,
            query,
            sorted(expanded_tokens),
            intent,
        )

        return final_results

    except Exception:

        logger.exception(
            "Record retrieval failed for user %s, query: %s",
            user_id,
            query,
        )

        raise
