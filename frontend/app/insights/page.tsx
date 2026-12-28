
"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Lightbulb,
  RefreshCw,
  AlertCircle,
  TrendingUp,
  BrainCircuit,
  CheckCircle2,
  FileText,
  ListTodo,
  Sparkles,
  ArrowRight,
  Clock,
} from "lucide-react";

const API_URL = (
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");

interface Insight {
  type: string;
  severity: "low" | "medium" | "high";
  title: string;
  description: string;
  recommendation: string;
  record_ids: string[];
  action_ids: string[];
  confidence: number;
  source: string;
}

interface InsightSummary {
  records_analyzed: number;
  confirmed_relationships_analyzed: number;
  active_actions_analyzed: number;
  rule_based_insights: number;
  ai_insights: number;
}

interface InsightsResponse {
  status: string;
  count: number;
  insights: Insight[];
  summary: InsightSummary;
}

const severityStyles = {
  high: {
    badge: "bg-red-100 text-red-700",
    border: "border-red-400",
    label: "High priority",
  },
  medium: {
    badge: "bg-amber-100 text-amber-700",
    border: "border-amber-400",
    label: "Medium priority",
  },
  low: {
    badge: "bg-green-100 text-green-700",
    border: "border-green-400",
    label: "Low priority",
  },
};

function formatInsightType(type: string) {
  return type.replace(/_/g, " ").replace(/\b\w/g, (char) =>
    char.toUpperCase()
  );
}

export default function InsightsPage() {
  const router = useRouter();

  const [data, setData] = useState<InsightsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const fetchInsights = useCallback(async () => {
    try {
      setLoading(true);
      setError("");

      const response = await fetch(`${API_URL}/api/insights`, {
        method: "GET",
        cache: "no-store",
      });

      if (!response.ok) {
        throw new Error(`Request failed with status ${response.status}`);
      }

      const result: InsightsResponse = await response.json();
      setData(result);
    } catch (err) {
      console.error("Failed to fetch insights:", err);

      setError(
        err instanceof Error
          ? err.message
          : "Something went wrong while loading insights."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchInsights();
  }, [fetchInsights]);

  const insights = data?.insights ?? [];

  const highCount = insights.filter(
    (insight) => insight.severity === "high"
  ).length;

  const mediumCount = insights.filter(
    (insight) => insight.severity === "medium"
  ).length;

  const lowCount = insights.filter(
    (insight) => insight.severity === "low"
  ).length;

  const handleViewRecords = (recordIds: string[]) => {
    if (!recordIds.length) return;

    router.push(
      `/my-information?recordId=${encodeURIComponent(recordIds[0])}`
    );
  };

  const handleViewActions = (actionIds: string[]) => {
    if (!actionIds.length) return;

    router.push(
      `/actions?actionId=${encodeURIComponent(actionIds[0])}`
    );
  };

  return (
    <div className="min-h-screen bg-slate-50 p-6 md:p-10">
      <div className="max-w-7xl mx-auto space-y-8">
        {/* Header */}
        <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 text-purple-700 mb-2">
              <Lightbulb className="w-5 h-5" />
              <span className="text-sm font-semibold uppercase tracking-wider">
                Personal Intelligence
              </span>
            </div>

            <h1 className="text-3xl font-bold text-slate-900">
              Personal Insights
            </h1>

            <p className="text-slate-500 mt-2">
              Discover patterns, connections, and useful recommendations
              from your stored information.
            </p>
          </div>

          <button
            onClick={fetchInsights}
            disabled={loading}
            className="flex items-center justify-center gap-2 px-4 py-3 bg-purple-600 text-white rounded-xl hover:bg-purple-700 disabled:opacity-50 transition-colors"
          >
            <RefreshCw
              className={`w-4 h-4 ${loading ? "animate-spin" : ""}`}
            />
            Refresh Insights
          </button>
        </div>

        {/* Loading */}
        {loading && !data && (
          <div className="bg-white border border-slate-200 rounded-2xl p-12 text-center">
            <RefreshCw className="w-8 h-8 text-purple-600 animate-spin mx-auto mb-4" />

            <p className="text-slate-600 font-medium">
              Analyzing your information...
            </p>

            <p className="text-sm text-slate-400 mt-2">
              Looking for patterns and useful connections.
            </p>
          </div>
        )}

        {/* Error */}
        {error && (
          <div className="bg-red-50 border border-red-200 rounded-xl p-5 flex items-start gap-3">
            <AlertCircle className="w-5 h-5 text-red-600 mt-0.5" />

            <div>
              <p className="font-semibold text-red-800">
                Unable to load insights
              </p>

              <p className="text-sm text-red-700 mt-1">
                {error}
              </p>

              <button
                onClick={fetchInsights}
                className="text-sm font-semibold text-red-800 underline mt-3"
              >
                Try again
              </button>
            </div>
          </div>
        )}

        {/* Dashboard */}
        {data && !error && (
          <>
            {/* Summary cards */}
            <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
              <SummaryCard
                icon={<Sparkles className="w-5 h-5" />}
                label="Total Insights"
                value={data.count}
                color="purple"
              />

              <SummaryCard
                icon={<AlertCircle className="w-5 h-5" />}
                label="High Priority"
                value={highCount}
                color="red"
              />

              <SummaryCard
                icon={<TrendingUp className="w-5 h-5" />}
                label="Medium Priority"
                value={mediumCount}
                color="amber"
              />

              <SummaryCard
                icon={<CheckCircle2 className="w-5 h-5" />}
                label="Low Priority"
                value={lowCount}
                color="green"
              />
            </div>

            {/* Analysis information */}
            <div className="bg-white border border-slate-200 rounded-2xl p-6">
              <div className="flex items-center gap-2 mb-5">
                <BrainCircuit className="w-5 h-5 text-purple-600" />

                <h2 className="font-bold text-slate-900">
                  Analysis Overview
                </h2>
              </div>

              <div className="grid grid-cols-2 md:grid-cols-3 gap-6">
                <AnalysisMetric
                  label="Records analyzed"
                  value={data.summary.records_analyzed}
                  icon={<FileText className="w-4 h-4" />}
                />

                <AnalysisMetric
                  label="Relationships analyzed"
                  value={data.summary.confirmed_relationships_analyzed}
                  icon={<TrendingUp className="w-4 h-4" />}
                />

                <AnalysisMetric
                  label="Active actions analyzed"
                  value={data.summary.active_actions_analyzed}
                  icon={<ListTodo className="w-4 h-4" />}
                />

                <AnalysisMetric
                  label="AI insights"
                  value={data.summary.ai_insights}
                  icon={<Sparkles className="w-4 h-4" />}
                />

                <AnalysisMetric
                  label="Rule-based insights"
                  value={data.summary.rule_based_insights}
                  icon={<CheckCircle2 className="w-4 h-4" />}
                />
              </div>
            </div>

            {/* Insights list */}
            <div>
              <div className="flex items-center justify-between mb-5">
                <div>
                  <h2 className="text-xl font-bold text-slate-900">
                    Your Insights
                  </h2>

                  <p className="text-sm text-slate-500 mt-1">
                    Findings generated from your information.
                  </p>
                </div>

                <span className="text-sm text-slate-500">
                  {insights.length} found
                </span>
              </div>

              {insights.length === 0 ? (
                <div className="bg-white border border-slate-200 rounded-2xl p-12 text-center">
                  <Lightbulb className="w-10 h-10 text-slate-300 mx-auto mb-3" />

                  <h3 className="font-semibold text-slate-800">
                    No insights yet
                  </h3>

                  <p className="text-sm text-slate-500 mt-2">
                    Add more information and actions to discover useful
                    patterns and connections.
                  </p>
                </div>
              ) : (
                <div className="space-y-5">
                  {insights.map((insight, index) => (
                    <InsightCard
                      key={`${insight.title}-${index}`}
                      insight={insight}
                      onViewRecords={() =>
                        handleViewRecords(insight.record_ids)
                      }
                      onViewActions={() =>
                        handleViewActions(insight.action_ids)
                      }
                    />
                  ))}
                </div>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
}

function SummaryCard({
  icon,
  label,
  value,
  color,
}: {
  icon: React.ReactNode;
  label: string;
  value: number;
  color: string;
}) {
  const colors: Record<string, string> = {
    purple: "bg-purple-100 text-purple-700",
    red: "bg-red-100 text-red-700",
    amber: "bg-amber-100 text-amber-700",
    green: "bg-green-100 text-green-700",
  };

  return (
    <div className="bg-white border border-slate-200 rounded-2xl p-5">
      <div className={`w-10 h-10 rounded-xl flex items-center justify-center ${colors[color]}`}>
        {icon}
      </div>

      <p className="text-sm text-slate-500 mt-4">{label}</p>

      <p className="text-3xl font-bold text-slate-900 mt-1">
        {value}
      </p>
    </div>
  );
}

function AnalysisMetric({
  label,
  value,
  icon,
}: {
  label: string;
  value: number;
  icon: React.ReactNode;
}) {
  return (
    <div className="flex items-start gap-3">
      <div className="text-purple-600 mt-1">{icon}</div>

      <div>
        <p className="text-xl font-bold text-slate-900">
          {value}
        </p>

        <p className="text-sm text-slate-500">
          {label}
        </p>
      </div>
    </div>
  );
}

function InsightCard({
  insight,
  onViewRecords,
  onViewActions,
}: {
  insight: Insight;
  onViewRecords: () => void;
  onViewActions: () => void;
}) {
  const style =
    severityStyles[insight.severity] ?? severityStyles.low;

  return (
    <div
      className={`bg-white border border-slate-200 border-l-4 ${style.border} rounded-2xl p-6 shadow-sm`}
    >
      <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`px-3 py-1 rounded-full text-xs font-semibold ${style.badge}`}
          >
            {style.label}
          </span>

          <span className="px-3 py-1 rounded-full bg-slate-100 text-slate-600 text-xs font-medium">
            {formatInsightType(insight.type)}
          </span>
        </div>

        <span className="text-xs text-slate-400">
          {Math.round(insight.confidence * 100)}% confidence
        </span>
      </div>

      <h3 className="text-lg font-bold text-slate-900 mt-4">
        {insight.title}
      </h3>

      <p className="text-sm text-slate-600 leading-relaxed mt-3">
        {insight.description}
      </p>

      {/* Recommendation */}
      <div className="mt-5 bg-purple-50 border border-purple-100 rounded-xl p-4">
        <div className="flex items-center gap-2 text-purple-800 font-semibold text-sm">
          <Lightbulb className="w-4 h-4" />
          Recommended next step
        </div>

        <p className="text-sm text-purple-900 mt-2 leading-relaxed">
          {insight.recommendation}
        </p>
      </div>

      {/* Related records and actions */}
      <div className="flex flex-wrap items-center gap-4 mt-5 pt-4 border-t border-slate-100 text-xs text-slate-500">
        <span className="flex items-center gap-1.5">
          <FileText className="w-4 h-4" />
          {insight.record_ids.length} related records
        </span>

        <span className="flex items-center gap-1.5">
          <ListTodo className="w-4 h-4" />
          {insight.action_ids.length} related actions
        </span>

        <span className="flex items-center gap-1.5">
          <Clock className="w-4 h-4" />
          Source: {insight.source}
        </span>
      </div>

      {/* Navigation buttons */}
      <div className="flex flex-wrap gap-5 mt-4">
        {insight.record_ids.length > 0 && (
          <button
            onClick={onViewRecords}
            className="inline-flex items-center gap-2 text-sm font-semibold text-purple-700 hover:text-purple-900 transition-colors"
          >
            View related records
            <ArrowRight className="w-4 h-4" />
          </button>
        )}

        {insight.action_ids.length > 0 && (
          <button
            onClick={onViewActions}
            className="inline-flex items-center gap-2 text-sm font-semibold text-indigo-700 hover:text-indigo-900 transition-colors"
          >
            View related actions
            <ArrowRight className="w-4 h-4" />
          </button>
        )}
      </div>
    </div>
  );
}
