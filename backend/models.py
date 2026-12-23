from pydantic import BaseModel
from typing import Optional, List, Dict

class AnalyzeRequestUseSample(BaseModel):
    use_sample: bool = True


class CaseChatRequest(BaseModel):
    case_id: str
    question: str
    case_context: dict

class CaseDecisionRequest(BaseModel):
    case_id: str
    decision: str  # "BLOCK_PAYEE" | "STEP_UP_OTP" | "CLEAR_SAFE"
    notes: str

class CaseDecisionRequest(BaseModel):
    case_id: str
    decision: str  # "APPROVE_ESCALATION" | "DISMISS_FALSE_POSITIVE"
    notes: str

from typing import List, Optional

class FlaggedAnomaly(BaseModel):
    case_id: str
    transaction_id: str
    merchant_or_payee: Optional[str] = None
    amount: float
    date: str
    risk_score: int
    risk_level: str
    evidence_bullets: Optional[List[str]] = []
    tools_invoked: Optional[List[str]] = []
    rbi_citation: Optional[str] = None
    recommended_action: Optional[str] = None
    draft_notice: Optional[str] = None

class AnalyzeResponse(BaseModel):
    total_spend: float
    potential_savings: float
    flagged_anomalies: List[FlaggedAnomaly]
    execution_logs: List[str]
    drafted_emails: Dict[str, str]
