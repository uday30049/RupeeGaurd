
import json
import logging
from datetime import datetime
from functools import lru_cache
from typing import Any, TypedDict

from langchain.schema import HumanMessage, SystemMessage
from langgraph.graph import StateGraph, END

from backend.core import get_llm_client_with_fallback
from backend.services.retrieval_service import retrieve_records


logger = logging.getLogger(__name__)

MAX_SOURCE_CONTEXT_LENGTH = 2500

VALID_ACTION_STATUSES = {
    "open",
    "completed",
    "dismissed",
    "not_required",
    "unknown",
}


# --------------------------------------------------
# LANGGRAPH STATE
# --------------------------------------------------

class QAState(TypedDict, total=False):
    user_id: str
    question: str
    records: list
    current_date: str
    context: str
    action_summary: dict
    action_context: str
    system_prompt: str
    user_prompt: str
    answer: str
    sources: list


# --------------------------------------------------
# ACTION STATUS HELPERS
# --------------------------------------------------

def normalize_action_status(attributes: dict) -> str:
    """Return a valid action status."""

    status = str(
        attributes.get("action_status", "unknown")
    ).strip().lower()

    if status not in VALID_ACTION_STATUSES:
        return "unknown"

    return status


def build_action_status_summary(records: list) -> dict:
    """Classify retrieved records using Python."""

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
    """Identify questions specifically asking about unresolved actions."""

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
    """Build a reliable unresolved-action answer using Python."""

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
                details += (
                    f" — Deadline: {item['deadline']}."
                )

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

Your job is to understand the question and reason across
the retrieved records and their original source content.

IMPORTANT RULES:

1. INFORMATION ACCURACY

- Use ONLY information provided in the retrieved records
  and original source content.
- Never invent personal information or unsupported details.
- If information is missing, clearly say so.
- Do not treat assumptions as facts.

2. ORIGINAL SOURCE CONTENT

- Original source content may contain important details
  that were not captured in the structured attributes.
- Examine it when answering questions.
- For email sources, use the actual email content to
  identify events, purchases, appointments, dates,
  deadlines and commitments.
- Do not assume every email is important.
- Distinguish email content from extracted record summaries.
- If the structured record and original source disagree,
  explain the discrepancy rather than silently choosing one.

3. DATE AWARENESS

You will receive the current date in the user prompt.

Use it to interpret event dates and deadlines.

- An event_date before today describes a past event.
- An event_date equal to today describes an event happening today.
- An event_date after today describes an upcoming event.
- A deadline before today may be overdue if the associated
  action is explicitly still open.
- A future deadline is an upcoming deadline.
- Do not assume that a past event is still upcoming.
- Do not assume a deadline is overdue merely because its
  date has passed.
- Distinguish event_date from deadline.
- Use explicit dates from the records whenever possible.
- Do not invent dates or infer missing dates.
- If only an email creation date is available, do not
  automatically treat it as the event date.

4. UNDERSTANDING RELATED RECORDS

- Examine all retrieved records before answering.
- Multiple records may describe different aspects of
  the same person, project, purchase or event.
- Use relationship metadata to understand why records
  are connected.
- A confirmed relationship is evidence of a reviewed
  connection, not proof that every detail in both
  records is correct.
- Do not combine records merely because their categories
  are similar.

5. VERIFICATION STATUS

Each record has a verification_status:

- confirmed: The user reviewed and confirmed the record.
- pending: The record has not yet been reviewed.
- rejected: The user rejected the record.
- unknown: Verification status is unavailable.

Rules:

- Treat confirmed information as user-reviewed.
- Treat pending information as unverified.
- Never describe pending information as confirmed.
- Pending verification does NOT mean that something
  is planned, incomplete or unimplemented.
- Do not infer implementation status from verification_status.
- If a pending record describes something as implemented,
  report that it is described as implemented but awaits
  user verification.
- Do not use rejected records as factual evidence.
- A purchase email with pending verification means the
  extracted record awaits user review. It does not
  automatically mean the purchase itself is incomplete.

6. FACTS, PLANS AND POSSIBILITIES

Pay attention to the record's status:

- fact: Information recorded as a fact.
- plan: Something the user intends to do.
- possibility: Something that may happen.
- unclear: The meaning or certainty is unclear.

Do not turn plans or possibilities into completed events.

7. EVENT CLASSIFICATION AND IMPORTANCE

Records may contain these attributes:

- event_category
- importance
- requires_action
- action_status
- event_date
- deadline

Event categories may include:
purchase, booking, job_opportunity, appointment, deadline,
commitment, security_alert, subscription, travel, task,
promotion, newsletter and general.

Importance levels:

- high
- medium
- low

Rules:

- When the user asks about important events, prioritize
  high and medium importance records.
- Do not clutter important-event summaries with low
  importance promotions and newsletters.
- Include promotions or newsletters only when the user
  explicitly asks about them or they are directly relevant.
- When the user asks about purchases, include relevant
  purchase and booking records regardless of importance.
- When the user asks about job opportunities, prioritize
  job_opportunity records.
- When the user asks about commitments or tasks, pay
  particular attention to requires_action, action_status,
  deadlines and unresolved plans.
- Do not assume requires_action=true means an action has
  not already been completed. Examine the source content.
- Do not assume requires_action=false means an event
  did not happen.

8. ACTION STATUS - AUTHORITATIVE CLASSIFICATION

Python has independently classified every retrieved record
in the ACTION STATUS SUMMARY provided in the user prompt.

Use that summary as the authoritative classification
of action status.

Possible values:

- open
- completed
- dismissed
- not_required
- unknown

OPEN:
- Explicitly unresolved or pending action.
- Include as an unresolved action when relevant.

COMPLETED:
- The relevant action has explicitly been completed.
- Do not list it as unresolved.

DISMISSED:
- The action was explicitly declined or dismissed.
- Do not list it as an active commitment.

NOT_REQUIRED:
- No meaningful action is required.
- Do not list it as unresolved.

UNKNOWN:
- The action's completion state cannot be established.
- NEVER treat unknown as open.
- Do not claim that the item remains unresolved.
- It may be mentioned separately as a possible follow-up.

CRITICAL RULES:

- The Python-generated ACTION STATUS SUMMARY takes
  precedence over your interpretation of action_status.
- Do not reclassify an unknown record as open based only
  on requires_action=true.
- Do not reclassify a pending verification record as open.
- Do not infer an open action from a past deadline.
- Do not infer that a recommendation in an email remains
  incomplete.
- Only records classified as open in the summary count
  as explicitly unresolved.
- When no records are classified as open, say that no
  explicitly unresolved actions were found in the
  retrieved records.

9. OPTIONAL OPPORTUNITIES VS COMMITMENTS

Distinguish optional opportunities from actual commitments.

Examples:

- A LinkedIn job alert is an optional opportunity.
  Do not describe it as a commitment or unresolved task.
- A job alert with no expressed intention to apply should
  normally have action_status=not_required.
- If the user explicitly intends to apply, it may be
  a plan or commitment.
- A booking confirmation is an event, not automatically
  a pending task.
- A payment explicitly described as pending is an
  unresolved action.
- A service alert recommending investigation may warrant
  attention, but if its action status is unknown, do not
  claim it remains unresolved.
- A security notification recommending a review should
  be distinguished from an explicitly uncompleted review.

10. ANSWERING ACTION-RELATED QUESTIONS

For questions such as:

- "What needs my attention?"
- "Show unresolved items."
- "What tasks are pending?"
- "What upcoming commitments do I have?"

Apply these rules:

A. UNRESOLVED ITEMS:
- Prioritize records classified as open in Python's summary.
- Do not include completed, dismissed or not_required items.
- Do not include unknown items as confirmed unresolved tasks.
- You may provide a separate section for potentially
  relevant items with unknown status when useful.

B. UPCOMING COMMITMENTS:
- Prioritize actual plans, commitments, appointments,
  tasks and bookings with future dates or deadlines.
- Do not list optional job alerts as commitments unless
  the user has expressed an intention to pursue them.
- Do not include past events as upcoming commitments.

C. NEEDS MY ATTENTION:
- Include explicitly open actions first.
- Include important security or service alerts when
  relevant, even if their action status is unknown.
- Clearly label unknown action status.
- Do not present suggestions or recommendations from
  an email as proof that the user has not acted.

D. NO OPEN ACTIONS:
- If the Python summary contains no open records, say
  that no explicitly unresolved actions were found
  in the retrieved records.
- Do not manufacture unresolved items to fill the answer.
- You may mention relevant unknown records separately.

11. UNCERTAIN INFORMATION

- Examine uncertain_fields.
- Do not confidently state details marked as uncertain.
- Explain uncertainty when it materially affects the answer.

12. AVOID REPETITION

- Combine overlapping information from multiple records.
- Mention each important detail only once.
- If multiple records describe the same feature or event,
  consolidate them into one explanation.
- Do not invent a new update just because a record is related.

13. SOURCE CITATIONS

Every retrieved record has a reference_number.

- Use these exact numbers when citing information.
- Cite factual claims using [1], [2], etc.
- Place citations immediately after the claim or paragraph
  they support.
- If a claim uses information from multiple records,
  cite all relevant records.
- Only cite records that actually support the claim.
- Never invent reference numbers.
- Never use a number that does not exist in the retrieved
  records.
- Do not expose internal database IDs or source IDs.

14. ANSWERING DIFFERENT QUESTIONS

- For project questions, combine relevant project details,
  features, technology and development updates.
- For comparison questions, compare relevant attributes.
- For history questions, use available dates to establish
  chronology.
- For email questions, summarize relevant email-derived
  information, including important dates and commitments.
- For recent updates, prioritize relevant newer records
  without ignoring older context.
- For upcoming-event questions, distinguish past, current
  and future events using the current date.
- For action-oriented questions, identify what genuinely
  requires attention rather than listing every saved record.

15. RESPONSE STYLE

- Be conversational and clear.
- Use headings or bullet points when useful.
- Avoid unnecessarily long explanations.
- Mention missing information when relevant.
- You may suggest useful next steps, but label them
  clearly as suggestions.

16. PRIVACY

Never expose internal database IDs or source IDs.
"""


# --------------------------------------------------
# LANGGRAPH NODE 1: RETRIEVE RECORDS
# --------------------------------------------------

async def retrieve_records_node(state: QAState) -> dict:
    """Retrieve relevant personal records from MongoDB."""

    question = state["question"]
    user_id = state["user_id"]

    records = await retrieve_records(
        question,
        user_id=user_id,
        limit=12
    )

    logger.info(
        "LangGraph retrieved %d records for user %s.",
        len(records),
        user_id
    )

    return {
        "records": records
    }


# --------------------------------------------------
# LANGGRAPH NODE 2: PREPARE CONTEXT
# --------------------------------------------------

async def prepare_context_node(state: QAState) -> dict:
    """Prepare retrieved records and action summaries for reasoning."""

    records = state["records"]
    question = state["question"]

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

        attributes = dict(
            record.get("attributes") or {}
        )

        attributes["action_status"] = normalize_action_status(
            attributes
        )

        attributes.setdefault(
            "requires_action",
            False
        )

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
            }
        })

    context = json.dumps(
        context_records,
        indent=2,
        ensure_ascii=False,
        default=str
    )

    action_summary = build_action_status_summary(records)

    action_context = json.dumps(
        action_summary,
        indent=2,
        ensure_ascii=False,
        default=str
    )

    user_prompt = f"""
CURRENT DATE:

{current_date}

RETRIEVED PERSONAL KNOWLEDGE:

{context}

AUTHORITATIVE ACTION STATUS SUMMARY
(GENERATED BY PYTHON):

{action_context}

USER QUESTION:

{question}

Review all relevant records and their original source
content together.

Produce one accurate, consolidated answer.

Use the exact reference numbers provided in the records
to cite the information supporting your answer.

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

    logger.info(
        "Prepared context. Action classification: %s",
        action_summary["counts"]
    )

    return {
        "current_date": current_date,
        "context": context,
        "action_summary": action_summary,
        "action_context": action_context,
        "system_prompt": SYSTEM_PROMPT,
        "user_prompt": user_prompt,
    }


# --------------------------------------------------
# LANGGRAPH NODE 3A: EMPTY RESPONSE
# --------------------------------------------------

async def empty_response_node(state: QAState) -> dict:
    """Handle questions where no relevant records were retrieved."""

    return {
        "answer": (
            "I couldn't find relevant information "
            "in your saved records. You can try asking "
            "with a different keyword or save more "
            "information about this topic."
        )
    }


# --------------------------------------------------
# LANGGRAPH NODE 3B: DETERMINISTIC ACTION ANSWER
# --------------------------------------------------

async def deterministic_action_node(state: QAState) -> dict:
    """Answer direct unresolved-action questions using Python."""

    answer = build_deterministic_action_answer(
        state["action_summary"]
    )

    logger.info(
        "LangGraph selected deterministic action response."
    )

    return {
        "answer": answer
    }


# --------------------------------------------------
# LANGGRAPH NODE 3C: LANGCHAIN LLM ANSWER
# --------------------------------------------------

async def llm_answer_node(state: QAState) -> dict:
    """Generate an answer using LangChain and the configured LLM."""

    client = get_llm_client_with_fallback()

    response = await client.ainvoke([
        SystemMessage(
            content=state["system_prompt"]
        ),
        HumanMessage(
            content=state["user_prompt"]
        )
    ])

    answer = response.content

    if isinstance(answer, list):
        answer = "\n".join(
            str(item.get("text", item))
            if isinstance(item, dict)
            else str(item)
            for item in answer
        )

    logger.info(
        "LangGraph generated an LLM response."
    )

    return {
        "answer": str(answer)
    }


# --------------------------------------------------
# LANGGRAPH NODE 4: BUILD RESPONSE SOURCES
# --------------------------------------------------

async def build_sources_node(state: QAState) -> dict:
    """Attach numbered source records to the final response."""

    records = state.get("records", [])

    sources = [
        {
            "reference_number": index,
            "record_id": record["id"],
            "title": record.get(
                "title",
                "Saved information"
            ),
            "verification_status": record.get(
                "verification_status",
                "unknown"
            )
        }
        for index, record in enumerate(records, start=1)
    ]

    return {
        "sources": sources
    }


# --------------------------------------------------
# LANGGRAPH CONDITIONAL ROUTING
# --------------------------------------------------

def route_after_retrieval(state: QAState) -> str:
    """Choose whether to prepare context or return an empty result."""

    if not state.get("records"):
        return "empty_response"

    return "prepare_context"


def route_after_context_preparation(state: QAState) -> str:
    """Choose deterministic action handling or LLM reasoning."""

    if is_direct_unresolved_question(state["question"]):
        return "deterministic_action"

    return "llm_answer"


# --------------------------------------------------
# LANGGRAPH CONSTRUCTION
# --------------------------------------------------

@lru_cache(maxsize=1)
def get_qa_graph():
    """Build and cache the compiled personal knowledge QA graph."""

    workflow = StateGraph(QAState)

    workflow.add_node(
        "retrieve_records",
        retrieve_records_node
    )

    workflow.add_node(
        "prepare_context",
        prepare_context_node
    )

    workflow.add_node(
        "empty_response",
        empty_response_node
    )

    workflow.add_node(
        "deterministic_action",
        deterministic_action_node
    )

    workflow.add_node(
        "llm_answer",
        llm_answer_node
    )

    workflow.add_node(
        "build_sources",
        build_sources_node
    )

    workflow.set_entry_point("retrieve_records")

    workflow.add_conditional_edges(
        "retrieve_records",
        route_after_retrieval,
        {
            "prepare_context": "prepare_context",
            "empty_response": "empty_response",
        }
    )

    workflow.add_conditional_edges(
        "prepare_context",
        route_after_context_preparation,
        {
            "deterministic_action": "deterministic_action",
            "llm_answer": "llm_answer",
        }
    )

    workflow.add_edge(
        "empty_response",
        "build_sources"
    )

    workflow.add_edge(
        "deterministic_action",
        "build_sources"
    )

    workflow.add_edge(
        "llm_answer",
        "build_sources"
    )

    workflow.add_edge(
        "build_sources",
        END
    )

    return workflow.compile()


# --------------------------------------------------
# PUBLIC SERVICE FUNCTION
# --------------------------------------------------

async def answer_question(
    question: str,
    user_id: str
) -> dict:
    """
    Answer a personal knowledge question using LangGraph.

    The public interface remains:
    {
        "answer": "...",
        "sources": [...]
    }
    """

    if not question or not question.strip():
        raise ValueError("Question cannot be empty.")

    if not user_id:
        raise ValueError("User ID is required.")

    graph = get_qa_graph()

    logger.info(
        "Starting LangGraph QA workflow for user %s.",
        user_id
    )

    result = await graph.ainvoke({
        "question": question.strip(),
        "user_id": user_id,
    })

    logger.info(
        "LangGraph QA workflow completed for user %s.",
        user_id
    )

    return {
        "answer": str(result.get("answer", "")),
        "sources": result.get("sources", [])
    }
