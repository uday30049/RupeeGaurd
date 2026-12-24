
from typing import TypedDict, List, Dict, Any
from typing_extensions import NotRequired


class AuditState(TypedDict):
    raw_transactions: List[Dict[str, Any]]

    auditor_findings: NotRequired[List[Dict[str, Any]]]
    investigator_findings: NotRequired[List[Dict[str, Any]]]

    flagged_anomalies: List[Dict[str, Any]]
    policy_matches: List[Dict[str, Any]]

    drafted_emails: Dict[str, str]
    execution_logs: List[str]

    detected_columns: NotRequired[Dict[str, bool]]

    # LLM-generated overall audit analysis
    ai_analysis: NotRequired[Dict[str, Any]]
