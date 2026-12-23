from backend.graph.audit_state import AuditState
from backend.core import get_azure_openai_client
from langchain_core.messages import HumanMessage

def generate_email_text(anomaly: dict, tone: str, client) -> str:
    prompt = f"""
You are a consumer dispute assistant.
Draft a {tone} email disputing the charges detailed below.
Include transaction IDs, dates, amounts, merchant names, and cite relevant policy clauses.
Details:
{anomaly}
"""
    messages = [HumanMessage(content=prompt)]
    response = client.invoke(messages)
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
