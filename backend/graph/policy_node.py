import json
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
