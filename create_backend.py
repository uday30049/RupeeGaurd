import os

base_path = r"c:\Users\udayk\Desktop\AI\proj\backend"

files = {
    ".env.example": """AZURE_OPENAI_ENDPOINT=https://your-azure-openai-endpoint.openai.azure.com/
AZURE_OPENAI_API_KEY=your_api_key_here
AZURE_OPENAI_DEPLOYMENT_NAME=your_deployment_name
OPENAI_API_VERSION=2025-01-01-preview
""",

    "requirements.txt": """fastapi
uvicorn[standard]
pandas
pydantic
langgraph
langchain-openai
python-dotenv
""",

    os.path.join("data", "sample_statement.csv"): """TransactionID,Date,Merchant,Category,Amount,Mode,Notes
TID10001,2026-01-01,StreamFlix,Subscription,299,UPIAutoPay,Monthly streaming subscription
TID10002,2026-02-01,StreamFlix,Subscription,649,UPIAutoPay,Price hike noticed
TID10003,2026-03-15,FitnessPlus,Subscription,999,CreditCard,Fitness app post-trial renewal
TID10004,2026-04-05,QuickEats,Food,540,CreditCard,Food delivery
TID10005,2026-04-05,QuickEats,Food,540,CreditCard,Duplicate charge same day
TID10006,2026-05-10,SuperMart,Grocery,1200,CreditCard,Monthly grocery
TID10007,2026-06-12,FuelExpress,Fuel,1500,CreditCard,Fuel fill-up
TID10008,2026-07-01,BigBank,Fees,1180,CreditCard,Annual credit card fee
TID10009,2026-08-10,SuperMart,Grocery,1300,CreditCard,Monthly grocery
TID10010,2026-09-05,CloudBox,Subscription,999,CreditCard,Cloud storage renewal
TID10011,2026-09-10,MusicNow,Subscription,299,UPIAutoPay,Monthly music streaming
TID10012,2026-10-01,StreamFlix,Subscription,649,UPIAutoPay,Price hike repeated
TID10013,2026-10-15,FitnessPlus,Subscription,999,CreditCard,Fitness app renewal retention
TID10014,2026-11-05,QuickEats,Food,550,CreditCard,Food delivery different day
TID10015,2026-11-05,QuickEats,Food,540,CreditCard,Food promo discount
TID10016,2026-11-15,SuperMart,Grocery,1250,CreditCard,Monthly grocery
TID10017,2026-12-01,Basketly,Subscription,399,UPIAutoPay,Grocery delivery subscription
TID10018,2026-12-10,FuelExpress,Fuel,1550,CreditCard,Fuel fill-up
TID10019,2026-12-20,BigBank,Fees,1180,CreditCard,Late fee possible waiver
TID10020,2026-12-25,GiftBox,Gift,850,CreditCard,Gift purchase
TID10021,2026-12-28,MusicNow,Subscription,299,UPIAutoPay,Monthly music streaming
TID10022,2026-12-29,StreamFlix,Subscription,649,UPIAutoPay,Price hike final
TID10023,2026-12-30,FitnessPlus,Subscription,999,CreditCard,Fitness renewal
TID10024,2026-12-31,QuickEats,Food,540,CreditCard,Duplicate charge candidate
TID10025,2026-12-31,QuickEats,Food,540,CreditCard,Duplicate charge candidate
""",

    os.path.join("data", "indian_consumer_policies.json"): """{
  "policies": [
    {
      "id": "rbi-emandaate",
      "title": "RBI E-Mandate Rules",
      "description": "E-Mandate rules ensure consent and transparency in recurring payments via UPI AutoPay.",
      "details": "Merchants must notify customers 2 weeks before any price hike and obtain explicit consent for changes.",
      "applicable_for": ["UPI AutoPay"],
      "refund_window_days": 7
    },
    {
      "id": "cc-fee-reversal",
      "title": "Credit Card Fee Reversal Norms",
      "description": "Banks should waive annual and late fees on request after first incidence.",
      "details": "Customers can request fee waiver citing bank's goodwill policy.",
      "applicable_for": ["CreditCard"],
      "refund_window_days": 30
    },
    {
      "id": "merchant-refund",
      "title": "Standard Merchant Refund Window",
      "description": "Merchants typically offer refund windows of 5-14 days.",
      "details": "Users can request refunds or cancellations within the refund window.",
      "applicable_for": ["UPI AutoPay", "CreditCard"],
      "refund_window_days": 14
    }
  ]
}
""",

    "core.py": """import os
from langchain.chat_models import AzureChatOpenAI
from dotenv import load_dotenv

load_dotenv()

def get_azure_openai_client():
    endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
    api_key = os.getenv("AZURE_OPENAI_API_KEY")
    deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT_NAME")
    version = os.getenv("OPENAI_API_VERSION", "2025-01-01-preview")

    if not all([endpoint, api_key, deployment]):
        raise ValueError("Missing one or more Azure OpenAI environment variables")

    client = AzureChatOpenAI(
        deployment_name=deployment,
        openai_api_base=endpoint,
        openai_api_version=version,
        openai_api_key=api_key,
        model_name="gpt-4.1-mini",
        temperature=0.2,
        max_tokens=1500
    )
    return client
""",

    "models.py": """from pydantic import BaseModel
from typing import Optional, List, Dict

class AnalyzeRequestUseSample(BaseModel):
    use_sample: bool = True

class RegenerateEmailRequest(BaseModel):
    flagged_id: str
    tone: str  # \"Polite\" | \"Firm\" | \"RBI Escalation\"

class FlaggedAnomaly(BaseModel):
    id: str
    type: str
    description: str
    transaction_ids: List[str]
    amount: float
    dates: List[str]
    merchant: Optional[str] = None
    policy_citations: Optional[List[str]] = None
    draft_email: Optional[str] = None
    disputed: Optional[bool] = False

class AnalyzeResponse(BaseModel):
    total_spend: float
    potential_savings: float
    flagged_anomalies: List[FlaggedAnomaly]
    execution_logs: List[str]
    drafted_emails: Dict[str, str]
""",

    "utils.py": """import pandas as pd
import io

def parse_csv(file_bytes: bytes) -> pd.DataFrame:
    return pd.read_csv(io.BytesIO(file_bytes))
""",

    os.path.join("graph", "audit_state.py"): """from typing import TypedDict, List, Dict, Any

class AuditState(TypedDict):
    raw_transactions: List[Dict[str, Any]]
    flagged_anomalies: List[Dict[str, Any]]
    policy_matches: List[Dict[str, Any]]
    drafted_emails: List[Dict[str, Any]]
    execution_logs: List[str]
""",

    os.path.join("graph", "auditor_node.py"): """import pandas as pd
from backend.graph.audit_state import AuditState

def auditor_node(audit_state: AuditState) -> AuditState:
    audit_state['execution_logs'].append("Audit Node: Starting transaction audit.")
    df = pd.DataFrame(audit_state['raw_transactions'])

    # Detect recurring merchants
    recurring_merchants = df['Merchant'].value_counts()
    audit_state['execution_logs'].append(f"Recurring merchants: {dict(recurring_merchants)}")

    # Detect price hikes
    flagged = []
    subs = df[df['Category'] == 'Subscription']
    for merchant in subs['Merchant'].unique():
        merchant_subs = subs[subs['Merchant'] == merchant].sort_values('Date')
        amounts = merchant_subs['Amount'].tolist()
        if any(earlier < later for earlier, later in zip(amounts, amounts[1:])):
            flagged.append({
                'id': f'price_hike_{merchant}',
                'type': 'Price Hike',
                'description': f'Price hike detected for {merchant}',
                'transaction_ids': merchant_subs['TransactionID'].tolist(),
                'amount': max(amounts) - min(amounts),
                'dates': merchant_subs['Date'].tolist(),
                'merchant': merchant
            })

    # Detect forgotten post-trial renewals
    for merchant in subs['Merchant'].unique():
        merchant_subs = subs[subs['Merchant'] == merchant].sort_values('Date')
        dates = pd.to_datetime(merchant_subs['Date'])
        if len(dates) > 1:
            gaps = dates.diff().dt.days.fillna(0)
            if any(gaps > 30):
                flagged.append({
                    'id': f'post_trial_renewal_{merchant}',
                    'type': 'Post-Trial Renewal',
                    'description': f'Post-trial subscription renewal detected for {merchant}',
                    'transaction_ids': merchant_subs['TransactionID'].tolist(),
                    'amount': merchant_subs['Amount'].max(),
                    'dates': merchant_subs['Date'].tolist(),
                    'merchant': merchant
                })

    # Detect duplicate charges on same day for same merchant and amount
    duplicates = []
    for (merchant, date, amount), group in df.groupby(['Merchant','Date','Amount']):
        if len(group) > 1:
            duplicates.append({
                'id': f'duplicate_{merchant}_{date}',
                'type': 'Duplicate Charge',
                'description': f'Duplicate charges detected for {merchant} on {date}',
                'transaction_ids': group['TransactionID'].tolist(),
                'amount': amount,
                'dates': [date],
                'merchant': merchant
            })
    flagged.extend(duplicates)

    # Detect credit card fee waiver candidates
    fees = df[(df['Category'] == 'Fees') & (df['Mode'] == 'CreditCard')]
    for _, row in fees.iterrows():
        flagged.append({
            'id': f'fee_waiver_{row.TransactionID}',
            'type': 'Fee Waiver Candidate',
            'description': f'Potential fee waiver candidate for transaction {row.TransactionID}',
            'transaction_ids': [row.TransactionID],
            'amount': row.Amount,
            'dates': [row.Date],
            'merchant': row.Merchant
        })

    audit_state['flagged_anomalies'] = flagged
    audit_state['execution_logs'].append(f"Audit Node: Flagged {len(flagged)} anomalies.")
    return audit_state
""",

    os.path.join("graph", "policy_node.py"): """import json
from backend.graph.audit_state import AuditState

def policy_node(audit_state: AuditState) -> AuditState:
    audit_state['execution_logs'].append("Policy Node: Loading policies.")
    with open('backend/data/indian_consumer_policies.json', 'r', encoding='utf-8') as f:
        policies = json.load(f)['policies']

    for anomaly in audit_state['flagged_anomalies']:
        anomaly['policy_citations'] = []
        for policy in policies:
            if any(mode in policy['applicable_for'] for mode in [anomaly.get('type'), anomaly.get('merchant')]):
                anomaly['policy_citations'].append(f"{policy['title']}: {policy['details']}")

        if anomaly['type'] == 'Price Hike':
            for policy in policies:
                if policy['id'] == 'rbi-emandaate':
                    anomaly['policy_citations'].append(f"{policy['title']}: {policy['details']}")
        elif anomaly['type'] == 'Fee Waiver Candidate':
            for policy in policies:
                if policy['id'] == 'cc-fee-reversal':
                    anomaly['policy_citations'].append(f"{policy['title']}: {policy['details']}")
        elif anomaly['type'] == 'Duplicate Charge':
            for policy in policies:
                if policy['id'] == 'merchant-refund':
                    anomaly['policy_citations'].append(f"{policy['title']}: {policy['details']}")

    audit_state['policy_matches'] = audit_state['flagged_anomalies']
    audit_state['execution_logs'].append("Policy Node: Attached policy citations.")
    return audit_state
""",

    os.path.join("graph", "negotiator_node.py"): """from backend.graph.audit_state import AuditState
from backend.core import get_azure_openai_client
from langchain.schema import HumanMessage

def generate_email_text(anomaly: dict, tone: str, client) -> str:
    prompt = f\"\"\"
You are a consumer dispute assistant.
Draft a {tone} email disputing the charges detailed below.
Include transaction IDs, dates, amounts, merchant names, and cite relevant policy clauses.
Details:
{anomaly}
\"\"\"
    messages = [HumanMessage(content=prompt)]
    response = client.chat(messages)
    return response.content

def negotiator_node(audit_state: AuditState, tone: str = "Polite") -> AuditState:
    audit_state['execution_logs'].append(f"Negotiator Node: Drafting emails with tone '{tone}'.")
    client = get_azure_openai_client()
    for anomaly in audit_state['flagged_anomalies']:
        email_text = generate_email_text(anomaly, tone, client)
        anomaly['draft_email'] = email_text
    audit_state['drafted_emails'] = {a['id']: a['draft_email'] for a in audit_state['flagged_anomalies']}
    audit_state['execution_logs'].append(f"Negotiator Node: Drafted {len(audit_state['flagged_anomalies'])} emails.")
    return audit_state
""",

    os.path.join("graph", "workflow.py"): """from langgraph import StateGraph
from backend.graph.audit_state import AuditState
from backend.graph.auditor_node import auditor_node
from backend.graph.policy_node import policy_node
from backend.graph.negotiator_node import negotiator_node

class SubGuardStateGraph(StateGraph):
    def __init__(self, tone: str = "Polite"):
        super().__init__()
        self.tone = tone

    def run(self, audit_state: AuditState) -> AuditState:
        audit_state = auditor_node(audit_state)
        audit_state = policy_node(audit_state)
        audit_state = negotiator_node(audit_state, self.tone)
        return audit_state
""",

    os.path.join("api", "endpoints.py"): """from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from fastapi.responses import JSONResponse
from backend.models import AnalyzeRequestUseSample, AnalyzeResponse, RegenerateEmailRequest
from backend.graph.workflow import SubGuardStateGraph
import pandas as pd
from backend.utils import parse_csv
from backend.graph.audit_state import AuditState
from typing import Optional

router = APIRouter()

@router.post("/analyze")
async def analyze(file: Optional[UploadFile] = File(None), use_sample: Optional[bool] = Form(None)):
    if file is not None:
        contents = await file.read()
        df = parse_csv(contents)
    elif use_sample:
        df = pd.read_csv("backend/data/sample_statement.csv")
    else:
        raise HTTPException(status_code=400, detail="No valid input provided")

    audit_state: AuditState = {
        "raw_transactions": df.to_dict(orient="records"),
        "flagged_anomalies": [],
        "policy_matches": [],
        "drafted_emails": [],
        "execution_logs": []
    }

    graph = SubGuardStateGraph()
    audit_state = graph.run(audit_state)

    potential_savings = sum(item['amount'] for item in audit_state['flagged_anomalies'])
    total_spend = sum(tx['Amount'] for tx in audit_state['raw_transactions'])
    
    response = AnalyzeResponse(
        total_spend=total_spend,
        potential_savings=potential_savings,
        flagged_anomalies=audit_state['flagged_anomalies'],
        execution_logs=audit_state['execution_logs'],
        drafted_emails={item['id']: item.get('draft_email', '') for item in audit_state['flagged_anomalies']}
    graph = SubGuardStateGraph(tone=request.tone)
    audit_state = graph.run(audit_state)
    for anomaly in audit_state['flagged_anomalies']:
        if anomaly['id'] == request.flagged_id:
            return JSONResponse(content={"draft_email": anomaly['draft_email']})
    return JSONResponse(content={"error": "Flagged anomaly not found"}, status_code=404)
""",

    "main.py": """from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.api.endpoints import router
import uvicorn

app = FastAPI()

origins = ["http://localhost:3000"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

app.include_router(router, prefix="/api")

if __name__ == "__main__":
    uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=True)
"""
}

def write_files(base_path, files):
    for filepath, content in files.items():
        full_path = os.path.join(base_path, filepath)
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        with open(full_path, "w", encoding="utf-8") as f:
            f.write(content)
        print(f"Created: {full_path}")

if __name__ == "__main__":
    write_files(base_path, files)
    print("\nAll backend files created successfully!")
