"use client";

import React from "react";
import {
  AlertTriangle,
  BatteryCharging,
  Loader2,
  ShoppingCart,
  XCircle,
} from "lucide-react";

interface FlaggedAnomaly {
  case_id: string;
  transaction_id?: string;
  transaction_ids?: string[];
  merchant?: string | null;
  merchant_or_payee?: string | null;
  amount: number;
  date?: string;
  dates?: string[];
  type?: string;
  risk_score?: number;
  risk_level?: "Critical" | "High" | "Medium" | string;
  evidence_bullets?: string[];
  policy_citations?: string[] | null;
  rbi_citation?: string;
  draft_notice?: string | null;
  disputed?: boolean;
}

interface AnalyzeResponse {
  total_spend: number;
  potential_savings: number;
  flagged_anomalies: FlaggedAnomaly[];
  execution_logs: string[];
  drafted_emails?: Record<string, string>;
}

const API_URL = (
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");

function formatINR(value: number): string {
  return `₹${(value ?? 0).toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export default function HomePage() {
  const [analysis, setAnalysis] =
    React.useState<AnalyzeResponse | null>(null);

  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const [selectedAnomaly, setSelectedAnomaly] =
    React.useState<FlaggedAnomaly | null>(null);

  const [customQuestion, setCustomQuestion] =
    React.useState("");

  const [chatResponse, setChatResponse] =
    React.useState("");

  const [isChatLoading, setIsChatLoading] =
    React.useState(false);

  const [successMessage, setSuccessMessage] =
    React.useState<string | null>(null);

  const fileInputRef =
    React.useRef<HTMLInputElement>(null);

  // Clear success message after 3 seconds.
  React.useEffect(() => {
    if (!successMessage) return;

    const timer = setTimeout(
      () => setSuccessMessage(null),
      3000
    );

    return () => clearTimeout(timer);
  }, [successMessage]);

  // --------------------------------------------------
  // FETCH ANALYSIS
  // --------------------------------------------------

  const fetchAnalysis = React.useCallback(
    async (file?: File, useSample?: boolean) => {
      setLoading(true);
      setError(null);

      const formData = new FormData();

      if (file) {
        formData.append("file", file);
      }

      if (useSample) {
        formData.append("use_sample", "true");
      }

      try {
        const res = await fetch(
          `${API_URL}/api/analyze`,
          {
            method: "POST",
            body: formData,
          }
        );

        if (!res.ok) {
          const errorData = await res.json().catch(() => null);

          throw new Error(
            errorData?.detail || "Failed to fetch analysis."
          );
        }

        const data: AnalyzeResponse = await res.json();

        setAnalysis(data);
      } catch (e: unknown) {
        setError(
          e instanceof Error
            ? e.message
            : "Something went wrong."
        );

        setAnalysis(null);
      } finally {
        setLoading(false);
      }
    },
    []
  );

  // Load sample data automatically when the page opens.
  React.useEffect(() => {
    fetchAnalysis(undefined, true);
  }, [fetchAnalysis]);

  // --------------------------------------------------
  // FILE UPLOAD
  // --------------------------------------------------

  const onFileChange = (
    e: React.ChangeEvent<HTMLInputElement>
  ) => {
    if (e.target.files?.length) {
      fetchAnalysis(e.target.files[0]);
      e.target.value = "";
    }
  };

  const onDropHandler = (
    e: React.DragEvent<HTMLDivElement>
  ) => {
    e.preventDefault();

    if (e.dataTransfer.files.length > 0) {
      fetchAnalysis(e.dataTransfer.files[0]);
    }
  };

  const onDropZoneClick = () => {
    fileInputRef.current?.click();
  };

  // --------------------------------------------------
  // DISPUTE MODAL
  // --------------------------------------------------

  const openDisputeModal = (
    anomaly: FlaggedAnomaly
  ) => {
    if (!anomaly.case_id) {
      alert(
        "Selected anomaly has no case_id, cannot proceed."
      );
      return;
    }

    setSelectedAnomaly(anomaly);
    setCustomQuestion("");
    setChatResponse("");
    setIsChatLoading(false);
  };

  const closeDisputeModal = () => {
    setSelectedAnomaly(null);
    setCustomQuestion("");
    setChatResponse("");
    setIsChatLoading(false);
  };

  // --------------------------------------------------
  // CASE CHAT API
  // --------------------------------------------------

  const askInvestigator = async (question: string) => {
    if (!selectedAnomaly || !question.trim()) return;

    setIsChatLoading(true);
    setChatResponse("");

    try {
      const res = await fetch(
        `${API_URL}/api/case-chat`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            case_id: selectedAnomaly.case_id,
            question: question,
            case_context: selectedAnomaly,
          }),
        }
      );

      const data = await res.json().catch(() => null);

      if (!res.ok) {
        throw new Error(
          data?.detail || "Failed to get chat answer."
        );
      }

      setChatResponse(
        data?.answer || "No response received."
      );
    } catch (e: unknown) {
      setChatResponse(
        e instanceof Error
          ? `Error: ${e.message}`
          : "Failed to get response."
      );
    } finally {
      setIsChatLoading(false);
    }
  };

  const handleQuickQuestion = async (
    question: string
  ) => {
    setCustomQuestion(question);
    await askInvestigator(question);
  };

  const handleCustomQuestionSubmit = async () => {
    await askInvestigator(customQuestion);
  };

  // --------------------------------------------------
  // RENDER
  // --------------------------------------------------

  return (
    <main className="min-h-screen p-6 max-w-7xl mx-auto">

      {/* SUCCESS MESSAGE */}

      {successMessage && (
        <div
          className="fixed top-5 left-1/2 transform -translate-x-1/2 bg-green-600 text-white px-6 py-3 rounded shadow-lg z-50 flex items-center gap-4"
          role="alert"
          aria-live="assertive"
        >
          <span>{successMessage}</span>

          <button
            onClick={() => setSuccessMessage(null)}
            className="font-bold text-xl leading-none"
            aria-label="Close alert"
          >
            &times;
          </button>
        </div>
      )}

      {/* HEADER */}

      <div className="flex justify-between items-center mb-6 flex-wrap gap-4">

        <h1 className="text-xl font-bold">
          RupeeGuard — AI-Powered UPI Fraud & Dispute Investigator
        </h1>

        <div className="flex items-center gap-4 flex-wrap">

          <div
            onClick={onDropZoneClick}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                onDropZoneClick();
              }
            }}
            className="cursor-pointer bg-gray-200 px-3 py-2 rounded hover:bg-gray-300"
            title="Click to upload CSV"
          >
            Upload CSV
          </div>

          <input
            type="file"
            id="fileInput"
            ref={fileInputRef}
            accept=".csv"
            className="hidden"
            onChange={onFileChange}
          />

        </div>
      </div>

      {/* DRAG AND DROP */}

      <div
        onClick={onDropZoneClick}
        onDrop={onDropHandler}
        onDragOver={(e) => e.preventDefault()}
        className="border-4 border-dashed border-gray-400 p-10 rounded text-center text-gray-600 mb-6 cursor-pointer hover:border-blue-600"
      >
        Drag and drop a CSV file here to analyze
      </div>

      {/* ERROR MESSAGE */}

      {error && (
        <div className="bg-red-100 text-red-700 p-4 rounded mb-6">
          {error}
        </div>
      )}

      {/* LOADING */}

      {loading && (
        <div className="flex justify-center items-center gap-2 mb-6 text-blue-600">
          <Loader2 className="animate-spin w-5 h-5" />
          Analyzing transactions...
        </div>
      )}

      {/* KPI CARDS */}

      {analysis && (
        <section className="grid grid-cols-1 sm:grid-cols-3 gap-6 mb-6">

          <div className="bg-white shadow rounded p-4 flex items-center gap-4">
            <ShoppingCart className="w-8 h-8 text-blue-600" />

            <div>
              <h3 className="text-sm text-gray-500">
                Total Volume Analyzed (₹)
              </h3>

              <p className="text-xl font-semibold">
                {formatINR(analysis.total_spend)}
              </p>
            </div>
          </div>

          <div className="bg-white shadow rounded p-4 flex items-center gap-4">
            <BatteryCharging className="w-8 h-8 text-green-600" />

            <div>
              <h3 className="text-sm text-gray-500">
                High-Risk Exposure (₹)
              </h3>

              <p className="text-xl font-semibold">
                {formatINR(analysis.potential_savings)}
              </p>
            </div>
          </div>

          <div className="bg-white shadow rounded p-4 flex items-center gap-4">
            <AlertTriangle className="w-8 h-8 text-red-600" />

            <div>
              <h3 className="text-sm text-gray-500">
                Flagged Cases
              </h3>

              <p className="text-xl font-semibold">
                {analysis.flagged_anomalies.length}
              </p>
            </div>
          </div>

        </section>
      )}

      {/* FLAGGED ANOMALIES */}

      <section className="grid grid-cols-1 gap-6">

        <div className="space-y-4">

          <h2 className="text-lg font-bold mb-4">
            Flagged Anomalies & Cases
          </h2>

          {analysis?.flagged_anomalies.length === 0 && (
            <p className="text-gray-500">
              No anomalies flagged.
            </p>
          )}

          {analysis?.flagged_anomalies.map(
            (anomaly, idx) => (

              <div
                key={anomaly.case_id ?? idx}
                className="bg-white shadow rounded p-4"
              >

                <div className="flex justify-between items-center mb-2 flex-wrap gap-3">

                  <div className="flex flex-col">

                    <span className="font-bold text-lg">
                      {anomaly.risk_score ?? "--"}/100
                    </span>

                    <span
                      className={`text-xs font-semibold px-2 rounded-full whitespace-nowrap ${
                        anomaly.risk_level === "Critical"
                          ? "bg-red-600 text-white"
                          : anomaly.risk_level === "High"
                          ? "bg-yellow-400 text-black"
                          : "bg-green-400 text-black"
                      }`}
                    >
                      {anomaly.risk_level ?? "Unknown"}
                    </span>

                  </div>

                  <div className="space-y-1 flex-1 px-4">

                    <h3 className="font-semibold text-blue-700">
                      {anomaly.merchant ||
                        anomaly.merchant_or_payee ||
                        "Unknown Merchant"}
                    </h3>

                    <div className="text-sm text-gray-600">
                      Transaction ID:{" "}
                      {anomaly.transaction_id ||
                        anomaly.transaction_ids?.[0] ||
                        "N/A"}
                    </div>

                    <div className="text-sm text-gray-600">
                      Date:{" "}
                      {anomaly.date ||
                        anomaly.dates?.[0] ||
                        "N/A"}
                    </div>

                  </div>

                  <div className="text-lg font-semibold">
                    {formatINR(anomaly.amount)}
                  </div>

                </div>

                {/* EVIDENCE */}

                {anomaly.evidence_bullets &&
                  anomaly.evidence_bullets.length > 0 && (

                    <ul className="list-disc list-inside mb-2 max-h-36 overflow-auto">

                      {anomaly.evidence_bullets.map(
                        (bullet, bIdx) => (

                          <li
                            key={bIdx}
                            className="text-sm text-gray-700"
                          >
                            {bullet}
                          </li>

                        )
                      )}

                    </ul>
                  )}

                {/* RBI CITATION */}

                {anomaly.rbi_citation && (
                  <p className="text-xs italic text-gray-600 mb-2">
                    RBI Compliance: {anomaly.rbi_citation}
                  </p>
                )}

                {/* INVESTIGATE BUTTON */}

                <div className="flex items-center justify-between mt-4">

                  <button
                    className="bg-purple-700 hover:bg-purple-800 text-white px-3 py-1 rounded text-sm"
                    onClick={() => openDisputeModal(anomaly)}
                  >
                    Investigate & Act
                  </button>

                </div>

              </div>
            )
          )}

        </div>

      </section>

      {/* INVESTIGATION MODAL */}

      {selectedAnomaly && (

        <div
          className="fixed inset-0 bg-black bg-opacity-50 flex justify-center items-center z-50 p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="dispute-dialog-title"
        >

          <div className="bg-white rounded-md max-w-2xl w-full p-4 relative overflow-x-auto max-h-[80vh] overflow-y-auto">

            {/* CLOSE BUTTON */}

            <button
              onClick={closeDisputeModal}
              className="absolute top-4 right-4 text-gray-600 hover:text-gray-900"
              aria-label="Close"
            >
              <XCircle className="w-6 h-6" />
            </button>

            <h2
              id="dispute-dialog-title"
              className="text-xl font-bold mb-1"
            >
              Forensic Summary
            </h2>

            {/* RISK LEVEL */}

            <div
              className={`inline-block mb-4 px-2 py-1 rounded text-sm font-semibold whitespace-nowrap ${
                selectedAnomaly.risk_level === "Critical"
                  ? "bg-red-700 text-white"
                  : selectedAnomaly.risk_level === "High"
                  ? "bg-yellow-600 text-black"
                  : "bg-green-600 text-white"
              }`}
            >
              {selectedAnomaly.risk_level ?? "Unknown"}
            </div>

            {/* TRANSACTION DETAILS */}

            <div className="mb-4">

              <div>
                <strong>Transaction ID:</strong>{" "}
                {selectedAnomaly.transaction_id ||
                  selectedAnomaly.transaction_ids?.[0] ||
                  "N/A"}
              </div>

              <div>
                <strong>Amount:</strong>{" "}
                {formatINR(selectedAnomaly.amount)}
              </div>

              <div className="mt-2">

                <strong>Evidence:</strong>

                <ul className="list-disc list-inside max-h-36 overflow-auto border p-2 rounded bg-gray-50">

                  {selectedAnomaly.evidence_bullets &&
                  selectedAnomaly.evidence_bullets.length > 0 ? (

                    selectedAnomaly.evidence_bullets.map(
                      (bullet, idx) => (
                        <li key={idx}>{bullet}</li>
                      )
                    )

                  ) : (

                    <li>No evidence available.</li>

                  )}

                </ul>

              </div>

            </div>

            {/* CASE CHAT */}

            <div className="border-t pt-4 mb-4">

              <h3 className="font-semibold mb-2">
                Ask the Investigator
              </h3>

              {/* QUICK QUESTIONS */}

              <div className="flex flex-wrap gap-2 mb-2">

                {[
                  "Why was this flagged?",
                  "What RBI rule applies here?",
                  "Could this be a false positive?",
                ].map((question) => (

                  <button
                    key={question}
                    onClick={() => handleQuickQuestion(question)}
                    disabled={isChatLoading}
                    className="bg-blue-100 hover:bg-blue-200 disabled:opacity-50 px-3 py-1 rounded text-sm"
                  >
                    {question}
                  </button>

                ))}

              </div>

              {/* CUSTOM QUESTION */}

              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  handleCustomQuestionSubmit();
                }}
                className="flex gap-2"
              >

                <input
                  type="text"
                  className="flex-grow border rounded p-2 min-w-0"
                  placeholder="Ask a question..."
                  value={customQuestion}
                  onChange={(e) =>
                    setCustomQuestion(e.target.value)
                  }
                  disabled={isChatLoading}
                />

                <button
                  type="submit"
                  className="bg-blue-600 hover:bg-blue-700 text-white px-4 rounded disabled:opacity-50"
                  disabled={
                    isChatLoading ||
                    !customQuestion.trim()
                  }
                >
                  {isChatLoading ? (
                    <Loader2 className="animate-spin w-5 h-5" />
                  ) : (
                    "Ask"
                  )}
                </button>

              </form>

              {/* CHAT RESPONSE */}

              {chatResponse && (

                <div className="mt-3 p-3 bg-gray-100 rounded whitespace-pre-line">
                  {chatResponse}
                </div>

              )}

            </div>

          </div>

        </div>

      )}

    </main>
  );
}