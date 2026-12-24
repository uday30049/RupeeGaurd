
"use client";

import {
  BrainCircuit,
  TrendingUp,
  ShieldAlert,
  Lightbulb,
  Scale,
  Loader2,
  AlertCircle,
} from "lucide-react";

import { useAnalysis } from "../../context/AnalysisContext";
import DataSourceBanner from "../../components/DataSourceBanner";

function SectionCard({
  title,
  icon: Icon,
  children,
}: {
  title: string;
  icon: React.ElementType;
  children: React.ReactNode;
}) {
  return (
    <section className="bg-white border border-slate-200 rounded-xl p-6 shadow-sm">
      <div className="flex items-center gap-3 mb-5">
        <div className="p-2 bg-purple-50 rounded-lg">
          <Icon className="w-5 h-5 text-purple-600" />
        </div>
        <h2 className="text-lg font-semibold text-slate-800">{title}</h2>
      </div>
      {children}
    </section>
  );
}

function EmptyMessage({ message }: { message: string }) {
  return (
    <p className="text-sm text-slate-500">{message}</p>
  );
}

export default function AIAnalysisPage() {
  const { analysis, loading, error } = useAnalysis();

  const ai = analysis?.ai_analysis;

  if (loading && !analysis) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[60vh]">
        <Loader2 className="w-8 h-8 animate-spin text-purple-600 mb-3" />
        <p className="text-slate-600">Generating AI audit analysis...</p>
      </div>
    );
  }

  if (error && !analysis) {
    return (
      <div className="bg-red-50 border border-red-200 rounded-xl p-6">
        <div className="flex items-center gap-2 text-red-700 font-semibold">
          <AlertCircle className="w-5 h-5" />
          Analysis could not be loaded
        </div>
        <p className="text-sm text-red-600 mt-2">{error}</p>
      </div>
    );
  }

  if (!analysis) {
    return (
      <div className="bg-white border border-slate-200 rounded-xl p-8 text-center">
        <BrainCircuit className="w-10 h-10 text-purple-500 mx-auto mb-3" />
        <h2 className="text-lg font-semibold text-slate-800">
          No analysis available
        </h2>
        <p className="text-sm text-slate-500 mt-2">
          Upload transaction data to generate an AI audit report.
        </p>
      </div>
    );
  }

  return (
    <div className="max-w-6xl mx-auto space-y-6">

      {/* Page Header */}

      <div>
        <div className="flex items-center gap-3">
          <div className="p-3 bg-purple-100 rounded-xl">
            <BrainCircuit className="w-7 h-7 text-purple-700" />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-slate-900">
              AI Audit Analysis
            </h1>
            <p className="text-sm text-slate-500 mt-1">
              AI-generated insights and recommendations from transaction analysis.
            </p>
          </div>
        </div>
      </div>

      {/* DATA SOURCE BANNER */}

      <DataSourceBanner />

      {loading && (
        <div className="flex items-center gap-2 text-sm text-purple-700">
          <Loader2 className="w-4 h-4 animate-spin" />
          Updating analysis...
        </div>
      )}

      {error && (
        <div className="bg-red-50 border border-red-200 rounded-lg p-4 text-sm text-red-700">
          {error}
        </div>
      )}

      {!ai ? (
        <div className="bg-amber-50 border border-amber-200 rounded-xl p-5">
          <p className="text-sm text-amber-800">
            AI analysis is not available for this dataset.
          </p>
        </div>
      ) : (
        <>
          {/* Audit Summary */}

          <SectionCard title="Audit Summary" icon={BrainCircuit}>
            <p className="text-sm leading-7 text-slate-700">
              {ai.audit_summary || "No audit summary available."}
            </p>
          </SectionCard>

          {/* Key Patterns */}

          <SectionCard title="Key Spending Patterns" icon={TrendingUp}>
            {ai.key_patterns?.length ? (
              <ul className="space-y-3">
                {ai.key_patterns.map((pattern, index) => (
                  <li key={index} className="flex gap-3 text-sm text-slate-700">
                    <span className="mt-1 w-2 h-2 rounded-full bg-purple-500 shrink-0" />
                    <span>{pattern}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyMessage message="No significant spending patterns identified." />
            )}
          </SectionCard>

          {/* Risk Insights */}

          <SectionCard title="AI Risk Insights" icon={ShieldAlert}>
            {ai.risk_insights?.length ? (
              <div className="space-y-3">
                {ai.risk_insights.map((insight, index) => {
                  const risk = insight.risk_level?.toLowerCase();

                  const riskStyle =
                    risk === "critical"
                      ? "bg-red-100 text-red-700"
                      : risk === "high"
                      ? "bg-orange-100 text-orange-700"
                      : risk === "medium"
                      ? "bg-amber-100 text-amber-700"
                      : "bg-slate-100 text-slate-700";

                  return (
                    <div
                      key={`${insight.transaction_id || "risk"}-${index}`}
                      className="border border-slate-200 rounded-lg p-4"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                        <span className="font-semibold text-sm text-slate-800">
                          {insight.transaction_id || "Transaction"}
                        </span>
                        {insight.risk_level && (
                          <span
                            className={`px-2.5 py-1 rounded-full text-xs font-semibold ${riskStyle}`}
                          >
                            {insight.risk_level} Risk
                          </span>
                        )}
                      </div>
                      <p className="text-sm text-slate-600 leading-6">
                        {insight.explanation || "No explanation available."}
                      </p>
                    </div>
                  );
                })}
              </div>
            ) : (
              <EmptyMessage message="No AI risk insights available." />
            )}
          </SectionCard>

          {/* Recommendations */}

          <SectionCard title="AI Recommendations" icon={Lightbulb}>
            {ai.recommendations?.length ? (
              <ul className="space-y-3">
                {ai.recommendations.map((recommendation, index) => (
                  <li
                    key={index}
                    className="flex gap-3 text-sm text-slate-700"
                  >
                    <span className="font-bold text-purple-600">
                      {index + 1}.
                    </span>
                    <span>{recommendation}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyMessage message="No recommendations available." />
            )}
          </SectionCard>

          {/* Policy Observations */}

          <SectionCard title="Policy Observations" icon={Scale}>
            {ai.policy_observations?.length ? (
              <ul className="space-y-3">
                {ai.policy_observations.map((observation, index) => (
                  <li
                    key={index}
                    className="flex gap-3 text-sm text-slate-700"
                  >
                    <span className="mt-1 w-2 h-2 rounded-full bg-emerald-500 shrink-0" />
                    <span>{observation}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyMessage message="No policy observations available." />
            )}
          </SectionCard>
        </>
      )}

      <p className="text-xs text-slate-400 text-center pb-4">
        AI-generated insights are intended to support transaction review, not replace manual verification.
      </p>
    </div>
  );
}
