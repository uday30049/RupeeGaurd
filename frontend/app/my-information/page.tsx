
"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useAuth } from "../../components/AuthProvider";
import {
  Search,
  Database,
  Loader2,
  CheckCircle2,
  Clock,
  RefreshCw,
  FileText,
  AlertCircle,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Sparkles,
  Trash2,
} from "lucide-react";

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

type FilterType = "all" | "pending" | "confirmed";

const RECORDS_PER_PAGE = 8;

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
        return formatted ? `${formatLabel(nestedKey)}: ${formatted}` : "";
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

function getStatusLabel(status: string): string {
  return status === "confirmed" ? "Verified" : "Needs review";
}

/**
 * Returns the record creation timestamp.
 *
 * First preference: created_at.
 * Fallback: timestamp embedded in MongoDB ObjectId.
 */
function getRecordTimestamp(record: RecordItem): number {
  if (record.created_at) {
    const parsedDate = new Date(record.created_at).getTime();

    if (Number.isFinite(parsedDate)) {
      return parsedDate;
    }
  }

  // MongoDB ObjectIds contain their creation timestamp
  // in the first 8 hexadecimal characters.
  if (/^[a-fA-F0-9]{24}$/.test(record._id)) {
    const timestamp = Number.parseInt(record._id.substring(0, 8), 16);

    if (Number.isFinite(timestamp)) {
      return timestamp * 1000;
    }
  }

  return 0;
}

/**
 * Sort newest records first.
 * ObjectId is used as a secondary tie-breaker.
 */
function sortRecordsNewestFirst(records: RecordItem[]): RecordItem[] {
  return [...records].sort((a, b) => {
    const timestampDifference =
      getRecordTimestamp(b) - getRecordTimestamp(a);

    if (timestampDifference !== 0) {
      return timestampDifference;
    }

    return b._id.localeCompare(a._id);
  });
}

export default function MyInformationPage() {
  const { apiFetch } = useAuth();

  const [records, setRecords] = useState<RecordItem[]>([]);
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState<FilterType>("all");
  const [currentPage, setCurrentPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [updatingId, setUpdatingId] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [targetRecordId, setTargetRecordId] = useState<string | null>(null);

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
      const response = await apiFetch("/api/records");

      if (!response.ok) {
        throw new Error("Unable to fetch saved information.");
      }

      const data = await response.json();

      const fetchedRecords: RecordItem[] = Array.isArray(data)
        ? data
        : data.records || [];

      const visibleRecords = fetchedRecords.filter(
        (record) => record.verification_status !== "rejected"
      );

      const sortedRecords = sortRecordsNewestFirst(visibleRecords);

      setRecords(sortedRecords);
    } catch (err) {
      console.error("Fetch records error:", err);

      setError(
        err instanceof Error
          ? err.message
          : "Something went wrong while loading records."
      );
    } finally {
      setLoading(false);
    }
  }, [apiFetch]);

  useEffect(() => {
    fetchRecords();
  }, [fetchRecords]);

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

  const totalPages = Math.max(
    1,
    Math.ceil(filteredRecords.length / RECORDS_PER_PAGE)
  );

  const paginatedRecords = useMemo(() => {
    const startIndex = (currentPage - 1) * RECORDS_PER_PAGE;

    return filteredRecords.slice(
      startIndex,
      startIndex + RECORDS_PER_PAGE
    );
  }, [filteredRecords, currentPage]);

  // Scroll to the top of the records section when the page changes.
  useEffect(() => {
    const recordsSection = document.getElementById("records-section");

    recordsSection?.scrollIntoView({
      behavior: "smooth",
      block: "start",
    });
  }, [currentPage]);

  const startRecord =
    filteredRecords.length === 0
      ? 0
      : (currentPage - 1) * RECORDS_PER_PAGE + 1;

  const endRecord = Math.min(
    currentPage * RECORDS_PER_PAGE,
    filteredRecords.length
  );

  const handleSearchChange = (value: string) => {
    setSearch(value);
    setCurrentPage(1);
  };

  const handleFilterChange = (value: FilterType) => {
    setFilter(value);
    setCurrentPage(1);
  };

  useEffect(() => {
    if (currentPage > totalPages) {
      setCurrentPage(totalPages);
    }
  }, [currentPage, totalPages]);

  useEffect(() => {
    if (loading || !targetRecordId || filteredRecords.length === 0) {
      return;
    }

    const targetIndex = filteredRecords.findIndex(
      (record) => record._id === targetRecordId
    );

    if (targetIndex === -1) return;

    const targetPage =
      Math.floor(targetIndex / RECORDS_PER_PAGE) + 1;

    setCurrentPage(targetPage);
  }, [loading, targetRecordId, filteredRecords]);

  useEffect(() => {
    if (
      loading ||
      !targetRecordId ||
      !paginatedRecords.some(
        (record) => record._id === targetRecordId
      )
    ) {
      return;
    }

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
  }, [loading, targetRecordId, paginatedRecords]);

  const handleReview = async (
    recordId: string,
    action: "confirm" | "reject"
  ) => {
    setUpdatingId(recordId);
    setError("");

    try {
      const response =
        action === "reject"
          ? await apiFetch(`/api/records/${recordId}`, {
              method: "DELETE",
            })
          : await apiFetch(`/api/records/${recordId}/review`, {
              method: "PATCH",
              headers: {
                "Content-Type": "application/json",
              },
              body: JSON.stringify({ action: "confirm" }),
            });

      if (!response.ok) {
        let message = "Unable to update information.";

        try {
          const data = await response.json();
          message = data.detail || message;
        } catch {
          // Keep the fallback message.
        }

        throw new Error(message);
      }

      await fetchRecords();
    } catch (err) {
      console.error("Review action error:", err);

      setError(
        err instanceof Error
          ? err.message
          : "Unable to update this record."
      );
    } finally {
      setUpdatingId(null);
    }
  };

  const counts = {
    all: records.length,
    pending: records.filter(
      (r) => getVerificationStatus(r) === "pending"
    ).length,
    confirmed: records.filter(
      (r) => getVerificationStatus(r) === "confirmed"
    ).length,
  };

  const getStatusStyle = (status: string) => {
    return status === "confirmed"
      ? "bg-green-100 text-green-700"
      : "bg-amber-100 text-amber-700";
  };

  const getStatusIcon = (status: string) => {
    return status === "confirmed" ? (
      <CheckCircle2 className="w-4 h-4" />
    ) : (
      <Clock className="w-4 h-4" />
    );
  };

  const highlightedRecordExists =
    targetRecordId &&
    records.some((record) => record._id === targetRecordId);

  return (
    <div className="max-w-6xl mx-auto space-y-8">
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

      <div className="grid grid-cols-2 lg:grid-cols-3 gap-4">
        {[
          { label: "Total Records", value: counts.all },
          { label: "Needs Review", value: counts.pending },
          { label: "Verified", value: counts.confirmed },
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

      <div className="bg-white border border-slate-200 rounded-xl p-4 space-y-4">
        <div className="relative">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-400" />

          <input
            value={search}
            onChange={(e) => handleSearchChange(e.target.value)}
            placeholder="Search your saved information..."
            className="w-full border border-slate-300 rounded-lg pl-10 pr-4 py-3 text-sm focus:outline-none focus:ring-2 focus:ring-purple-500"
          />
        </div>

        <div className="flex flex-wrap gap-2">
          {(
            [
              ["all", "All"],
              ["pending", "Needs review"],
              ["confirmed", "Verified"],
            ] as [FilterType, string][]
          ).map(([value, label]) => (
            <button
              key={value}
              onClick={() => handleFilterChange(value)}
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

      {error && (
        <div className="flex items-start gap-2 p-4 rounded-lg bg-red-50 border border-red-200 text-red-700 text-sm">
          <AlertCircle className="w-5 h-5 shrink-0" />
          {error}
        </div>
      )}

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
        <div
          id="records-section"
          className="space-y-4 scroll-mt-6"
        >
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
            <p className="text-sm text-slate-500">
              Showing{" "}
              <span className="font-semibold text-slate-700">
                {startRecord}-{endRecord}
              </span>{" "}
              of{" "}
              <span className="font-semibold text-slate-700">
                {filteredRecords.length}
              </span>{" "}
              matching records
            </p>

            <p className="text-xs text-slate-400">
              Page {currentPage} of {totalPages}
            </p>
          </div>

          {paginatedRecords.map((record) => {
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
                    className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold shrink-0 ${getStatusStyle(
                      verificationStatus
                    )}`}
                  >
                    {getStatusIcon(verificationStatus)}
                    {getStatusLabel(verificationStatus)}
                  </span>
                </div>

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

                {verificationStatus === "pending" && (
                  <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 border-t border-slate-100 pt-4">
                    <p className="text-xs text-slate-500">
                      Is this information accurate?
                    </p>

                    <div className="flex flex-wrap justify-end gap-2">
                      <button
                        onClick={() =>
                          handleReview(record._id, "reject")
                        }
                        disabled={isUpdating}
                        className="inline-flex items-center gap-2 px-4 py-2 rounded-lg border border-slate-200 text-slate-600 text-sm font-medium hover:bg-slate-50 disabled:opacity-50"
                      >
                        {isUpdating ? (
                          <Loader2 className="w-4 h-4 animate-spin" />
                        ) : (
                          <Trash2 className="w-4 h-4" />
                        )}
                        Don't keep this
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
                        Looks correct
                      </button>
                    </div>
                  </div>
                )}

                {isUpdating && (
                  <p className="text-xs text-slate-400 text-right">
                    Updating information...
                  </p>
                )}
              </div>
            );
          })}

          {totalPages > 1 && (
            <div className="flex flex-col sm:flex-row items-center justify-between gap-4 bg-white border border-slate-200 rounded-xl px-4 py-4">
              <p className="text-sm text-slate-500">
                Page{" "}
                <span className="font-semibold text-slate-800">
                  {currentPage}
                </span>{" "}
                of{" "}
                <span className="font-semibold text-slate-800">
                  {totalPages}
                </span>
              </p>

              <div className="flex items-center gap-2">
                <button
                  onClick={() =>
                    setCurrentPage((page) => Math.max(1, page - 1))
                  }
                  disabled={currentPage === 1}
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-300 text-sm font-medium text-slate-600 hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed"
                >
                  <ChevronLeft className="w-4 h-4" />
                  Previous
                </button>

                <div className="flex items-center gap-1">
                  {Array.from(
                    { length: totalPages },
                    (_, index) => index + 1
                  ).map((page) => (
                    <button
                      key={page}
                      onClick={() => setCurrentPage(page)}
                      aria-label={`Go to page ${page}`}
                      aria-current={
                        currentPage === page ? "page" : undefined
                      }
                      className={`w-9 h-9 rounded-lg text-sm font-medium transition-colors ${
                        currentPage === page
                          ? "bg-purple-600 text-white"
                          : "text-slate-600 hover:bg-slate-100"
                      }`}
                    >
                      {page}
                    </button>
                  ))}
                </div>

                <button
                  onClick={() =>
                    setCurrentPage((page) =>
                      Math.min(totalPages, page + 1)
                    )
                  }
                  disabled={currentPage === totalPages}
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-300 text-sm font-medium text-slate-600 hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed"
                >
                  Next
                  <ChevronRight className="w-4 h-4" />
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
