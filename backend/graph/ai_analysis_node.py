
import json
import logging

from langchain.schema import HumanMessage, SystemMessage

from backend.core import get_llm_client_with_fallback
from backend.graph.audit_state import AuditState


logger = logging.getLogger(__name__)


# --------------------------------------------------
# HELPERS
# --------------------------------------------------

def compact_findings(findings, allowed_fields, limit=10):
    """
    Keep only useful fields to reduce LLM input size.
    Original findings in graph state remain untouched.
    """

    compacted = []

    for finding in findings[:limit]:

        if not isinstance(finding, dict):
            continue

        item = {}

        for field in allowed_fields:

            value = finding.get(field)

            if value is None:
                continue

            if isinstance(value, list):
                item[field] = [
                    str(x)[:300] for x in value[:5]
                ]

            elif isinstance(value, dict):
                item[field] = str(value)[:500]

            elif isinstance(value, str):
                item[field] = value[:500]

            else:
                item[field] = value

        compacted.append(item)

    return compacted


def parse_ai_json(content):
    """
    Parse JSON while tolerating Markdown fences
    and additional text outside the JSON object.
    """

    if isinstance(content, list):
        content = "".join(
            str(item) for item in content
        )

    if not isinstance(content, str):
        content = str(content)

    content = content.strip()

    # Remove Markdown code fences.
    if content.startswith("```"):

        lines = content.splitlines()

        if lines and lines[0].startswith("```"):
            lines = lines[1:]

        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]

        content = "\n".join(lines).strip()

    # First, try parsing the complete response.
    try:
        result = json.loads(content)

        if isinstance(result, dict):
            return result

    except json.JSONDecodeError:
        pass

    # Try extracting the first complete JSON object.
    decoder = json.JSONDecoder()

    start = content.find("{")

    if start == -1:
        raise ValueError(
            "AI response did not contain a JSON object."
        )

    try:
        result, _ = decoder.raw_decode(content[start:])

        if isinstance(result, dict):
            return result

    except json.JSONDecodeError as error:
        raise ValueError(
            "AI returned incomplete or malformed JSON. "
            f"Parsing failed near character {error.pos}."
        )

    raise ValueError(
        "AI response must contain a valid JSON object."
    )


def validate_ai_result(result):
    """
    Ensure all expected fields have the correct types.
    """

    expected_fields = {
        "audit_summary": str,
        "key_patterns": list,
        "risk_insights": list,
        "recommendations": list,
        "policy_observations": list,
    }

    for field, expected_type in expected_fields.items():

        value = result.get(field)

        if not isinstance(value, expected_type):
            result[field] = (
                "" if expected_type is str else []
            )

    # Limit the amount of generated content.
    result["audit_summary"] = (
        result["audit_summary"][:2000]
    )

    result["key_patterns"] = [
        str(item)[:500]
        for item in result["key_patterns"][:8]
    ]

    result["risk_insights"] = [
        item
        for item in result["risk_insights"][:10]
        if isinstance(item, dict)
    ]

    result["recommendations"] = [
        str(item)[:500]
        for item in result["recommendations"][:8]
    ]

    result["policy_observations"] = [
        str(item)[:500]
        for item in result["policy_observations"][:8]
    ]

    return result


# --------------------------------------------------
# MAIN AI ANALYSIS NODE
# --------------------------------------------------

def ai_analysis_node(audit_state: AuditState) -> AuditState:
    """
    Generate an overall AI-powered audit analysis.

    Risk scores and transaction findings remain deterministic.
    The LLM only explains findings and provides recommendations.
    """

    logger.info("AI Analysis Node started")

    try:

        # --------------------------------------------------
        # STEP 1: COLLECT EXISTING FINDINGS
        # --------------------------------------------------

        auditor_findings = audit_state.get(
            "auditor_findings", []
        ) or []

        investigator_findings = audit_state.get(
            "investigator_findings", []
        ) or []

        policy_matches = audit_state.get(
            "policy_matches", []
        ) or []

        raw_transactions = audit_state.get(
            "raw_transactions", []
        ) or []

        logger.info(
            "Preparing AI analysis: %s transactions, "
            "%s auditor findings, %s investigator findings, "
            "%s policy matches",
            len(raw_transactions),
            len(auditor_findings),
            len(investigator_findings),
            len(policy_matches),
        )

        # --------------------------------------------------
        # STEP 2: PRIORITIZE AND COMPACT FINDINGS
        # --------------------------------------------------

        sorted_investigator_findings = sorted(
            investigator_findings,
            key=lambda item: (
                item.get("risk_score", 0) or 0,
                item.get("amount", 0) or 0,
            ),
            reverse=True,
        )

        compact_auditor_findings = compact_findings(
            auditor_findings,
            [
                "case_id",
                "transaction_id",
                "transaction_ids",
                "merchant",
                "merchant_or_payee",
                "amount",
                "date",
                "dates",
                "type",
                "finding_type",
                "risk_level",
                "evidence_bullets",
                "description",
                "recommended_action",
                "policy_citations",
            ],
            limit=10,
        )

        compact_investigator_findings = compact_findings(
            sorted_investigator_findings,
            [
                "case_id",
                "transaction_id",
                "merchant_or_payee",
                "amount",
                "date",
                "risk_score",
                "risk_level",
                "evidence_bullets",
                "recommended_action",
            ],
            limit=12,
        )

        compact_policy_matches = compact_findings(
            policy_matches,
            [
                "case_id",
                "transaction_id",
                "merchant",
                "merchant_or_payee",
                "type",
                "finding_type",
                "policy_citations",
                "rbi_citation",
                "description",
            ],
            limit=10,
        )

        analysis_input = {
            "total_transactions": len(raw_transactions),

            "total_auditor_findings": len(
                auditor_findings
            ),

            "total_investigator_findings": len(
                investigator_findings
            ),

            "total_policy_matches": len(
                policy_matches
            ),

            "auditor_findings": compact_auditor_findings,

            "highest_priority_investigator_findings":
                compact_investigator_findings,

            "policy_matches": compact_policy_matches,
        }

        logger.info(
            "AI input prepared. Selected %s investigator "
            "findings, %s auditor findings and %s policy matches.",
            len(compact_investigator_findings),
            len(compact_auditor_findings),
            len(compact_policy_matches),
        )

        # --------------------------------------------------
        # STEP 3: PREPARE PROMPTS
        # --------------------------------------------------

        system_prompt = """
You are RupeeGaurd's AI financial audit analyst.

Analyze the supplied transaction audit results.

Your responsibilities:

1. Summarize the overall audit.
2. Identify recurring spending patterns.
3. Explain important suspicious transactions.
4. Highlight potential financial risks.
5. Provide practical recommendations.
6. Mention relevant policy matches when available.

IMPORTANT RULES:

- Use only the supplied audit information.
- Never invent transactions, amounts, evidence or citations.
- Do not change or recalculate risk scores.
- Do not declare transactions fraudulent without sufficient evidence.
- Failed transactions alone do not prove fraud.
- Distinguish confirmed observations from potential concerns.
- A duplicate-charge finding warrants verification; do not
  assume both transactions were successfully settled.
- A policy match does not automatically establish a violation.
- If policy matches are unavailable, explicitly say so.
- Be concise and professional.
- Focus on the most important findings.
- Do not attempt to describe every transaction.

Return ONLY a valid JSON object with these exact fields:

{
    "audit_summary": "Overall audit summary",
    "key_patterns": [
        "Identified pattern"
    ],
    "risk_insights": [
        {
            "transaction_id": "Transaction ID",
            "risk_level": "Risk level",
            "explanation": "Evidence-based explanation"
        }
    ],
    "recommendations": [
        "Recommended action"
    ],
    "policy_observations": [
        "Relevant policy observation"
    ]
}

Do not include Markdown, code fences or text outside the JSON.
"""

        user_prompt = f"""
Analyze these summarized audit results:

{json.dumps(analysis_input, indent=2, default=str)}

Return the required JSON object.

Keep the response concise:
- Maximum 5 key patterns.
- Maximum 8 risk insights.
- Maximum 5 recommendations.
- Maximum 5 policy observations.
"""

        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt),
        ]

        # --------------------------------------------------
        # STEP 4: INVOKE AZURE / GEMINI
        # --------------------------------------------------

        client = get_llm_client_with_fallback()

        logger.info("Invoking AI model for audit analysis")

        try:
            # Request JSON mode where supported.
            structured_client = client.bind(
                response_format={
                    "type": "json_object"
                }
            )

            response = structured_client.invoke(messages)

        except Exception as json_mode_error:

            logger.warning(
                "JSON response mode unavailable. "
                "Retrying with standard invocation: %s",
                json_mode_error,
            )

            response = client.invoke(messages)

        content = response.content

        # --------------------------------------------------
        # STEP 5: PARSE AND VALIDATE RESPONSE
        # --------------------------------------------------

        ai_result = parse_ai_json(content)

        ai_result = validate_ai_result(ai_result)

        # --------------------------------------------------
        # STEP 6: STORE ANALYSIS IN GRAPH STATE
        # --------------------------------------------------

        audit_state["ai_analysis"] = ai_result

        audit_state["execution_logs"].append(
            "AI Analysis Node: Generated overall audit summary "
            "and recommendations successfully."
        )

        logger.info(
            "AI Analysis Node completed successfully"
        )

    except Exception as error:

        logger.exception("AI Analysis Node failed")

        # Preserve the rest of the workflow results.
        audit_state["ai_analysis"] = {
            "audit_summary": (
                "AI-generated analysis could not be completed. "
                "Please review the deterministic audit findings."
            ),
            "key_patterns": [],
            "risk_insights": [],
            "recommendations": [
                "Review the flagged transactions manually."
            ],
            "policy_observations": [],
            "error": str(error),
        }

        audit_state["execution_logs"].append(
            f"AI Analysis Node: Failed - {str(error)}"
        )

    return audit_state
