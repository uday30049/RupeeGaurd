from langgraph.graph import StateGraph, START, END
from backend.graph.audit_state import AuditState
from backend.graph.auditor_node import auditor_node
from backend.graph.policy_node import policy_node
from backend.graph.negotiator_node import negotiator_node


class SubGuardStateGraph:
    def __init__(self, tone: str = "Polite"):
        self.tone = tone
        self.graph = self._build_graph()

    def _build_graph(self):
        builder = StateGraph(AuditState)

        builder.add_node("auditor", auditor_node)
        builder.add_node("policy", policy_node)
        builder.add_node("negotiator", lambda state: negotiator_node(state, self.tone))

        builder.add_edge(START, "auditor")
        builder.add_edge("auditor", "policy")
        builder.add_edge("policy", "negotiator")
        builder.add_edge("negotiator", END)

        return builder.compile()

    def run(self, audit_state: AuditState) -> AuditState:
        return self.graph.invoke(audit_state)