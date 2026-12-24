
from backend.graph.audit_state import AuditState
from backend.graph.investigator import SubGuardStateGraph


# Initialize the investigation engine.
investigator = SubGuardStateGraph()


def investigator_node(audit_state: AuditState) -> AuditState:

    audit_state["execution_logs"].append(
        "Investigator Node: Starting transaction investigation."
    )

    # Run deterministic investigation.
    audit_state = investigator.run(audit_state)

    investigator_findings = audit_state.get(
        "investigator_findings",
        []
    )

    audit_state["execution_logs"].append(
        f"Investigator Node: Identified "
        f"{len(investigator_findings)} suspicious transactions."
    )

    # Combine auditor and investigator findings.
    auditor_findings = audit_state.get(
        "auditor_findings",
        []
    )

    combined_findings = (
        auditor_findings + investigator_findings
    )

    audit_state["flagged_anomalies"] = combined_findings

    return audit_state
