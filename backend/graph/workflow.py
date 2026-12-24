
from langgraph.graph import StateGraph, START, END

from backend.graph.audit_state import AuditState
from backend.graph.auditor_node import auditor_node
from backend.graph.investigator_node import investigator_node
from backend.graph.policy_node import policy_node
from backend.graph.ai_analysis_node import ai_analysis_node


class SubGuardStateGraph:

    def __init__(self):
        self.graph = self._build_graph()

    def _build_graph(self):
        builder = StateGraph(AuditState)

        builder.add_node("auditor", auditor_node)
        builder.add_node("investigator", investigator_node)
        builder.add_node("policy", policy_node)
        builder.add_node("ai_analysis", ai_analysis_node)

        builder.add_edge(START, "auditor")
        builder.add_edge("auditor", "investigator")
        builder.add_edge("investigator", "policy")
        builder.add_edge("policy", "ai_analysis")
        builder.add_edge("ai_analysis", END)

        return builder.compile()

    def run(self, audit_state: AuditState) -> AuditState:
        return self.graph.invoke(audit_state)
