
"use client";

import { useMemo, useState } from "react";
import {
  Search,
  ShieldAlert,
  AlertTriangle,
  Loader2,
  X,
  MessageSquare,
  Send,
  FileSearch,
} from "lucide-react";

import { useAnalysis, FlaggedAnomaly } from "../../context/AnalysisContext";
import DataSourceBanner from "../../components/DataSourceBanner";

const API_URL = (
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");

function formatINR(value: number) {
  return `₹${(value ?? 0).toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

function getRiskStyle(level?: string) {
  switch (level?.toLowerCase()) {
    case "critical":
      return "bg-red-100 text-red-700";
    case "high":
      return "bg-orange-100 text-orange-700";
    case "medium":
      return "bg-yellow-100 text-yellow-700";
    default:
      return "bg-green-100 text-green-700";
  }
}

export default function InvestigationsPage() {
  const { analysis, loading, error } = useAnalysis();

  const [search, setSearch] = useState("");
  const [riskFilter, setRiskFilter] = useState("All");
  const [selectedCase, setSelectedCase] = useState<FlaggedAnomaly | null>(null);

  const [chatInput, setChatInput] = useState("");
  const [chatMessages, setChatMessages] = useState<
    { role: "user" | "assistant"; content: string }[]
  >([]);
  const [chatLoading, setChatLoading] = useState(false);
  const [chatError, setChatError] = useState("");

  const cases = analysis?.flagged_anomalies ?? [];

  const filteredCases = useMemo(() => {
    return cases.filter((item) => {
      const merchant =
        item.merchant || item.merchant_or_payee || "";

      const transactionId =
        item.transaction_id || item.transaction_ids?.join(" ") || "";

      const matchesSearch =
        merchant.toLowerCase().includes(search.toLowerCase()) ||
        transactionId.toLowerCase().includes(search.toLowerCase()) ||
        item.case_id.toLowerCase().includes(search.toLowerCase());

      const matchesRisk =
        riskFilter === "All" ||
        item.risk_level?.toLowerCase() === riskFilter.toLowerCase();

      return matchesSearch && matchesRisk;
    });
  }, [cases, search, riskFilter]);

  async function sendMessage() {
    if (!chatInput.trim() || !selectedCase || chatLoading) return;

    const question = chatInput.trim();

    const updatedMessages = [
      ...chatMessages,
      { role: "user" as const, content: question },
    ];

    setChatMessages(updatedMessages);
    setChatInput("");
    setChatLoading(true);
    setChatError("");

    try {
      const response = await fetch(`${API_URL}/api/case-chat`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          case_id: selectedCase.case_id,
          question: question,
          case_context: selectedCase,
        }),
      });

      const data = await response.json().catch(() => null);

      if (!response.ok) {
        throw new Error(
          data?.detail
            ? typeof data.detail === "string"
              ? data.detail
              : JSON.stringify(data.detail)
            : "Unable to get an AI response."
        );
      }

      const answer =
        data?.response ||
        data?.answer ||
        data?.message ||
        "No response received.";

      setChatMessages([
        ...updatedMessages,
        { role: "assistant", content: answer },
      ]);
    } catch (err) {
      setChatError(
        err instanceof Error
          ? err.message
          : "Something went wrong."
      );
    } finally {
      setChatLoading(false);
    }
  }

  function openCase(item: FlaggedAnomaly) {
    setSelectedCase(item);
    setChatMessages([]);
    setChatError("");
    setChatInput("");
  }

  return (
    <div className="max-w-7xl mx-auto space-y-6">

      {/* HEADER */}

      <div>
        <div className="flex items-center gap-3">
          <div className="p-3 bg-red-100 rounded-xl">
            <ShieldAlert className="w-7 h-7 text-red-600" />
          </div>

          <div>
            <h1 className="text-2xl font-bold text-slate-900">
              Investigations
            </h1>

            <p className="text-sm text-slate-500 mt-1">
              Review flagged transactions, risk evidence, and AI insights.
            </p>
          </div>
        </div>
      </div>

      {/* DATA SOURCE BANNER */}

      <DataSourceBanner />

      {/* LOADING AND ERROR */}

      {loading && !analysis && (
        <div className="flex justify-center items-center gap-3 py-20 text-purple-700">
          <Loader2 className="w-6 h-6 animate-spin" />
          Loading investigations...
        </div>
      )}

      {error && !analysis && (
        <div className="bg-red-50 border border-red-200 rounded-lg p-4 text-red-700">
          {error}
        </div>
      )}

      {analysis && (
        <>
          {/* SUMMARY */}

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">

            <div className="bg-white border border-slate-200 rounded-xl p-5">
              <p className="text-sm text-slate-500">Total Flagged Cases</p>
              <h2 className="text-2xl font-bold text-slate-900 mt-2">
                {cases.length}
              </h2>
            </div>

            <div className="bg-white border border-slate-200 rounded-xl p-5">
              <p className="text-sm text-slate-500">Critical / High Risk</p>
              <h2 className="text-2xl font-bold text-red-600 mt-2">
                {
                  cases.filter((item) =>
                    ["critical", "high"].includes(
                      item.risk_level?.toLowerCase() || ""
                    )
                  ).length
                }
              </h2>
            </div>

            <div className="bg-white border border-slate-200 rounded-xl p-5">
              <p className="text-sm text-slate-500">
                Flagged Transaction Value
              </p>
              <h2 className="text-2xl font-bold text-slate-900 mt-2">
                {formatINR(
                  analysis.flagged_transaction_value ??
                  analysis.potential_savings
                )}
              </h2>
            </div>

          </div>

          {/* SEARCH AND FILTER */}

          <div className="bg-white border border-slate-200 rounded-xl p-5">
            <div className="flex flex-col md:flex-row gap-4">

              <div className="relative flex-1">
                <Search className="absolute left-3 top-3 w-4 h-4 text-slate-400" />

                <input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search merchant, transaction ID or case ID..."
                  className="w-full border border-slate-200 rounded-lg pl-10 pr-4 py-2.5 text-sm outline-none focus:ring-2 focus:ring-purple-200"
                />
              </div>

              <select
                value={riskFilter}
                onChange={(e) => setRiskFilter(e.target.value)}
                className="border border-slate-200 rounded-lg px-4 py-2.5 text-sm bg-white outline-none focus:ring-2 focus:ring-purple-200"
              >
                <option value="All">All Risk Levels</option>
                <option value="Critical">Critical</option>
                <option value="High">High</option>
                <option value="Medium">Medium</option>
                <option value="Low">Low</option>
              </select>

            </div>
          </div>

          {/* CASE LIST */}

          <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">

            <div className="p-5 border-b border-slate-100 flex items-center justify-between">
              <h2 className="font-bold text-slate-900">
                Flagged Transactions
              </h2>

              <span className="text-xs text-slate-500">
                {filteredCases.length} results
              </span>
            </div>

            {filteredCases.length > 0 ? (
              <div className="divide-y divide-slate-100">

                {filteredCases.map((item, index) => (
                  <div
                    key={item.case_id || index}
                    className="p-5 hover:bg-slate-50 transition flex flex-col lg:flex-row lg:items-center justify-between gap-4"
                  >

                    <div className="min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <h3 className="font-semibold text-slate-800">
                          {item.merchant ||
                            item.merchant_or_payee ||
                            "Unknown Merchant"}
                        </h3>

                        <span
                          className={`text-xs font-semibold px-2.5 py-1 rounded-full ${getRiskStyle(item.risk_level)}`}
                        >
                          {item.risk_level || "Unknown"} Risk
                        </span>
                      </div>

                      <p className="text-xs text-slate-500 mt-2">
                        Case: {item.case_id}
                      </p>

                      <p className="text-xs text-slate-500 mt-1">
                        Transaction:{" "}
                        {item.transaction_id ||
                          item.transaction_ids?.join(", ") ||
                          "N/A"}
                      </p>

                      {item.date && (
                        <p className="text-xs text-slate-500 mt-1">
                          Date: {item.date}
                        </p>
                      )}
                    </div>

                    <div className="flex items-center justify-between lg:justify-end gap-5">
                      <div className="text-right">
                        <p className="font-bold text-slate-900">
                          {formatINR(item.amount)}
                        </p>
                        {typeof item.risk_score === "number" && (
                          <p className="text-xs text-slate-500 mt-1">
                            Risk Score: {item.risk_score}/100
                          </p>
                        )}
                      </div>

                      <button
                        onClick={() => openCase(item)}
                        className="flex items-center gap-2 bg-purple-600 hover:bg-purple-700 text-white px-4 py-2 rounded-lg text-sm font-medium transition"
                      >
                        <FileSearch className="w-4 h-4" />
                        Investigate
                      </button>
                    </div>

                  </div>
                ))}

              </div>
            ) : (
              <div className="text-center py-12">
                <AlertTriangle className="w-8 h-8 text-slate-300 mx-auto mb-3" />
                <p className="text-sm text-slate-500">
                  No matching investigations found.
                </p>
              </div>
            )}

          </div>
        </>
      )}

      {/* INVESTIGATION MODAL */}

      {selectedCase && (
        <div className="fixed inset-0 z-50 bg-slate-950/50 flex items-center justify-center p-4">

          <div className="bg-white rounded-2xl shadow-xl w-full max-w-3xl max-h-[90vh] overflow-hidden flex flex-col">

            {/* MODAL HEADER */}

            <div className="p-5 border-b border-slate-200 flex items-center justify-between">
              <div>
                <h2 className="font-bold text-lg text-slate-900">
                  Investigation Details
                </h2>
                <p className="text-xs text-slate-500 mt-1">
                  {selectedCase.case_id}
                </p>
              </div>

              <button
                onClick={() => setSelectedCase(null)}
                className="p-2 hover:bg-slate-100 rounded-lg"
              >
                <X className="w-5 h-5 text-slate-500" />
              </button>
            </div>

            {/* MODAL CONTENT */}

            <div className="p-5 overflow-y-auto space-y-6">

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">

                <div className="bg-slate-50 rounded-lg p-4">
                  <p className="text-xs text-slate-500">Merchant</p>
                  <p className="font-semibold text-slate-800 mt-1">
                    {selectedCase.merchant ||
                      selectedCase.merchant_or_payee ||
                      "Unknown"}
                  </p>
                </div>

                <div className="bg-slate-50 rounded-lg p-4">
                  <p className="text-xs text-slate-500">Amount</p>
                  <p className="font-semibold text-slate-800 mt-1">
                    {formatINR(selectedCase.amount)}
                  </p>
                </div>

                <div className="bg-slate-50 rounded-lg p-4">
                  <p className="text-xs text-slate-500">Risk Level</p>
                  <span
                    className={`inline-block mt-1 text-xs font-semibold px-3 py-1 rounded-full ${getRiskStyle(selectedCase.risk_level)}`}
                  >
                    {selectedCase.risk_level || "Unknown"}
                  </span>
                </div>

                <div className="bg-slate-50 rounded-lg p-4">
                  <p className="text-xs text-slate-500">Risk Score</p>
                  <p className="font-semibold text-slate-800 mt-1">
                    {selectedCase.risk_score ?? "N/A"}
                    {typeof selectedCase.risk_score === "number" ? "/100" : ""}
                  </p>
                </div>

              </div>

              {/* EVIDENCE */}

              <section>
                <h3 className="font-semibold text-slate-900 mb-3">
                  Investigation Evidence
                </h3>

                {selectedCase.evidence_bullets?.length ? (
                  <ul className="space-y-2">
                    {selectedCase.evidence_bullets.map((evidence, index) => (
                      <li
                        key={index}
                        className="flex gap-3 text-sm text-slate-600"
                      >
                        <span className="text-purple-600">•</span>
                        {evidence}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-sm text-slate-500">
                    No additional evidence available.
                  </p>
                )}
              </section>

              {/* RECOMMENDED ACTION */}

              {selectedCase.recommended_action && (
                <section>
                  <h3 className="font-semibold text-slate-900 mb-2">
                    Recommended Action
                  </h3>
                  <p className="text-sm text-slate-600">
                    {selectedCase.recommended_action}
                  </p>
                </section>
              )}

              {/* POLICY REFERENCES */}

              {selectedCase.policy_citations?.length ? (
                <section>
                  <h3 className="font-semibold text-slate-900 mb-2">
                    Policy References
                  </h3>
                  <ul className="space-y-2">
                    {selectedCase.policy_citations.map((citation, index) => (
                      <li key={index} className="text-sm text-slate-600">
                        {citation}
                      </li>
                    ))}
                  </ul>
                </section>
              ) : null}

              {/* AI CASE CHAT */}

              <section className="border border-slate-200 rounded-xl overflow-hidden">

                <div className="p-4 bg-purple-50 border-b border-purple-100 flex items-center gap-2">
                  <MessageSquare className="w-5 h-5 text-purple-700" />
                  <div>
                    <h3 className="font-semibold text-sm text-slate-900">
                      AI Investigation Assistant
                    </h3>
                    <p className="text-xs text-slate-500">
                      Ask questions about this transaction.
                    </p>
                  </div>
                </div>

                <div className="p-4 space-y-3 max-h-72 overflow-y-auto">

                  {chatMessages.length === 0 && (
                    <p className="text-sm text-slate-400 text-center py-5">
                      Ask the AI assistant to explain the risk evidence or suggest next steps.
                    </p>
                  )}

                  {chatMessages.map((message, index) => (
                    <div
                      key={index}
                      className={`flex ${
                        message.role === "user"
                          ? "justify-end"
                          : "justify-start"
                      }`}
                    >
                      <div
                        className={`max-w-[85%] rounded-xl px-4 py-3 text-sm whitespace-pre-wrap ${
                          message.role === "user"
                            ? "bg-purple-600 text-white"
                            : "bg-slate-100 text-slate-700"
                        }`}
                      >
                        {message.content}
                      </div>
                    </div>
                  ))}

                  {chatLoading && (
                    <div className="flex items-center gap-2 text-sm text-slate-500">
                      <Loader2 className="w-4 h-4 animate-spin" />
                      AI is thinking...
                    </div>
                  )}

                  {chatError && (
                    <p className="text-sm text-red-600">{chatError}</p>
                  )}

                </div>

                <div className="p-3 border-t border-slate-200 flex gap-2">
                  <input
                    value={chatInput}
                    onChange={(e) => setChatInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") sendMessage();
                    }}
                    placeholder="Ask about this case..."
                    className="flex-1 min-w-0 border border-slate-200 rounded-lg px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-purple-200"
                  />

                  <button
                    onClick={sendMessage}
                    disabled={!chatInput.trim() || chatLoading}
                    className="bg-purple-600 hover:bg-purple-700 disabled:opacity-50 text-white px-4 py-2 rounded-lg"
                  >
                    <Send className="w-4 h-4" />
                  </button>
                </div>

              </section>

            </div>

            {/* MODAL FOOTER */}

            <div className="p-4 border-t border-slate-200 flex justify-end">
              <button
                onClick={() => setSelectedCase(null)}
                className="px-4 py-2 rounded-lg bg-slate-100 hover:bg-slate-200 text-sm font-medium text-slate-700"
              >
                Close
              </button>
            </div>

          </div>
        </div>
      )}

    </div>
  );
}
