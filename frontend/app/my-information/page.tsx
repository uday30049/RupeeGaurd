
"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Search,
  Database,
  Loader2,
  CheckCircle2,
  XCircle,
  Clock,
  RefreshCw,
  FileText,
  AlertCircle,
  ChevronDown,
  Sparkles,
} from "lucide-react";

const API_URL = (
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"
).replace(/\/$/, "");

interface RecordItem {
  _id: string;
  source_id?: string;
  title: string;
  type: string;
  status: string;
  verification_status?: string;
  attributes?: Record<string, unknown>;
  uncertain_fields?: string[];
  created_at?: string;
}

type FilterType = "all" | "pending" | "confirmed" | "rejected";

const HIDDEN_FIELD_PATTERN =
  /^(id|_id|source_id|record_id|user_id|uuid|embedding|metadata|raw_text|extracted_text|file_data|content|confidence_score|internal_id|created_at|updated_at)$/i;

const IMPORTANT_FIELD_SCORES: Record<string, number> = {
  name: 10,
  product_name: 10,
  item_name: 10,
  title: 10,
  brand: 9,
  model: 9,
  amount: 10,
  price: 10,
  purchase_price: 10,
  total_amount: 10,
  date: 10,
  purchase_date: 10,
  due_date: 10,
  deadline: 10,
  appointment_date: 10,
  warranty: 9,
  warranty_period: 9,
  warranty_expiry: 10,
  seller: 9,
  merchant: 9,
  store: 8,
  vendor: 8,
  company: 8,
  location: 8,
  venue: 8,
  time: 8,
  appointment_time: 8,
  payment_method: 7,
  status: 7,
  phone: 6,
  email: 6,
  model_number: 7,
  serial_number: 6,
  rating: 7,
  genre: 7,
  platform: 7,
  category: 7,
  description: 6,
  recommendation: 7,
  reminder: 8,
};

function formatLabel(key: string): string {
  return key
    .replace(/([a-z])([A-Z])/g, "$1 $2")
    .replace(/[_-]+/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .replace(/\b\w/g, (char) => char.toUpperCase());
}

function formatValue(value: unknown, key = ""): string {
  if (value === null || value === undefined) return "";

  if (typeof value === "boolean") {
    return value ? "Yes" : "No";
  }

  if (Array.isArray(value)) {
    return value
      .map((item) => formatValue(item))
      .filter(Boolean)
      .join(", ");
  }

  if (typeof value === "object") {
    return Object.entries(value as Record<string, unknown>)
      .map(([nestedKey, nestedValue]) => {
        const formatted = formatValue(nestedValue, nestedKey);
        return formatted
          ? `${formatLabel(nestedKey)}: ${formatted}`
          : "";
      })
      .filter(Boolean)
      .join(" · ");
  }

  if (typeof value === "number") {
    if (/price|amount|cost|total|paid|budget|fee/i.test(key)) {
      return new Intl.NumberFormat("en-IN", {
        style: "currency",
        currency: "INR",
        maximumFractionDigits: 2,
      }).format(value);
    }

    return value.toLocaleString("en-IN");
  }

  const stringValue = String(value).trim();

  if (!stringValue) return "";

  if (
    /date|expiry|deadline|due/i.test(key) &&
    /^\d{4}-\d{2}-\d{2}(?:T.*)?$/.test(stringValue)
  ) {
    const datePart = stringValue.slice(0, 10);
    const [year, month, day] = datePart.split("-").map(Number);
    const date = new Date(year, month - 1, day);

    if (!Number.isNaN(date.getTime())) {
      return date.toLocaleDateString("en-IN", {
        day: "numeric",
        month: "short",
        year: "numeric",
      });
    }
  }

  return stringValue;
}

function getDisplayEntries(attributes?: Record<string, unknown>) {
  if (!attributes) return { primary: [], additional: [] };

  const entries = Object.entries(attributes)
    .filter(([key, value]) => {
      return (
        !HIDDEN_FIELD_PATTERN.test(key) &&
        value !== null &&
        value !== undefined &&
        formatValue(value, key) !== ""
      );
    })
    .map(([key, value], index) => ({
      key,
      value: formatValue(value, key),
      score:
        IMPORTANT_FIELD_SCORES[key.toLowerCase()] ??
        (/date|price|amount|warranty|deadline|seller|merchant|product|appointment/i.test(
          key
        )
          ? 7
          : 1),
      index,
    }));

  const sorted = [...entries].sort(
    (a, b) => b.score - a.score || a.index - b.index
  );

  return {
    primary: sorted.slice(0, 6),
    additional: sorted.slice(6).sort((a, b) => a.index - b.index),
  };
}

export default function MyInformationPage() {
  const [records, setRecords] = useState<RecordItem[]>([]);
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState<FilterType>("all");
  const [loading, setLoading] = useState(true);
  const [updatingId, setUpdatingId] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [targetRecordId, setTargetRecordId] = useState<string | null>(null);

  // Read the record ID passed from Personal Insights.
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const recordId = params.get("recordId");

    if (recordId) {
      setTargetRecordId(recordId);
    }
  }, []);

  const fetchRecords = useCallback(async () => {
    setLoading(true);
    setError("");

    try {
      const response = await fetch(`${API_URL}/api/records`);

      if (!response.ok) {
        throw new Error("Unable to fetch saved information.");
      }

      const data = await response.json();

      setRecords(Array.isArray(data) ? data : data.records || []);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Something went wrong while loading records."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchRecords();
  }, [fetchRecords]);

  // Scroll to the selected record after records have loaded.
  useEffect(() => {
    if (loading || !targetRecordId || records.length === 0) return;

    const recordExists = records.some(
      (record) => record._id === targetRecordId
    );

    if (!recordExists) return;

    const timer = window.setTimeout(() => {
      const element = document.getElementById(
        `record-${targetRecordId}`
      );

      element?.scrollIntoView({
        behavior: "smooth",
        block: "center",
      });
    }, 300);

    return () => window.clearTimeout(timer);
  }, [loading, targetRecordId, records]);

  const handleReview = async (
    recordId: string,
    action: "confirm" | "reject"
  ) => {
    setUpdatingId(recordId);
    setError("");

    try {
      const response = await fetch(
        `${API_URL}/api/records/${recordId}/review`,
        {
          method: "PATCH",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({ action }),
        }
      );

      if (!response.ok) {
        const data = await response.json();
        throw new Error(data.detail || "Unable to update record.");
      }

      await fetchRecords();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to update this record."
      );
    } finally {
      setUpdatingId(null);
    }
  };

  const getVerificationStatus = (record: RecordItem) => {
    return record.verification_status || "pending";
  };

  const filteredRecords = useMemo(() => {
    return records.filter((record) => {
      const verificationStatus = getVerificationStatus(record);

      const matchesFilter =
        filter === "all" || verificationStatus === filter;

      const searchableText = [
        record.title,
        record.type,
        record.status,
        JSON.stringify(record.attributes || {}),
      ]
        .join(" ")
        .toLowerCase();

      const matchesSearch = searchableText.includes(
        search.toLowerCase().trim()
      );

      return matchesFilter && matchesSearch;
    });
  }, [records, search, filter]);

  const counts = {
    all: records.length,
    pending: records.filter(
      (r) => getVerificationStatus(r) === "pending"
    ).length,
    confirmed: records.filter(
      (r) => getVerificationStatus(r) === "confirmed"
    ).length,
    rejected: records.filter(
      (r) => getVerificationStatus(r) === "rejected"
    ).length,
  };

  const getStatusStyle = (status: string) => {
    switch (status) {
      case "confirmed":
        return "bg-green-100 text-green-700";
      case "rejected":
        return "bg-red-100 text-red-700";
      default:
        return "bg-amber-100 text-amber-700";
    }
  };

  const getStatusIcon = (status: string) => {
    switch (status) {
      case "confirmed":
        return <CheckCircle2 className="w-4 h-4" />;
      case "rejected":
        return <XCircle className="w-4 h-4" />;
      default:
        return <Clock className="w-4 h-4" />;
    }
  };

  const highlightedRecordExists =
    targetRecordId &&
    records.some((record) => record._id === targetRecordId);

  return (
    <div className="max-w-6xl mx-auto space-y-8">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-purple-600 mb-2">
            <Database className="w-5 h-5" />
            <span className="text-sm font-semibold">
              YOUR KNOWLEDGE BASE
            </span>
          </div>

          <h1 className="text-3xl font-bold text-slate-900">
            My Information
          </h1>

          <p className="text-slate-500 mt-2">
            Everything your personal assistant has remembered.
          </p>
        </div>

        <button
          onClick={fetchRecords}
          disabled={loading}
          className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg border border-slate-300 bg-white text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
        >
          <RefreshCw
            className={`w-4 h-4 ${loading ? "animate-spin" : ""}`}
          />
          Refresh
        </button>
      </div>

      {/* Insight navigation notice */}
      {targetRecordId && (
        <div className="flex items-start gap-3 p-4 rounded-xl bg-purple-50 border border-purple-200">
          <Sparkles className="w-5 h-5 text-purple-600 shrink-0 mt-0.5" />

          <div>
            <p className="text-sm font-semibold text-purple-900">
              Opened from Personal Insights
            </p>

            <p className="text-sm text-purple-700 mt-1">
              {highlightedRecordExists
                ? "The related record is highlighted below."
                : loading
                  ? "Finding the related record..."
                  : "The requested record was not found in your information."}
            </p>
          </div>
        </div>
      )}

      {/* Summary cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { label: "Total Records", value: counts.all },
          { label: "Pending Review", value: counts.pending },
          { label: "Confirmed", value: counts.confirmed },
          { label: "Rejected", value: counts.rejected },
        ].map((item) => (
          <div
            key={item.label}
            className="bg-white border border-slate-200 rounded-xl p-5"
          >
            <p className="text-sm text-slate-500">{item.label}</p>

            <p className="text-2xl font-bold text-slate-900 mt-2">
              {item.value}
            </p>
          </div>
        ))}
      </div>

      {/* Search and filters */}
      <div className="bg-white border border-slate-200 rounded-xl p-4 space-y-4">
        <div className="relative">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-400" />

          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search your saved information..."
            className="w-full border border-slate-300 rounded-lg pl-10 pr-4 py-3 text-sm focus:outline-none focus:ring-2 focus:ring-purple-500"
          />
        </div>

        <div className="flex flex-wrap gap-2">
          {(
            [
              ["all", "All"],
              ["pending", "Pending"],
              ["confirmed", "Confirmed"],
              ["rejected", "Rejected"],
            ] as [FilterType, string][]
          ).map(([value, label]) => (
            <button
              key={value}
              onClick={() => setFilter(value)}
              className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${
                filter === value
                  ? "bg-purple-600 text-white"
                  : "bg-slate-100 text-slate-600 hover:bg-slate-200"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {/* Error */}
      {error && (
        <div className="flex items-start gap-2 p-4 rounded-lg bg-red-50 border border-red-200 text-red-700 text-sm">
          <AlertCircle className="w-5 h-5 shrink-0" />
          {error}
        </div>
      )}

      {/* Records */}
      {loading ? (
        <div className="flex justify-center items-center py-20">
          <Loader2 className="w-8 h-8 animate-spin text-purple-600" />
        </div>
      ) : filteredRecords.length === 0 ? (
        <div className="bg-white border border-slate-200 rounded-xl p-12 text-center">
          <Database className="w-10 h-10 text-slate-300 mx-auto mb-4" />

          <h2 className="font-semibold text-slate-800">
            No information found
          </h2>

          <p className="text-sm text-slate-500 mt-2">
            {search
              ? "Try a different search term or filter."
              : "Start adding information and it will appear here."}
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          <p className="text-sm text-slate-500">
            Showing {filteredRecords.length} of {records.length} records
          </p>

          {filteredRecords.map((record) => {
            const verificationStatus = getVerificationStatus(record);
            const isUpdating = updatingId === record._id;
            const displayEntries = getDisplayEntries(record.attributes);
            const isHighlighted = targetRecordId === record._id;

            return (
              <div
                key={record._id}
                id={`record-${record._id}`}
                className={`bg-white border rounded-xl p-5 space-y-4 transition-all duration-500 ${
                  isHighlighted
                    ? "border-purple-500 ring-2 ring-purple-300 shadow-lg shadow-purple-100"
                    : "border-slate-200"
                }`}
              >
                {/* Highlight label */}
                {isHighlighted && (
                  <div className="flex items-center gap-2 text-purple-700 text-xs font-semibold">
                    <Sparkles className="w-4 h-4" />
                    RELATED TO YOUR INSIGHT
                  </div>
                )}

                <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
                  <div className="flex items-start gap-3 min-w-0">
                    <div className="bg-purple-50 p-2.5 rounded-lg">
                      <FileText className="w-5 h-5 text-purple-600" />
                    </div>

                    <div className="min-w-0">
                      <h2 className="font-semibold text-slate-900">
                        {record.title}
                      </h2>

                      <p className="text-xs text-slate-500 mt-1">
                        {formatLabel(record.type || "Information")}
                      </p>

                      {record.created_at && (
                        <p className="text-xs text-slate-400 mt-1">
                          Saved{" "}
                          {new Date(record.created_at).toLocaleDateString(
                            "en-IN",
                            {
                              day: "numeric",
                              month: "short",
                              year: "numeric",
                            }
                          )}
                        </p>
                      )}
                    </div>
                  </div>

                  <span
                    className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold capitalize shrink-0 ${getStatusStyle(
                      verificationStatus
                    )}`}
                  >
                    {getStatusIcon(verificationStatus)}
                    {verificationStatus}
                  </span>
                </div>

                {/* Primary attributes */}
                {displayEntries.primary.length > 0 ? (
                  <div className="grid sm:grid-cols-2 gap-3">
                    {displayEntries.primary.map((item) => (
                      <div
                        key={item.key}
                        className="rounded-lg bg-slate-50 p-3"
                      >
                        <p className="text-xs text-slate-500">
                          {formatLabel(item.key)}
                        </p>

                        <p className="text-sm font-semibold text-slate-900 mt-1 break-words">
                          {item.value}
                        </p>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-sm text-slate-500">
                    No structured details are available for this record.
                  </p>
                )}

                {/* Additional attributes */}
                {displayEntries.additional.length > 0 && (
                  <details className="group rounded-lg border border-slate-200">
                    <summary className="flex cursor-pointer list-none items-center justify-between gap-2 px-4 py-3 text-sm font-medium text-slate-600 hover:bg-slate-50">
                      Show more details

                      <ChevronDown className="w-4 h-4 transition-transform group-open:rotate-180" />
                    </summary>

                    <div className="border-t border-slate-100 px-4 py-3 space-y-3">
                      {displayEntries.additional.map((item) => (
                        <div
                          key={item.key}
                          className="flex flex-col sm:flex-row sm:justify-between gap-1 text-sm"
                        >
                          <span className="text-slate-500">
                            {formatLabel(item.key)}
                          </span>

                          <span className="text-slate-800 font-medium sm:text-right break-words">
                            {item.value}
                          </span>
                        </div>
                      ))}
                    </div>
                  </details>
                )}

                {record.uncertain_fields &&
                  record.uncertain_fields.length > 0 && (
                    <p className="text-xs text-amber-700">
                      Some extracted details may need checking.
                    </p>
                  )}

                {/* Review buttons */}
                {verificationStatus === "pending" && (
                  <div className="flex flex-wrap justify-end gap-2 border-t border-slate-100 pt-4">
                    <button
                      onClick={() =>
                        handleReview(record._id, "reject")
                      }
                      disabled={isUpdating}
                      className="inline-flex items-center gap-2 px-4 py-2 rounded-lg border border-red-200 text-red-600 text-sm font-medium hover:bg-red-50 disabled:opacity-50"
                    >
                      <XCircle className="w-4 h-4" />
                      Reject
                    </button>

                    <button
                      onClick={() =>
                        handleReview(record._id, "confirm")
                      }
                      disabled={isUpdating}
                      className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-green-600 text-white text-sm font-medium hover:bg-green-700 disabled:opacity-50"
                    >
                      {isUpdating ? (
                        <Loader2 className="w-4 h-4 animate-spin" />
                      ) : (
                        <CheckCircle2 className="w-4 h-4" />
                      )}
                      Confirm
                    </button>
                  </div>
                )}

                {isUpdating && (
                  <p className="text-xs text-slate-400 text-right">
                    Updating record...
                  </p>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
