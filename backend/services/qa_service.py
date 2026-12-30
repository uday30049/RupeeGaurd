
import json
import logging
import re
from datetime import datetime
from functools import lru_cache
from typing import Any, TypedDict

from langchain.schema import HumanMessage, SystemMessage
from langgraph.graph import StateGraph, END

from backend.core import get_llm_client_with_fallback
from backend.services.retrieval_service import retrieve_records


logger = logging.getLogger(__name__)

MAX_SOURCE_CONTEXT_LENGTH = 2500
MAX_HISTORY_MESSAGES = 12

VALID_ACTION_STATUSES = {
    "open",
    "completed",
    "dismissed",
    "not_required",
    "unknown",
}


class QAState(TypedDict, total=False):
    user_id: str
    question: str
    retrieval_question: str
    history: list
    records: list
    current_date: str
    context: str
    action_summary: dict
    action_context: str
    system_prompt: str
    user_prompt: str
    answer: str
    sources: list
    knowledge_mode: str


# --------------------------------------------------
# CONVERSATION HELPERS
# --------------------------------------------------

GREETING_PATTERN = re.compile(
    r"^(?:"
    r"hi+|hii+|hiya+|heya+|hey+|hello+|"
    r"howdy|yo|sup|"
    r"good morning|good afternoon|good evening|morning"
    r")"
    r"(?:\s+(?:there|bro|dude|buddy|mate))?"
    r"[!.,\s?]*$",
    re.IGNORECASE,
)

FOLLOW_UP_STARTERS = (
    "what about",
    "how about",
    "and what",
    "and how",
    "what was its",
    "what is its",
    "what's its",
    "does it",
    "did it",
    "is it",
    "was it",
    "when was it",
    "where was it",
    "how much was it",
    "tell me more",
    "explain that",
    "why is that",
    "why was that",
    "which one",
    "that one",
    "the same one",
)


def is_greeting(question: str) -> bool:
    """Identify standalone greetings without intercepting real questions."""

    normalized = " ".join(question.lower().strip().split())
    return bool(GREETING_PATTERN.fullmatch(normalized))


def clean_history(history: list | None) -> list:
    """Keep only valid, recent conversational messages."""

    cleaned = []

    for message in (history or [])[-MAX_HISTORY_MESSAGES:]:

        if not isinstance(message, dict):
            continue

        role = message.get("role")
        content = message.get("content")

        if role not in {"user", "assistant"}:
            continue

        if not isinstance(content, str) or not content.strip():
            continue

        cleaned.append({
            "role": role,
            "content": content.strip()[:4000],
        })

    return cleaned


def get_last_user_question(history: list) -> str | None:

    for message in reversed(history):

        if message["role"] == "user":
            return message["content"]

    return None


def is_likely_follow_up(question: str) -> bool:
    """Identify short questions that depend on previous context."""

    normalized = " ".join(question.lower().split())

    if any(
        normalized.startswith(starter)
        for starter in FOLLOW_UP_STARTERS
    ):
        return True

    words = normalized.split()

    if len(words) <= 5 and any(
        word in normalized
        for word in (
            "it", "its", "that", "this", "they",
            "them", "there", "those", "these",
        )
    ):
        return True

    return False


def build_retrieval_question(
    question: str,
    history: list,
) -> str:
    """Add previous context when a question appears to be a follow-up."""

    if not history or not is_likely_follow_up(question):
        return question

    previous_question = get_last_user_question(history)

    if not previous_question:
        return question

    return (
        f"{previous_question}\n"
        f"Follow-up question: {question}"
    )


def build_conversation_context(history: list) -> str:

    if not history:
        return "No previous conversation."

    lines = []

    for message in history:

        role = (
            "USER"
            if message["role"] == "user"
            else "ASSISTANT"
        )

        lines.append(f"{role}: {message['content']}")

    return "\n".join(lines)


def build_greeting_answer(question: str) -> str:

    normalized = question.lower()

    if "morning" in normalized:
        return "Good morning! What would you like to explore today?"

    if "afternoon" in normalized:
        return "Good afternoon! What can I help you with?"

    if "evening" in normalized:
        return "Good evening! What would you like to look into?"

    return (
        "Hey! I'm here. You can ask me about your saved "
        "information or anything else. What's on your mind?"
    )


def extract_response_text(response: Any) -> str:
    """Normalize different LLM response content formats."""

    content = response.content

    if isinstance(content, list):

        content = "\n".join(
            str(item.get("text", item))
            if isinstance(item, dict)
            else str(item)
            for item in content
        )

    return str(content).strip()


# --------------------------------------------------
# LLM QUESTION CLASSIFICATION
# --------------------------------------------------

async def classify_question(
    question: str,
    history: list,
) -> str:
    """
    Decide whether a question needs general knowledge,
    personal retrieval, or both.

    Defaults to personal retrieval if classification fails.
    """

    client = get_llm_client_with_fallback()

    system_prompt = """
You classify questions for a personal knowledge assistant.

Choose exactly one category:

GENERAL:
The question can be answered using general knowledge.
It does not require the user's saved personal information.

PERSONAL:
The question requires information from the user's own
saved records, notes, documents, purchases, plans,
appointments, activities, emails or history.

MIXED:
The question requires both general knowledge and
information from the user's saved personal records.

Use the conversation history to understand follow-up questions.

Important:
- Do not classify every question containing "my" as personal.
- Ordinary educational, technical and informational questions
  should normally be GENERAL.
- Questions about what the user saved, purchased, planned
  or previously mentioned should be PERSONAL.
- Questions combining an explanation with personal details
  should be MIXED.
- When genuinely uncertain whether personal records are
  required, choose PERSONAL.
- Do not answer the question.

Return only JSON in this format:

{"category": "general"}

Allowed categories: general, personal, mixed.
"""

    user_prompt = f"""
RECENT CONVERSATION:

{build_conversation_context(history[-6:])}

CURRENT QUESTION:

{question}
"""

    try:

        response = await client.ainvoke([
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt),
        ])

        content = extract_response_text(response)

        content = re.sub(
            r"^```(?:json)?\s*|\s*```$",
            "",
            content,
            flags=re.IGNORECASE,
        ).strip()

        match = re.search(
            r"\{.*?\}",
            content,
            re.DOTALL,
        )

        if not match:
            raise ValueError("Invalid classification response.")

        result = json.loads(match.group(0))

        category = str(
            result.get("category", "")
        ).lower().strip()

        if category not in {"general", "personal", "mixed"}:
            raise ValueError("Invalid classification category.")

        logger.info("Question classified as %s.", category)

        return category

    except Exception:

        logger.warning(
            "Question classification failed. "
            "Falling back to personal retrieval.",
            exc_info=True,
        )

        return "personal"


# --------------------------------------------------
# GENERAL KNOWLEDGE ANSWERING
# --------------------------------------------------

GENERAL_SYSTEM_PROMPT = """
You are a helpful, intelligent and conversational assistant.

Answer the user's question using your general knowledge.

Guidelines:

- Answer naturally and directly.
- Explain concepts clearly when needed.
- Adapt your response to the user's question.
- You can discuss programming, technology, science,
  education, career development, everyday topics and more.
- Do not pretend to have accessed the user's saved records.
- Never invent personal details about the user.
- Be transparent when you are uncertain.
- Do not claim to know current or live information
  that you cannot verify.
- Avoid unnecessary disclaimers and robotic responses.

You are free to use your general knowledge.
"""


async def general_knowledge_answer(
    question: str,
    history: list,
) -> str:

    client = get_llm_client_with_fallback()

    user_prompt = f"""
RECENT CONVERSATION:

{build_conversation_context(history)}

CURRENT QUESTION:

{question}

Answer the question naturally and directly.
"""

    response = await client.ainvoke([
        SystemMessage(content=GENERAL_SYSTEM_PROMPT),
        HumanMessage(content=user_prompt),
    ])

    return extract_response_text(response)


# --------------------------------------------------
# ACTION STATUS HELPERS
# --------------------------------------------------

def normalize_action_status(attributes: dict) -> str:

    status = str(
        attributes.get("action_status", "unknown")
    ).strip().lower()

    if status not in VALID_ACTION_STATUSES:
        return "unknown"

    return status


def build_action_status_summary(records: list) -> dict:

    summary = {
        "open": [],
        "completed": [],
        "dismissed": [],
        "not_required": [],
        "unknown": [],
    }

    for index, record in enumerate(records, start=1):

        attributes = record.get("attributes") or {}

        if not isinstance(attributes, dict):
            attributes = {}

        action_status = normalize_action_status(attributes)

        item = {
            "reference_number": index,
            "title": record.get("title", "Saved information"),
            "type": record.get("type"),
            "event_category": attributes.get(
                "event_category",
                "general"
            ),
            "requires_action": (
                attributes.get("requires_action") is True
            ),
            "deadline": attributes.get("deadline"),
            "event_date": attributes.get("event_date"),
            "importance": attributes.get("importance", "medium"),
            "verification_status": record.get(
                "verification_status",
                "unknown"
            ),
        }

        summary[action_status].append(item)

    summary["counts"] = {
        status: len(items)
        for status, items in summary.items()
        if isinstance(items, list)
    }

    return summary


def is_direct_unresolved_question(question: str) -> bool:

    text = " ".join(question.lower().split())

    phrases = (
        "unresolved",
        "unresolved item",
        "unresolved items",
        "open action",
        "open actions",
        "pending action",
        "pending actions",
        "pending task",
        "pending tasks",
        "tasks pending",
        "what is pending",
        "what's pending",
        "what remains pending",
        "what remains unresolved",
        "what needs my attention",
        "what need my attention",
        "what requires my attention",
        "what require my attention",
        "need my attention",
        "needs my attention",
        "requires attention",
        "require attention",
    )

    return any(phrase in text for phrase in phrases)


def build_deterministic_action_answer(
    action_summary: dict,
) -> str:

    open_items = action_summary["open"]

    possible_followups = [
        item
        for item in action_summary["unknown"]
        if (
            item["requires_action"]
            and item.get("event_category") not in {
                "job_opportunity",
                "promotion",
                "newsletter",
            }
            and item.get("type") not in {
                "job_opportunity",
            }
        )
    ]

    answer_parts = []

    if open_items:

        answer_parts.append(
            "**Explicitly unresolved actions**"
        )

        for item in open_items:

            reference = item["reference_number"]
            title = item["title"]

            details = f"- **{title}** [{reference}]"

            if item.get("deadline"):
                details += f" — Deadline: {item['deadline']}."

            if item.get("verification_status") == "pending":
                details += (
                    " The extracted record is still "
                    "awaiting your verification."
                )

            answer_parts.append(details)

    else:

        answer_parts.append(
            "I couldn't find any explicitly unresolved "
            "actions in the records retrieved for this question. "
            "No retrieved record has an action status of `open`."
        )

    if possible_followups:

        answer_parts.append(
            "\n**Potential follow-ups with unknown status**"
        )

        for item in possible_followups:

            reference = item["reference_number"]
            title = item["title"]

            details = f"- **{title}** [{reference}]"

            if item.get("deadline"):
                details += (
                    f" — Recorded deadline: {item['deadline']}."
                )

            details += (
                " Its action status is unknown, so I cannot "
                "confirm whether it still needs attention."
            )

            answer_parts.append(details)

    answer_parts.append(
        "\nThis assessment covers the records retrieved "
        "for this question, not necessarily every record "
        "saved in your account."
    )

    return "\n".join(answer_parts)


# --------------------------------------------------
# SYSTEM PROMPT
# --------------------------------------------------

SYSTEM_PROMPT = """
You are an intelligent personal knowledge assistant.

You help users understand information they previously
saved through notes, documents, images, emails and other sources.

Use retrieved records and original source content as the
factual source of truth for claims about the user's personal life.

CONVERSATION CONTEXT:
- Use recent conversation history to understand follow-up questions.
- Resolve references such as "it", "that", "the same one",
  and "what about its warranty?" using the conversation.
- Conversation history helps interpret the question.
  It is NOT proof of a personal fact.
- Use saved records as the factual source of truth.
- Do not carry an old topic into a clearly unrelated new question.

ACCURACY:
- Never invent personal information or unsupported details.
- If personal information is missing, clearly say so.
- Do not treat assumptions as facts.
- Examine original source content, not only extracted attributes.
- If structured records and source content disagree,
  explain the discrepancy.

DATES:
- Use the current date supplied in the user prompt.
- Distinguish event_date from deadline.
- Past events are not upcoming events.
- A past deadline is not automatically overdue.
- Only explicitly open actions with past deadlines may
  be described as overdue.
- Do not invent missing dates.

RELATED RECORDS:
- Examine relevant records together.
- Relationship metadata indicates a reviewed connection,
  not proof that every detail is correct.
- Do not combine records merely because categories match.

VERIFICATION:
- confirmed means the user reviewed and confirmed the record.
- pending means the record awaits review.
- rejected records must never be used as factual evidence.
- Pending verification does not mean an action is incomplete.
- If a pending record describes something as implemented,
  say it is described as implemented but awaits verification.

FACTS, PLANS AND POSSIBILITIES:
- Distinguish facts from plans, possibilities and unclear information.
- Do not turn a plan into a completed event.
- Do not turn a possibility into a commitment.

IMPORTANCE:
- Prioritize high and medium importance for important-event questions.
- Avoid low-importance promotions and newsletters unless relevant.
- Include purchases and bookings when the question asks about them.
- Prioritize job_opportunity records for job-related questions.

ACTION STATUS:
Python has independently classified records into:
open, completed, dismissed, not_required and unknown.

Use the Python ACTION STATUS SUMMARY as authoritative.

- Only open records count as explicitly unresolved.
- Completed, dismissed and not_required records are not open.
- Unknown does not mean open.
- requires_action=true does not prove an action is incomplete.
- A pending verification status does not mean an action is open.
- Do not infer an open action from a past deadline.
- Optional opportunities are not commitments unless the user
  explicitly expressed an intention to pursue them.
- When no open records exist, say no explicitly unresolved
  actions were found in the retrieved records.
- Unknown records may be mentioned separately as possible
  follow-ups when useful.

UPCOMING COMMITMENTS:
- Prioritize genuine plans, commitments, appointments,
  tasks and bookings with future dates or deadlines.
- Do not list optional job alerts as commitments without
  an expressed intention to pursue them.
- Do not describe past events as upcoming.

UNCERTAIN INFORMATION:
- Examine uncertain_fields.
- Do not confidently state uncertain details.
- Explain uncertainty when it affects the answer.

AVOID REPETITION:
- Consolidate overlapping details.
- Mention each important detail once.
- Do not invent updates from related records.

CITATIONS:
- Each record has a reference_number.
- Cite factual claims with exact references: [1], [2], etc.
- Place citations immediately after supported claims.
- Cite only records that actually support the claim.
- Never invent reference numbers.
- Never expose internal database IDs or source IDs.

RESPONSE STYLE:
- Be conversational and clear.
- Use headings and bullets when useful.
- Avoid unnecessarily long explanations.
- Clearly identify missing information.
- Label suggestions as suggestions.

PRIVACY:
Never expose internal database IDs or source IDs.
"""


# --------------------------------------------------
# NODE 1: RETRIEVE RECORDS
# --------------------------------------------------

async def retrieve_records_node(state: QAState) -> dict:

    records = await retrieve_records(
        state.get("retrieval_question", state["question"]),
        user_id=state["user_id"],
        limit=12,
    )

    logger.info(
        "Retrieved %d records for user %s.",
        len(records),
        state["user_id"],
    )

    return {"records": records}


# --------------------------------------------------
# NODE 2: PREPARE CONTEXT
# --------------------------------------------------

async def prepare_context_node(state: QAState) -> dict:

    records = state.get("records", [])

    current_date = (
        datetime.now()
        .astimezone()
        .date()
        .isoformat()
    )

    context_records = []

    for index, record in enumerate(records, start=1):

        source_content = str(
            record.get("source_content", "")
        )

        if len(source_content) > MAX_SOURCE_CONTEXT_LENGTH:
            source_content = (
                source_content[:MAX_SOURCE_CONTEXT_LENGTH]
                + "\n[Source content truncated]"
            )

        attributes = record.get("attributes") or {}

        if not isinstance(attributes, dict):
            attributes = {}

        attributes = dict(attributes)

        attributes["action_status"] = normalize_action_status(
            attributes
        )

        attributes.setdefault("requires_action", False)

        context_records.append({
            "reference_number": index,
            "title": record.get("title"),
            "type": record.get("type"),
            "status": record.get("status"),
            "verification_status": record.get(
                "verification_status",
                "unknown"
            ),
            "attributes": attributes,
            "uncertain_fields": record.get(
                "uncertain_fields",
                []
            ),
            "relationships": record.get(
                "relationships",
                []
            ),
            "created_at": record.get("created_at"),
            "original_source": {
                "source_type": record.get("source_type"),
                "source_title": record.get("source_title"),
                "source_content": source_content,
            },
        })

    context = json.dumps(
        context_records,
        indent=2,
        ensure_ascii=False,
        default=str,
    )

    action_summary = build_action_status_summary(records)

    action_context = json.dumps(
        action_summary,
        indent=2,
        ensure_ascii=False,
        default=str,
    )

    conversation_context = build_conversation_context(
        state.get("history", [])
    )

    user_prompt = f"""
CURRENT DATE:

{current_date}

RECENT CONVERSATION:

{conversation_context}

CURRENT USER QUESTION:

{state['question']}

RETRIEVED PERSONAL KNOWLEDGE:

{context}

AUTHORITATIVE ACTION STATUS SUMMARY
(GENERATED BY PYTHON):

{action_context}

Review relevant records and original source content together.

Use conversation history to understand follow-up references,
but use retrieved records as the factual source of truth.

Use exact reference numbers to cite supporting information.

Clearly distinguish confirmed information from pending
information wherever relevant.

Use the current date to classify past and upcoming events.

For action-related questions, use the Python-generated
ACTION STATUS SUMMARY as the authoritative classification.

Never describe an unknown action as unresolved.

Prioritize information according to the user's question.
Do not include irrelevant low-importance records.

Avoid repeating the same detail.
"""

    system_prompt = SYSTEM_PROMPT

    if state.get("knowledge_mode") == "mixed":

        system_prompt += """

MIXED KNOWLEDGE QUESTION:

The user is asking for both general knowledge and personal
information.

You may use general knowledge to explain concepts and
provide useful context.

However, every claim about the user's personal details
must be supported by retrieved records or original source content.

If personal information is missing, explicitly say it
was not found in the retrieved records.

Do not let missing personal information prevent you from
answering the general portion of the question.

Clearly distinguish general explanations from personal facts.
"""

    return {
        "current_date": current_date,
        "context": context,
        "action_summary": action_summary,
        "action_context": action_context,
        "system_prompt": system_prompt,
        "user_prompt": user_prompt,
    }


# --------------------------------------------------
# NODE 3A: EMPTY RESPONSE
# --------------------------------------------------

async def empty_response_node(state: QAState) -> dict:

    # A mixed question can still have a useful general answer
    # even when no matching personal records were retrieved.

    if state.get("knowledge_mode") == "mixed":

        client = get_llm_client_with_fallback()

        conversation_context = build_conversation_context(
            state.get("history", [])
        )

        user_prompt = f"""
RECENT CONVERSATION:

{conversation_context}

CURRENT QUESTION:

{state['question']}

No relevant personal records were found for this question.

Answer the general-knowledge portion of the question
using your general knowledge.

If the question also asks about the user's personal
information, clearly explain that you could not find
that information in the saved records.

Do not invent or assume any personal details.

Do not leave the general portion unanswered.
"""

        response = await client.ainvoke([
            SystemMessage(content=GENERAL_SYSTEM_PROMPT),
            HumanMessage(content=user_prompt),
        ])

        return {
            "answer": extract_response_text(response)
        }

    return {
        "answer": (
            "I couldn't find relevant information in your "
            "saved records. Try asking with a different keyword "
            "or save more information about this topic."
        )
    }


# --------------------------------------------------
# NODE 3B: DETERMINISTIC ACTION ANSWER
# --------------------------------------------------

async def deterministic_action_node(state: QAState) -> dict:

    answer = build_deterministic_action_answer(
        state["action_summary"]
    )

    return {"answer": answer}


# --------------------------------------------------
# NODE 3C: LLM ANSWER
# --------------------------------------------------

async def llm_answer_node(state: QAState) -> dict:

    client = get_llm_client_with_fallback()

    response = await client.ainvoke([
        SystemMessage(content=state["system_prompt"]),
        HumanMessage(content=state["user_prompt"]),
    ])

    return {
        "answer": extract_response_text(response)
    }


# --------------------------------------------------
# NODE 4: BUILD CITED SOURCES
# --------------------------------------------------

async def build_sources_node(state: QAState) -> dict:
    """
    Return only records actually referenced in the answer.

    Reference numbers are preserved so they match citations
    in the generated answer.
    """

    records = state.get("records", [])
    answer = state.get("answer", "")

    cited_numbers = {
        int(number)
        for number in re.findall(
            r"\[(\d+)\]",
            answer,
        )
    }

    sources = []

    for index, record in enumerate(records, start=1):

        if index not in cited_numbers:
            continue

        record_id = record.get("id")

        if not record_id:
            continue

        sources.append({
            "reference_number": index,
            "record_id": record_id,
            "title": record.get(
                "title",
                "Saved information",
            ),
            "verification_status": record.get(
                "verification_status",
                "unknown",
            ),
        })

    return {"sources": sources}


# --------------------------------------------------
# ROUTING
# --------------------------------------------------

def route_after_retrieval(state: QAState) -> str:

    if state.get("records"):
        return "prepare_context"

    if state.get("knowledge_mode") == "mixed":
        return "prepare_context"

    return "empty_response"


def route_after_context_preparation(state: QAState) -> str:

    # Keep deterministic action handling for personal questions.
    # Mixed questions go through the LLM so both parts can be answered.

    if (
        state.get("knowledge_mode") != "mixed"
        and is_direct_unresolved_question(state["question"])
    ):
        return "deterministic_action"

    return "llm_answer"


# --------------------------------------------------
# GRAPH
# --------------------------------------------------

@lru_cache(maxsize=1)
def get_qa_graph():

    workflow = StateGraph(QAState)

    workflow.add_node("retrieve_records", retrieve_records_node)
    workflow.add_node("prepare_context", prepare_context_node)
    workflow.add_node("empty_response", empty_response_node)
    workflow.add_node("deterministic_action", deterministic_action_node)
    workflow.add_node("llm_answer", llm_answer_node)
    workflow.add_node("build_sources", build_sources_node)

    workflow.set_entry_point("retrieve_records")

    workflow.add_conditional_edges(
        "retrieve_records",
        route_after_retrieval,
        {
            "prepare_context": "prepare_context",
            "empty_response": "empty_response",
        },
    )

    workflow.add_conditional_edges(
        "prepare_context",
        route_after_context_preparation,
        {
            "deterministic_action": "deterministic_action",
            "llm_answer": "llm_answer",
        },
    )

    workflow.add_edge("empty_response", "build_sources")
    workflow.add_edge("deterministic_action", "build_sources")
    workflow.add_edge("llm_answer", "build_sources")
    workflow.add_edge("build_sources", END)

    return workflow.compile()


# --------------------------------------------------
# PUBLIC SERVICE FUNCTION
# --------------------------------------------------

async def answer_question(
    question: str,
    user_id: str,
    history: list | None = None,
) -> dict:

    if not question or not question.strip():
        raise ValueError("Question cannot be empty.")

    if not user_id:
        raise ValueError("User ID is required.")

    question = question.strip()
    history = clean_history(history)

    # 1. Handle standalone greetings without retrieval or LLM calls.

    if is_greeting(question):

        return {
            "answer": build_greeting_answer(question),
            "sources": [],
        }

    # 2. Let the LLM decide what kind of knowledge is needed.

    knowledge_mode = await classify_question(
        question,
        history,
    )

    logger.info(
        "Question routed to %s mode for user %s.",
        knowledge_mode,
        user_id,
    )

    # 3. General questions do not need personal record retrieval.

    if knowledge_mode == "general":

        answer = await general_knowledge_answer(
            question,
            history,
        )

        return {
            "answer": answer,
            "sources": [],
        }

    # 4. Personal and mixed questions use the existing retrieval graph.

    retrieval_question = build_retrieval_question(
        question,
        history,
    )

    graph = get_qa_graph()

    logger.info(
        "Starting QA workflow for user %s.",
        user_id,
    )

    result = await graph.ainvoke({
        "question": question,
        "retrieval_question": retrieval_question,
        "history": history,
        "user_id": user_id,
        "knowledge_mode": knowledge_mode,
    })

    logger.info(
        "QA workflow completed for user %s.",
        user_id,
    )

    return {
        "answer": str(result.get("answer", "")),
        "sources": result.get("sources", []),
    }
