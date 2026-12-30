
"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useAuth } from "../../components/AuthProvider";
import {
  CheckCircle2,
  Clock,
  AlertCircle,
  ListTodo,
  CalendarDays,
  Check,
  X,
  RefreshCw,
  ArrowUpRight,
  Loader2,
  CircleAlert,
} from "lucide-react";

interface Action {
  _id: string;
  title: string;
  description?: string;
  action_type?: string;
  due_date?: string | null;
  priority?: string;
  status: "suggested" | "pending" | "completed" | "dismissed";
  source_record_id?: string;
  confidence?: number;
  created_at?: string;
  updated_at?: string;
}

type FilterType = "all" | "suggested" | "pending" | "completed" | "dismissed";

const FILTERS: { label: string; value: FilterType }[] = [
  { label: "All", value: "all" },
  { label: "Suggested Actions", value: "suggested" },
  { label: "Your Actions", value: "pending" },
  { label: "Completed", value: "completed" },
  { label: "Dismissed", value: "dismissed" },
];

function formatDate(date?: string | null) {
  if (!date) return "No deadline";

  const parsed = new Date(date);

  if (Number.isNaN(parsed.getTime())) return "No deadline";

  return parsed.toLocaleDateString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

function isOverdue(action: Action) {
  if (
    !action.due_date ||
    action.status === "completed" ||
    action.status === "dismissed"
  ) {
    return false;
  }

  const due = new Date(action.due_date);

  if (Number.isNaN(due.getTime())) return false;

  const today = new Date();
  today.setHours(0, 0, 0, 0);
  due.setHours(0, 0, 0, 0);

  return due < today;
}

function getPriorityStyle(priority?: string) {
  switch ((priority || "").toLowerCase()) {
    case "high":
      return "bg-red-50 text-red-700 border-red-200";
    case "medium":
      return "bg-amber-50 text-amber-700 border-amber-200";
    case "low":
      return "bg-blue-50 text-blue-700 border-blue-200";
    default:
      return "bg-gray-50 text-gray-600 border-gray-200";
  }
}

function getStatusStyle(status: string) {
  switch (status) {
    case "suggested":
      return "bg-purple-50 text-purple-700";
    case "pending":
      return "bg-blue-50 text-blue-700";
    case "completed":
      return "bg-green-50 text-green-700";
    case "dismissed":
      return "bg-gray-100 text-gray-600";
    default:
      return "bg-gray-100 text-gray-600";
  }
}

export default function ActionsPage() {
  const { apiFetch } = useAuth();

  const [actions, setActions] = useState<Action[]>([]);
  const [activeFilter, setActiveFilter] = useState<FilterType>("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [processingId, setProcessingId] = useState<string | null>(null);

  const [highlightedActionId, setHighlightedActionId] = useState<string | null>(
    null
  );

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const actionId = params.get("actionId");

    if (actionId) {
      setHighlightedActionId(actionId);
      setActiveFilter("all");
    }
  }, []);

  const fetchActions = useCallback(async () => {
    try {
      setError("");

      const response = await apiFetch("/api/actions");

      if (!response.ok) {
        throw new Error("Failed to fetch actions.");
      }

      const data = await response.json();

      const actionList = Array.isArray(data)
        ? data
        : Array.isArray(data.actions)
          ? data.actions
          : [];

      setActions(actionList);
    } catch (err) {
      console.error("Action fetching error:", err);
      setError(
        err instanceof Error
          ? err.message
          : "Something went wrong while loading actions."
      );
    } finally {
      setLoading(false);
    }
  }, [apiFetch]);

  useEffect(() => {
    fetchActions();
  }, [fetchActions]);

  useEffect(() => {
    if (!highlightedActionId || loading || actions.length === 0) {
      return;
    }

    const targetAction = actions.find(
      (action) => action._id === highlightedActionId
    );

    if (!targetAction) return;

    const timeout = window.setTimeout(() => {
      document
        .getElementById(`action-${highlightedActionId}`)
        ?.scrollIntoView({
          behavior: "smooth",
          block: "center",
        });
    }, 300);

    return () => window.clearTimeout(timeout);
  }, [highlightedActionId, loading, actions]);

  const updateAction = async (
    actionId: string,
    operation: "confirm" | "dismiss" | "complete"
  ) => {
    try {
      setProcessingId(actionId);
      setError("");

      const response = await apiFetch(
        `/api/actions/${actionId}/${operation}`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
        }
      );

      if (!response.ok) {
        const result = await response.json().catch(() => ({}));
        throw new Error(result.detail || `Failed to ${operation} action.`);
      }

      await fetchActions();
    } catch (err) {
      console.error(`Action ${operation} error:`, err);
      setError(
        err instanceof Error
          ? err.message
          : `Unable to ${operation} action.`
      );
    } finally {
      setProcessingId(null);
    }
  };

  const counts = useMemo(() => {
    const suggested = actions.filter((a) => a.status === "suggested").length;
    const pending = actions.filter((a) => a.status === "pending").length;
    const completed = actions.filter((a) => a.status === "completed").length;
    const overdue = actions.filter(isOverdue).length;

    return { suggested, pending, completed, overdue };
  }, [actions]);

  const filteredActions = useMemo(() => {
  if (activeFilter === "all") {
    return actions.filter(
      (action) =>
        action.status === "suggested" ||
        action.status === "pending"
    );
  }

  return actions.filter((action) => action.status === activeFilter);
}, [actions, activeFilter]);

  const sortedActions = useMemo(() => {
    return [...filteredActions].sort((a, b) => {
      if (a.due_date && b.due_date) {
        return (
          new Date(a.due_date).getTime() -
          new Date(b.due_date).getTime()
        );
      }

      if (a.due_date) return -1;
      if (b.due_date) return 1;

      return (
        new Date(b.created_at || 0).getTime() -
        new Date(a.created_at || 0).getTime()
      );
    });
  }, [filteredActions]);

  const highlightedActionExists = highlightedActionId
    ? actions.some((action) => action._id === highlightedActionId)
    : false;

  return (
    <div className="min-h-screen bg-slate-50 px-4 py-8 sm:px-6 lg:px-10">
      <div className="mx-auto max-w-7xl space-y-8">
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div>
            <div className="mb-2 flex items-center gap-2 text-sm font-medium text-indigo-600">
              <ListTodo size={17} />
              Personal Assistant
            </div>

            <h1 className="text-3xl font-bold tracking-tight text-slate-900">
              Action Center
            </h1>

            <p className="mt-2 text-sm text-slate-500">
              Keep track of tasks, reminders and important follow-ups.
            </p>
          </div>

          <button
            onClick={fetchActions}
            disabled={loading}
            className="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 shadow-sm transition hover:bg-slate-100 disabled:opacity-50"
          >
            <RefreshCw size={16} className={loading ? "animate-spin" : ""} />
            Refresh
          </button>
        </div>

        {highlightedActionId && (
          <div className="flex flex-col gap-2 rounded-xl border border-indigo-200 bg-indigo-50 p-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-center gap-3">
              <AlertCircle size={19} className="shrink-0 text-indigo-600" />

              <div>
                <p className="text-sm font-semibold text-indigo-900">
                  Opened from Personal Insights
                </p>

                <p className="text-sm text-indigo-700">
                  {highlightedActionExists
                    ? "The related action is highlighted below."
                    : loading
                      ? "Finding the related action..."
                      : "The related action could not be found in your current action list."}
                </p>
              </div>
            </div>

            <button
              onClick={() => {
                setHighlightedActionId(null);
                window.history.replaceState({}, "", "/actions");
              }}
              className="self-start text-xs font-semibold text-indigo-700 hover:text-indigo-900 sm:self-center"
            >
              Clear highlight
            </button>
          </div>
        )}

        {error && (
          <div className="flex items-center gap-3 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
            <AlertCircle size={18} />
            <span>{error}</span>
          </div>
        )}

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <SummaryCard
            title="Suggested Actions"
            count={counts.suggested}
            description="Waiting for you to decide"
            icon={<ListTodo size={21} />}
            iconStyle="bg-purple-100 text-purple-700"
          />

          <SummaryCard
            title="Your Actions"
            count={counts.pending}
            description="Actions you're tracking"
            icon={<Clock size={21} />}
            iconStyle="bg-blue-100 text-blue-700"
          />

          <SummaryCard
            title="Completed"
            count={counts.completed}
            description="Successfully completed"
            icon={<CheckCircle2 size={21} />}
            iconStyle="bg-green-100 text-green-700"
          />

          <SummaryCard
            title="Overdue"
            count={counts.overdue}
            description="Past their due date"
            icon={<CircleAlert size={21} />}
            iconStyle="bg-red-100 text-red-700"
          />
        </div>

        <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
          <div className="border-b border-slate-100 p-5 sm:p-6">
            <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
              <div>
                <h2 className="text-lg font-bold text-slate-900">
                  Action Center
                </h2>

                <p className="mt-1 text-sm text-slate-500">
                  Review suggested actions or manage the ones you're tracking.
                </p>
              </div>

              <span className="text-sm font-medium text-slate-500">
                {filteredActions.length} actions
              </span>
            </div>

            <div className="mt-5 flex gap-2 overflow-x-auto pb-1">
              {FILTERS.map((filter) => (
                <button
                  key={filter.value}
                  onClick={() => setActiveFilter(filter.value)}
                  className={`whitespace-nowrap rounded-lg px-4 py-2 text-sm font-semibold transition ${
                    activeFilter === filter.value
                      ? "bg-indigo-600 text-white shadow-sm"
                      : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                  }`}
                >
                  {filter.label}
                </button>
              ))}
            </div>
          </div>

          {loading ? (
            <div className="flex min-h-64 flex-col items-center justify-center gap-3">
              <Loader2 size={30} className="animate-spin text-indigo-600" />
              <p className="text-sm text-slate-500">Loading your actions...</p>
            </div>
          ) : sortedActions.length === 0 ? (
            <div className="flex min-h-72 flex-col items-center justify-center px-6 text-center">
              <div className="mb-4 rounded-2xl bg-slate-100 p-4 text-slate-400">
                <ListTodo size={32} />
              </div>

              <h3 className="text-lg font-semibold text-slate-800">
                No actions found
              </h3>

              <p className="mt-2 max-w-sm text-sm text-slate-500">
                {activeFilter === "all"
                  ? "Your action list is empty. Add information and extract actions to get started."
                  : activeFilter === "suggested"
                    ? "There are no suggested actions waiting for your review."
                    : activeFilter === "pending"
                      ? "You're not tracking any actions right now."
                      : `You don't have any ${activeFilter} actions right now.`}
              </p>
            </div>
          ) : (
            <div className="divide-y divide-slate-100">
              {sortedActions.map((action) => {
                const overdue = isOverdue(action);
                const isProcessing = processingId === action._id;
                const isHighlighted = highlightedActionId === action._id;

                return (
                  <div
                    key={action._id}
                    id={`action-${action._id}`}
                    className={`p-5 transition sm:p-6 ${
                      isHighlighted
                        ? "border-l-4 border-indigo-500 bg-indigo-50 ring-2 ring-inset ring-indigo-200"
                        : "hover:bg-slate-50/70"
                    }`}
                  >
                    {isHighlighted && (
                      <div className="mb-4 inline-flex items-center gap-2 rounded-md bg-indigo-100 px-3 py-1.5 text-xs font-bold text-indigo-700">
                        <CheckCircle2 size={14} />
                        RELATED TO YOUR INSIGHT
                      </div>
                    )}

                    <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
                      <div className="min-w-0 flex-1">
                        <div className="mb-3 flex flex-wrap items-center gap-2">
                          <span
                            className={`rounded-md px-2.5 py-1 text-xs font-semibold capitalize ${getStatusStyle(action.status)}`}
                          >
                            {action.status === "suggested"
                              ? "Suggested"
                              : action.status === "pending"
                                ? "Tracking"
                                : action.status}
                          </span>

                          {action.priority && (
                            <span
                              className={`rounded-md border px-2.5 py-1 text-xs font-semibold capitalize ${getPriorityStyle(action.priority)}`}
                            >
                              {action.priority} priority
                            </span>
                          )}

                          {overdue && (
                            <span className="rounded-md bg-red-50 px-2.5 py-1 text-xs font-semibold text-red-700">
                              Overdue
                            </span>
                          )}
                        </div>

                        <h3 className="text-base font-bold text-slate-900">
                          {action.title}
                        </h3>

                        {action.description && (
                          <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">
                            {action.description}
                          </p>
                        )}

                        <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-slate-500">
                          {action.action_type && (
                            <span className="flex items-center gap-1.5 capitalize">
                              <ListTodo size={14} />
                              {action.action_type.replace("_", " ")}
                            </span>
                          )}

                          <span
                            className={`flex items-center gap-1.5 ${
                              overdue ? "font-semibold text-red-600" : ""
                            }`}
                          >
                            <CalendarDays size={14} />
                            {formatDate(action.due_date)}
                          </span>

                          {action.source_record_id && (
                            <Link
                              href={`/my-information?recordId=${action.source_record_id}`}
                              className="flex items-center gap-1 font-medium text-indigo-600 hover:text-indigo-800"
                            >
                              View source
                              <ArrowUpRight size={13} />
                            </Link>
                          )}
                        </div>
                      </div>

                      <div className="flex shrink-0 flex-wrap items-center gap-2 lg:justify-end">
                        {action.status === "suggested" && (
                          <>
                            <button
                              onClick={() => updateAction(action._id, "confirm")}
                              disabled={isProcessing}
                              className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-3.5 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-700 disabled:opacity-50"
                            >
                              {isProcessing ? (
                                <Loader2 size={15} className="animate-spin" />
                              ) : (
                                <Check size={15} />
                              )}
                              Track this
                            </button>

                            <button
                              onClick={() => updateAction(action._id, "dismiss")}
                              disabled={isProcessing}
                              className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3.5 py-2.5 text-sm font-semibold text-slate-600 transition hover:bg-red-50 hover:text-red-600 disabled:opacity-50"
                            >
                              <X size={15} />
                              Dismiss suggestion
                            </button>
                          </>
                        )}

                        {action.status === "pending" && (
                          <button
                            onClick={() => updateAction(action._id, "complete")}
                            disabled={isProcessing}
                            className="inline-flex items-center gap-2 rounded-lg bg-green-600 px-3.5 py-2.5 text-sm font-semibold text-white transition hover:bg-green-700 disabled:opacity-50"
                          >
                            {isProcessing ? (
                              <Loader2 size={15} className="animate-spin" />
                            ) : (
                              <CheckCircle2 size={15} />
                            )}
                            Complete
                          </button>
                        )}

                        {action.status === "completed" && (
                          <span className="inline-flex items-center gap-2 rounded-lg bg-green-50 px-3.5 py-2.5 text-sm font-semibold text-green-700">
                            <CheckCircle2 size={16} />
                            Completed
                          </span>
                        )}

                        {action.status === "dismissed" && (
                          <span className="inline-flex items-center gap-2 rounded-lg bg-slate-100 px-3.5 py-2.5 text-sm font-semibold text-slate-500">
                            <X size={16} />
                            Dismissed
                          </span>
                        )}
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <p className="text-center text-xs text-slate-400">
          You decide which AI-generated suggestions to track. Nothing becomes an active action without your approval.
        </p>
      </div>
    </div>
  );
}

function SummaryCard({
  title,
  count,
  description,
  icon,
  iconStyle,
}: {
  title: string;
  count: number;
  description: string;
  icon: React.ReactNode;
  iconStyle: string;
}) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex items-center justify-between">
        <div>
          <p className="text-sm font-medium text-slate-500">{title}</p>
          <h3 className="mt-2 text-3xl font-bold tracking-tight text-slate-900">
            {count}
          </h3>
        </div>

        <div className={`rounded-xl p-3 ${iconStyle}`}>
          {icon}
        </div>
      </div>

      <p className="mt-3 text-xs text-slate-500">{description}</p>
    </div>
  );
}
