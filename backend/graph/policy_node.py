
import json
from pathlib import Path

from backend.graph.audit_state import AuditState


def policy_node(audit_state: AuditState) -> AuditState:

    audit_state["execution_logs"].append(
        "Policy Node: Loading policies."
    )

    # Resolve the policy file relative to the backend directory.
    policy_path = (
        Path(__file__).resolve().parents[1]
        / "data"
        / "indian_consumer_policies.json"
    )

    with open(policy_path, "r", encoding="utf-8") as f:
        policies = json.load(f)["policies"]

    flagged_anomalies = audit_state.get("flagged_anomalies", [])

    for anomaly in flagged_anomalies:

        anomaly["policy_citations"] = []

        anomaly_type = anomaly.get("type")
        merchant = anomaly.get("merchant")

        # Match policies using auditor finding fields.
        if anomaly_type:
            for policy in policies:

                applicable_for = policy.get("applicable_for", [])

                if (
                    anomaly_type in applicable_for
                    or (merchant and merchant in applicable_for)
                ):
                    citation = (
                        f"{policy['title']}: {policy['details']}"
                    )

                    if citation not in anomaly["policy_citations"]:
                        anomaly["policy_citations"].append(citation)

            # Specific policy mappings for auditor findings.
            specific_policy_ids = {
                "Price Hike": "rbi-emandaate",
                "Fee Waiver Candidate": "cc-fee-reversal",
                "Duplicate Charge": "merchant-refund",
            }

            specific_policy_id = specific_policy_ids.get(anomaly_type)

            if specific_policy_id:
                for policy in policies:
                    if policy.get("id") == specific_policy_id:

                        citation = (
                            f"{policy['title']}: {policy['details']}"
                        )

                        if citation not in anomaly["policy_citations"]:
                            anomaly["policy_citations"].append(citation)

        else:
            # Investigator findings do not yet have a mapped
            # policy category, so avoid attaching unrelated policies.
            anomaly["policy_citations"] = []

    audit_state["policy_matches"] = flagged_anomalies

    audit_state["execution_logs"].append(
        f"Policy Node: Processed {len(flagged_anomalies)} findings."
    )

    return audit_state
