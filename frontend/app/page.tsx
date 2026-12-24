
"use client";

import Link from "next/link";
import {
  ShoppingCart,
  Wallet,
  AlertTriangle,
  BrainCircuit,
  ArrowRight,
  Loader2,
  ShieldAlert,
} from "lucide-react";

import { useAnalysis } from "../context/AnalysisContext";
import DataSourceBanner from "../components/DataSourceBanner";

function formatINR(value: number): string {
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

export default function HomePage() {
  const { analysis, loading, error } = useAnalysis();

  const recentCases = analysis?.flagged_anomalies.slice(0, 3) ?? [];

  return (
    <div className="max-w-7xl mx-auto space-y-8">

      {/* HEADER */}

      <div className="flex justify-between items-center flex-wrap gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">
            Dashboard
          </h1>

          <p className="text-sm text-slate-500 mt-1">
            Overview of your transaction audit and financial risks.
          </p>
        </div>

        <Link
          href="/upload"
          className="bg-purple-600 hover:bg-purple-700 text-white px-4 py-2 rounded-lg text-sm font-medium transition"
        >
          Upload Transactions
        </Link>
      </div>
      {/* DATA SOURCE BANNER */}

      <DataSourceBanner />

      {/* ERROR */}

      {error && (
        <div className="bg-red-50 border border-red-200 text-red-700 rounded-lg p-4">
          {error}
        </div>
      )}

      {/* LOADING */}

      {loading && !analysis && (
        <div className="flex items-center justify-center gap-3 py-20 text-purple-700">
          <Loader2 className="w-6 h-6 animate-spin" />
          <span>Analyzing transactions...</span>
        </div>
      )}

      {/* DASHBOARD CONTENT */}

      {analysis && (
        <>
          {/* KPI CARDS */}

          <section className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-5">

            <div className="bg-white border border-slate-200 shadow-sm rounded-xl p-5">
              <div className="flex justify-between items-center">
                <div className="p-3 bg-blue-50 rounded-lg">
                  <ShoppingCart className="w-6 h-6 text-blue-600" />
                </div>
              </div>

              <p className="text-sm text-slate-500 mt-4">
                Total Volume Analyzed
              </p>

              <h2 className="text-2xl font-bold text-slate-900 mt-1">
                {formatINR(analysis.total_spend)}
              </h2>
            </div>

            <div className="bg-white border border-slate-200 shadow-sm rounded-xl p-5">
              <div className="p-3 bg-orange-50 rounded-lg w-fit">
                <Wallet className="w-6 h-6 text-orange-600" />
              </div>

              <p className="text-sm text-slate-500 mt-4">
                Flagged Transaction Value
              </p>

              <h2 className="text-2xl font-bold text-slate-900 mt-1">
                {formatINR(
                  analysis.flagged_transaction_value ??
                  analysis.potential_savings
                )}
              </h2>
            </div>

            <div className="bg-white border border-slate-200 shadow-sm rounded-xl p-5">
              <div className="p-3 bg-red-50 rounded-lg w-fit">
                <AlertTriangle className="w-6 h-6 text-red-600" />
              </div>

              <p className="text-sm text-slate-500 mt-4">
                Flagged Cases
              </p>

              <h2 className="text-2xl font-bold text-slate-900 mt-1">
                {analysis.flagged_anomalies.length}
              </h2>
            </div>

          </section>

          {/* AI SUMMARY */}

          <section className="bg-white border border-slate-200 shadow-sm rounded-xl p-6">

            <div className="flex items-center justify-between flex-wrap gap-3 mb-4">

              <div className="flex items-center gap-3">
                <div className="p-3 bg-purple-100 rounded-lg">
                  <BrainCircuit className="w-6 h-6 text-purple-700" />
                </div>

                <div>
                  <h2 className="font-bold text-lg text-slate-900">
                    AI Audit Overview
                  </h2>

                  <p className="text-xs text-slate-500">
                    LLM-powered financial analysis
                  </p>
                </div>
              </div>

              <Link
                href="/ai-analysis"
                className="text-purple-700 hover:text-purple-900 text-sm font-semibold flex items-center gap-1"
              >
                View Full Analysis
                <ArrowRight className="w-4 h-4" />
              </Link>

            </div>

            {analysis.ai_analysis?.audit_summary ? (
              <p className="text-slate-600 leading-relaxed">
                {analysis.ai_analysis.audit_summary}
              </p>
            ) : (
              <p className="text-slate-500 text-sm">
                AI audit summary is not available.
              </p>
            )}

            {analysis.ai_analysis?.error && (
              <p className="text-sm text-orange-700 mt-3">
                AI analysis encountered an issue. The transaction findings
                are still available.
              </p>
            )}

          </section>

          {/* RECENT FLAGGED CASES */}

          <section className="bg-white border border-slate-200 shadow-sm rounded-xl">

            <div className="p-6 border-b border-slate-100 flex justify-between items-center flex-wrap gap-3">

              <div className="flex items-center gap-3">
                <ShieldAlert className="w-6 h-6 text-red-600" />

                <div>
                  <h2 className="font-bold text-lg text-slate-900">
                    Recent Flagged Cases
                  </h2>

                  <p className="text-xs text-slate-500">
                    Latest suspicious transactions identified
                  </p>
                </div>
              </div>

              <Link
                href="/investigations"
                className="text-purple-700 hover:text-purple-900 text-sm font-semibold flex items-center gap-1"
              >
                View All Cases
                <ArrowRight className="w-4 h-4" />
              </Link>

            </div>

            <div className="divide-y divide-slate-100">

              {recentCases.length > 0 ? (
                recentCases.map((item, index) => (

                  <div
                    key={item.case_id ?? index}
                    className="p-5 flex justify-between items-center gap-4 flex-wrap"
                  >

                    <div className="min-w-0">
                      <h3 className="font-semibold text-slate-800">
                        {item.merchant ||
                          item.merchant_or_payee ||
                          "Unknown Merchant"}
                      </h3>

                      <p className="text-xs text-slate-500 mt-1">
                        Transaction:{" "}
                        {item.transaction_id ||
                          item.transaction_ids?.[0] ||
                          "N/A"}
                      </p>
                    </div>

                    <div className="flex items-center gap-4">

                      <span className="font-semibold text-slate-800">
                        {formatINR(item.amount)}
                      </span>

                      <span
                        className={`text-xs font-semibold px-3 py-1 rounded-full ${getRiskStyle(item.risk_level)}`}
                      >
                        {item.risk_level || "Unknown"}
                      </span>

                    </div>

                  </div>

                ))
              ) : (
                <p className="p-6 text-sm text-slate-500">
                  No flagged cases found.
                </p>
              )}

            </div>

            {analysis.flagged_anomalies.length > 3 && (
              <div className="p-4 border-t border-slate-100 text-center">
                <Link
                  href="/investigations"
                  className="text-sm font-semibold text-purple-700 hover:text-purple-900"
                >
                  View all {analysis.flagged_anomalies.length} cases
                </Link>
              </div>
            )}

          </section>

        </>
      )}

    </div>
  );
}
