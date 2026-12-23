from typing import TypedDict, List, Dict, Any

class AuditState(TypedDict):
    raw_transactions: List[Dict[str, Any]]
    flagged_anomalies: List[Dict[str, Any]]
    policy_matches: List[Dict[str, Any]]
    drafted_emails: List[Dict[str, Any]]
    execution_logs: List[str]
