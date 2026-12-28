
import base64
import json
import logging
from datetime import date

from langchain.schema import HumanMessage, SystemMessage

from backend.core import get_llm_client_with_fallback


logger = logging.getLogger(__name__)


async def extract_text_from_image(
    image_bytes: bytes,
    mime_type: str
) -> str:
    """
    Read text and useful information from an uploaded image
    using a vision-capable LLM.
    """

    if not image_bytes:
        raise ValueError("Image cannot be empty.")

    allowed_types = {
        "image/jpeg",
        "image/png",
        "image/webp"
    }

    if mime_type not in allowed_types:
        raise ValueError("Unsupported image format.")

    encoded_image = base64.b64encode(
        image_bytes
    ).decode("utf-8")

    image_url = (
        f"data:{mime_type};base64,{encoded_image}"
    )

    client = get_llm_client_with_fallback()

    messages = [
        SystemMessage(
            content=(
                "You are a document reading assistant. "
                "Read the uploaded image carefully. "
                "Extract all readable text and relevant details. "
                "Preserve dates, names, amounts, labels and other "
                "important information accurately. "
                "Do not invent missing information. "
                "Return the extracted text only. "
                "If the image contains no readable information, "
                "say that clearly."
            )
        ),
        HumanMessage(
            content=[
                {
                    "type": "text",
                    "text": "Read and extract the information from this image."
                },
                {
                    "type": "image_url",
                    "image_url": {
                        "url": image_url
                    }
                }
            ]
        )
    ]

    try:
        response = await client.ainvoke(messages)
        extracted_text = response.content

        if not isinstance(extracted_text, str):
            raise ValueError(
                "The vision model returned an unexpected response."
            )

        extracted_text = extracted_text.strip()

        if not extracted_text:
            raise ValueError(
                "No readable information was found in the image."
            )

        return extracted_text

    except Exception:
        logger.exception("Image text extraction failed")
        raise


async def extract_information(content: str) -> dict:
    """
    Extract structured personal information from text.

    Classifies information by:
    - Record type
    - Fact, plan, possibility or unclear status
    - Event category
    - Importance
    - Whether action is relevant
    - Action status
    - Relevant event dates and deadlines
    """

    if not content or not content.strip():
        raise ValueError("Content cannot be empty.")

    client = get_llm_client_with_fallback()

    system_prompt = """
You are an information extraction assistant
for a personal knowledge and action assistant.

Your job is to identify useful personal information
from text supplied to you.

The text may come from:
- Emails
- Notes
- Documents
- Images
- Receipts
- Booking confirmations
- Other personal information sources

Possible record types include:
- purchase
- movie
- product
- appointment
- task
- travel
- subscription
- general_note

IMPORTANT DISTINCTION:

The "type" field describes WHAT the record is.
The "event_category" field describes WHAT KIND OF EVENT it represents.

For example:
- Movie ticket purchase:
  type = "movie"
  event_category = "purchase"

- Product purchase:
  type = "product"
  event_category = "purchase"

- Movie show booking:
  type = "movie"
  event_category = "booking"

Do not use "movie" or "product" as event_category.

Every extracted item must have a status.

Allowed statuses:
- fact: Something that has already happened or is
  currently true.
- plan: Something the user has decided or intends to do.
- possibility: Something the user is considering,
  might do, or is unsure about.
- unclear: The meaning or status cannot be determined.

Event categories:

- purchase
- booking
- job_opportunity
- appointment
- deadline
- commitment
- security_alert
- subscription
- travel
- task
- promotion
- newsletter
- general

Importance levels:

- high: Important financial transactions, bookings,
  deadlines, security alerts, interviews or significant
  commitments.
- medium: Relevant job opportunities, appointments,
  subscriptions and useful updates.
- low: Promotions, newsletters and non-essential updates.

Return ONLY valid JSON in this exact structure:

{
    "type": "category",
    "title": "short descriptive title",
    "status": "fact",
    "attributes": {
        "event_category": "purchase",
        "importance": "high",
        "requires_action": false,
        "action_status": "not_required",
        "event_date": "2026-12-25",
        "deadline": null
    },
    "uncertain_fields": []
}

EXTRACTION RULES:

1. Never invent information.
2. Only extract information explicitly present in the text.
3. Do not treat plans or possibilities as completed facts.
4. If the user says they might do something, classify it
   as possibility.
5. If the user expresses a clear intention or decision,
   classify it as plan.
6. If the meaning or status is unclear, use unclear.
7. If a field is unclear, leave it out of attributes
   or use null where appropriate.
8. Put uncertain field names in uncertain_fields.
9. Use ISO date format (YYYY-MM-DD) for complete dates.
10. Use numbers for numeric values.
11. Use INR as the currency code for Indian rupees.
12. If no specific record type applies, use general_note.
13. Do not include Markdown code fences.
14. Return one primary record for the supplied content.

EVENT CLASSIFICATION RULES:

15. event_category must be one of the categories listed above.
16. importance must be high, medium or low.
17. requires_action must be a boolean.
18. event_category must describe the event, not repeat
    the record type.
19. event_date should represent the date of the actual event,
    booking, appointment, purchase or relevant occurrence.
20. deadline should represent an explicitly mentioned
    application deadline, payment deadline, due date,
    expiry date or other time-sensitive deadline.
21. Do not confuse an email's received date with the event date.
22. Do not invent event dates or deadlines from context.
23. If a date is incomplete or ambiguous, use null and
    add the relevant field to uncertain_fields.
24. Do not convert relative dates such as "tomorrow" into
    calendar dates unless the reference date is explicitly
    available in the supplied content.
25. A completed purchase or booking confirmation normally
    does not require action unless the content explicitly
    identifies a pending step.
26. A job opportunity is an optional opportunity.
    Do not assume the user intends to apply.
27. A promotional offer normally has low importance and
    does not require action.
28. A security alert should have high importance when it
    describes account access, security changes or risks.
29. Do not classify every email as important.
30. For general notes that do not describe an event,
    use event_category "general".
31. Keep all classification fields inside attributes.

ACTION CLASSIFICATION RULES:

32. Every record must have an action_status.

Allowed action_status values:

- open
- completed
- dismissed
- not_required
- unknown

33. requires_action describes whether the information
    identifies a relevant action or follow-up.

34. action_status describes what is known about the
    completion state of that action.

35. Use "open" ONLY when the supplied content explicitly
    establishes that an action is pending, incomplete,
    awaiting a response, unpaid, or otherwise not completed.

36. Use "completed" only when the supplied content explicitly
    states that the relevant action has been completed.

37. Use "dismissed" only when the user explicitly says
    they declined, cancelled or decided not to pursue
    the relevant action.

38. Use "not_required" when no meaningful action is needed.
    Examples:
    - Completed purchase with no pending step.
    - Booking confirmation with no further instructions.
    - Ordinary promotional email.
    - Informational newsletter.
    - Routine notification that requires no response.

39. Use "unknown" when an action may be relevant but its
    completion state cannot be determined from the content.

40. Do not assume an action is open simply because the
    email recommends doing something.

41. If a security notification recommends reviewing an
    unfamiliar sign-in, requires_action may be true,
    but action_status should be unknown unless the source
    explicitly establishes that the review is pending.

42. If a service alert recommends investigating a failure,
    requires_action may be true, but action_status should
    be unknown unless the source explicitly states that
    investigation or resolution is still pending.

43. A job alert is an optional opportunity, not a commitment.
    Set requires_action to false and action_status to
    "not_required" unless the user has explicitly expressed
    an intention to apply or follow up.

44. A notification recommending a balance review may have
    requires_action=true, but action_status should remain
    unknown unless the source explicitly establishes that
    the review is incomplete.

45. Do not confuse verification status with action status.
    Verification is handled separately by the application.
    A record awaiting user verification is not automatically
    an open task.

46. Do not mark a past event as completed merely because
    its event date has passed.

47. Do not mark an action as open just because its deadline
    has passed.

48. Keep action_status and requires_action inside attributes.
49. Do not add extra top-level JSON fields.
"""

    user_prompt = f"""
Extract useful information from this content:

{content}
"""

    try:
        response = await client.ainvoke([
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt)
        ])

        response_content = response.content

        if not isinstance(response_content, str):
            raise ValueError(
                "The extraction model returned an unexpected response."
            )

        result = json.loads(response_content)

        required_fields = [
            "type",
            "title",
            "status",
            "attributes",
            "uncertain_fields"
        ]

        for field in required_fields:
            if field not in result:
                raise ValueError(
                    f"Missing required field: {field}"
                )

        allowed_statuses = {
            "fact",
            "plan",
            "possibility",
            "unclear"
        }

        if result["status"] not in allowed_statuses:
            raise ValueError(
                f"Invalid extraction status: {result['status']}"
            )

        if not isinstance(result["attributes"], dict):
            raise ValueError(
                "Attributes must be a JSON object."
            )

        if not isinstance(result["uncertain_fields"], list):
            raise ValueError(
                "Uncertain fields must be a list."
            )

        if (
            not isinstance(result["type"], str)
            or not result["type"].strip()
        ):
            raise ValueError("Type must be a non-empty string.")

        if (
            not isinstance(result["title"], str)
            or not result["title"].strip()
        ):
            raise ValueError("Title must be a non-empty string.")

        attributes = result["attributes"]

        # --------------------------------------------------
        # VALIDATE EVENT CLASSIFICATION
        # --------------------------------------------------

        allowed_event_categories = {
            "purchase",
            "booking",
            "job_opportunity",
            "appointment",
            "deadline",
            "commitment",
            "security_alert",
            "subscription",
            "travel",
            "task",
            "promotion",
            "newsletter",
            "general"
        }

        allowed_importance = {
            "high",
            "medium",
            "low"
        }

        # Normalize common model confusion between record
        # types and event categories.
        event_category = attributes.get(
            "event_category",
            "general"
        )

        category_aliases = {
            "movie": "purchase",
            "product": "purchase"
        }

        event_category = category_aliases.get(
            event_category,
            event_category
        )

        importance = attributes.get(
            "importance",
            "medium"
        )

        requires_action = attributes.get(
            "requires_action",
            False
        )

        if event_category not in allowed_event_categories:
            raise ValueError(
                f"Invalid event category: {event_category}"
            )

        if importance not in allowed_importance:
            raise ValueError(
                f"Invalid importance: {importance}"
            )

        if not isinstance(requires_action, bool):
            raise ValueError(
                "requires_action must be a boolean."
            )

        attributes["event_category"] = event_category
        attributes["importance"] = importance
        attributes["requires_action"] = requires_action

        # --------------------------------------------------
        # VALIDATE ACTION STATUS
        # --------------------------------------------------

        allowed_action_statuses = {
            "open",
            "completed",
            "dismissed",
            "not_required",
            "unknown"
        }

        action_status = attributes.get(
            "action_status",
            "unknown"
        )

        if action_status not in allowed_action_statuses:
            raise ValueError(
                f"Invalid action status: {action_status}"
            )

        attributes["action_status"] = action_status

        # --------------------------------------------------
        # NORMALIZE OPTIONAL DATE FIELDS
        # --------------------------------------------------

        for date_field in ("event_date", "deadline"):

            date_value = attributes.get(date_field)

            if date_value is not None:

                if not isinstance(date_value, str):
                    raise ValueError(
                        f"{date_field} must be an ISO date string or null."
                    )

                try:
                    parsed_date = date.fromisoformat(date_value)

                    if parsed_date.isoformat() != date_value:
                        raise ValueError()

                except ValueError:
                    raise ValueError(
                        f"Invalid {date_field}: {date_value}. "
                        "Expected YYYY-MM-DD."
                    )

        logger.info(
            (
                "Information extracted: type=%s, category=%s, "
                "importance=%s, requires_action=%s, action_status=%s"
            ),
            result["type"],
            event_category,
            importance,
            requires_action,
            action_status
        )

        return result

    except Exception:
        logger.exception("Information extraction failed")
        raise
