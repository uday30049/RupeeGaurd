
"use client";

import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../components/AuthProvider";
import {
  Sparkles,
  Save,
  Loader2,
  CheckCircle2,
  AlertCircle,
  FileText,
  Lightbulb,
  Upload,
  Image as ImageIcon,
  ChevronDown,
  Mail,
  RefreshCw,
  X,
} from "lucide-react";

interface ExtractedRecord {
  title?: string;
  type?: string;
  status?: string;
  verification_status?: string;
  attributes?: Record<string, unknown>;
  uncertain_fields?: string[];
}

interface GmailSyncResult {
  status?: string;
  total_fetched?: number;
  imported?: number;
  actions_extraction_failed?: number;
  filtered?: number;
  skipped?: number;
  failed?: number;
  message?: string;
}

type InputMode = "note" | "file";
type ToastType = "success" | "error";

interface Toast {
  type: ToastType;
  message: string;
}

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

export default function AddInformationPage() {
  const { apiFetch } = useAuth();

  const [mode, setMode] = useState<InputMode>("note");
  const [content, setContent] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(false);
  const [successMessage, setSuccessMessage] = useState("");
  const [record, setRecord] = useState<ExtractedRecord | null>(null);

  const [toast, setToast] = useState<Toast | null>(null);

  const [gmailConnected, setGmailConnected] = useState<boolean | null>(null);
  const [gmailLoading, setGmailLoading] = useState(true);
  const [gmailConnecting, setGmailConnecting] = useState(false);
  const [gmailSyncing, setGmailSyncing] = useState(false);
  const [gmailError, setGmailError] = useState("");
  const [gmailResult, setGmailResult] =
    useState<GmailSyncResult | null>(null);

  useEffect(() => {
    if (!toast) return;

    const timeout = window.setTimeout(() => {
      setToast(null);
    }, 4000);

    return () => window.clearTimeout(timeout);
  }, [toast]);

  const showToast = (type: ToastType, message: string) => {
    setToast({ type, message });
  };

  const generateTitle = (text: string) => {
    const cleaned = text.trim().replace(/\s+/g, " ");

    if (!cleaned) return "Quick Note";

    return cleaned.length > 60
      ? `${cleaned.substring(0, 57)}...`
      : cleaned;
  };

  const resetResult = () => {
    setError("");
    setSuccess(false);
    setSuccessMessage("");
    setRecord(null);
  };

  const checkGmailStatus = useCallback(async () => {
    setGmailLoading(true);
    setGmailError("");

    try {
      const response = await apiFetch("/api/gmail/status", {
        cache: "no-store",
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || data.message || "Unable to check Gmail status."
        );
      }

      setGmailConnected(Boolean(data.connected));
    } catch (err) {
      setGmailError(
        err instanceof Error
          ? err.message
          : "Unable to check Gmail connection."
      );
      setGmailConnected(null);
    } finally {
      setGmailLoading(false);
    }
  }, [apiFetch]);

  useEffect(() => {
    checkGmailStatus();
  }, [checkGmailStatus]);

  const handleGmailConnect = async () => {
    setGmailConnecting(true);
    setGmailError("");

    try {
      const response = await apiFetch("/api/gmail/connect");

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || data.message || "Unable to connect Gmail."
        );
      }

      if (!data.authorization_url) {
        throw new Error("Google authorization URL was not returned.");
      }

      window.location.assign(data.authorization_url);
    } catch (err) {
      const message =
        err instanceof Error
          ? err.message
          : "Unable to start Gmail connection.";

      setGmailError(message);
      showToast("error", message);
      setGmailConnecting(false);
    }
  };

  const handleGmailSync = async () => {
    setGmailSyncing(true);
    setGmailError("");
    setGmailResult(null);

    try {
      const response = await apiFetch("/api/gmail/sync", {
        method: "POST",
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || data.message || "Gmail sync failed."
        );
      }

      setGmailResult(data);
      showToast(
        "success",
        data.message || "Gmail sync completed successfully."
      );
    } catch (err) {
      const message =
        err instanceof Error
          ? err.message
          : "Unable to sync Gmail. Please try again.";

      setGmailError(message);
      showToast("error", message);
    } finally {
      setGmailSyncing(false);
    }
  };

  const handleSave = async () => {
    if (!content.trim()) {
      setError("Please enter some information before saving.");
      showToast("error", "Please enter some information before saving.");
      return;
    }

    setLoading(true);
    resetResult();

    try {
      const response = await apiFetch("/api/sources", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          title: generateTitle(content),
          content: content.trim(),
        }),
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || data.message || "Unable to save information."
        );
      }

      setRecord(data.extraction || null);
      setSuccess(true);
      setSuccessMessage(data.message || "Information saved successfully.");
      setContent("");

      showToast("success", "Information added successfully!");
    } catch (err) {
      const message =
        err instanceof Error
          ? err.message
          : "Something went wrong. Please try again.";

      setError(message);
      showToast("error", message);
    } finally {
      setLoading(false);
    }
  };

  const handleUpload = async () => {
    if (!selectedFile) {
      setError("Please select a file before uploading.");
      showToast("error", "Please select a file before uploading.");
      return;
    }

    if (selectedFile.size > 10 * 1024 * 1024) {
      setError("File size must not exceed 10 MB.");
      showToast("error", "File size must not exceed 10 MB.");
      return;
    }

    setLoading(true);
    resetResult();

    try {
      const formData = new FormData();
      formData.append("file", selectedFile);

      const response = await apiFetch("/api/sources/upload", {
        method: "POST",
        body: formData,
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || data.message || "Unable to upload file."
        );
      }

      setRecord(data.extraction || null);
      setSuccess(true);
      setSuccessMessage(data.message || "File uploaded successfully.");
      setSelectedFile(null);

      showToast("success", "File added successfully!");
    } catch (err) {
      const message =
        err instanceof Error
          ? err.message
          : "Something went wrong. Please try again.";

      setError(message);
      showToast("error", message);
    } finally {
      setLoading(false);
    }
  };

  const handleModeChange = (nextMode: InputMode) => {
    setMode(nextMode);
    resetResult();
    setError("");
  };

  const isSupportedFile = (file: File) => {
    const extension = file.name.split(".").pop()?.toLowerCase();

    return ["pdf", "jpg", "jpeg", "png", "webp"].includes(
      extension || ""
    );
  };

  const displayEntries = getDisplayEntries(record?.attributes);

  return (
    <div className="relative max-w-4xl mx-auto space-y-8">
      {toast && (
        <div
          role={toast.type === "error" ? "alert" : "status"}
          className={`fixed right-4 top-5 z-[100] flex w-[calc(100%-2rem)] max-w-sm items-start gap-3 rounded-xl border p-4 shadow-xl sm:right-6 ${
            toast.type === "success"
              ? "border-green-200 bg-white"
              : "border-red-200 bg-white"
          }`}
        >
          <div
            className={`mt-0.5 shrink-0 rounded-full p-1.5 ${
              toast.type === "success"
                ? "bg-green-100 text-green-600"
                : "bg-red-100 text-red-600"
            }`}
          >
            {toast.type === "success" ? (
              <CheckCircle2 className="h-5 w-5" />
            ) : (
              <AlertCircle className="h-5 w-5" />
            )}
          </div>

          <div className="min-w-0 flex-1">
            <p
              className={`text-sm font-semibold ${
                toast.type === "success"
                  ? "text-green-800"
                  : "text-red-800"
              }`}
            >
              {toast.type === "success" ? "Success" : "Couldn't complete"}
            </p>
            <p className="mt-1 text-sm text-slate-600 break-words">
              {toast.message}
            </p>
          </div>

          <button
            type="button"
            onClick={() => setToast(null)}
            aria-label="Close notification"
            className="shrink-0 rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      )}

      <div>
        <div className="flex items-center gap-2 text-purple-600 mb-2">
          <Sparkles className="w-5 h-5" />
          <span className="text-sm font-semibold">
            PERSONAL KNOWLEDGE BASE
          </span>
        </div>

        <h1 className="text-3xl font-bold text-slate-900">
          Add Information
        </h1>

        <p className="text-slate-500 mt-2">
          Save anything you want your personal assistant to remember.
          Write naturally or upload a document or image.
        </p>
      </div>

      <div className="bg-white border border-slate-200 rounded-2xl p-6 shadow-sm space-y-5">
        <div className="flex items-start justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="rounded-xl bg-red-50 p-3">
              <Mail className="w-6 h-6 text-red-500" />
            </div>

            <div>
              <h2 className="text-lg font-semibold text-slate-900">
                Connect Gmail
              </h2>
              <p className="text-sm text-slate-500 mt-1">
                Import emails and let Recall organize important
                information, deadlines, and follow-ups.
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={checkGmailStatus}
            disabled={gmailLoading}
            title="Refresh Gmail connection status"
            className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-800 disabled:opacity-50"
          >
            <RefreshCw
              className={`w-4 h-4 ${gmailLoading ? "animate-spin" : ""}`}
            />
          </button>
        </div>

        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 rounded-xl bg-slate-50 border border-slate-100 p-4">
          <div className="flex items-center gap-2">
            <span
              className={`h-2.5 w-2.5 rounded-full ${
                gmailConnected
                  ? "bg-green-500"
                  : gmailConnected === false
                    ? "bg-slate-400"
                    : "bg-amber-400"
              }`}
            />

            <div>
              <p className="text-sm font-semibold text-slate-800">
                {gmailLoading
                  ? "Checking connection..."
                  : gmailConnected === true
                    ? "Gmail connected"
                    : gmailConnected === false
                      ? "Gmail not connected"
                      : "Connection status unavailable"}
              </p>

              <p className="text-xs text-slate-500 mt-0.5">
                {gmailConnected
                  ? "Your Gmail account is ready to sync."
                  : "Connect your Google account to import emails."}
              </p>
            </div>
          </div>

          {gmailConnected ? (
            <button
              type="button"
              onClick={handleGmailSync}
              disabled={gmailSyncing || gmailLoading}
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-purple-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-purple-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
            >
              {gmailSyncing ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  Syncing emails...
                </>
              ) : (
                <>
                  <RefreshCw className="w-4 h-4" />
                  Sync Gmail
                </>
              )}
            </button>
          ) : (
            <button
              type="button"
              onClick={handleGmailConnect}
              disabled={gmailConnecting || gmailLoading}
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-slate-900 px-5 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
            >
              {gmailConnecting ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  Connecting...
                </>
              ) : (
                <>
                  <Mail className="w-4 h-4" />
                  Connect Gmail
                </>
              )}
            </button>
          )}
        </div>

        {gmailError && (
          <div className="flex items-start gap-2 rounded-lg bg-red-50 border border-red-200 p-3 text-sm text-red-700">
            <AlertCircle className="w-5 h-5 shrink-0" />
            <p>{gmailError}</p>
          </div>
        )}

        {gmailResult && (
          <div className="rounded-xl border border-green-200 bg-green-50/70 p-4 space-y-4">
            <div className="flex items-center gap-2">
              <CheckCircle2 className="w-5 h-5 text-green-600" />
              <div>
                <p className="text-sm font-semibold text-green-800">
                  Gmail sync completed
                </p>
                <p className="text-xs text-green-700 mt-0.5">
                  {gmailResult.message || "Your emails have been processed."}
                </p>
              </div>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              {[
                { label: "Imported", value: gmailResult.imported },
                { label: "Skipped", value: gmailResult.skipped },
                { label: "Filtered", value: gmailResult.filtered },
                { label: "Failed", value: gmailResult.failed },
              ].map((item) => (
                <div
                  key={item.label}
                  className="rounded-lg bg-white border border-green-100 p-3"
                >
                  <p className="text-xs text-slate-500">{item.label}</p>
                  <p className="text-xl font-bold text-slate-900 mt-1">
                    {item.value ?? 0}
                  </p>
                </div>
              ))}
            </div>

            <p className="text-xs text-slate-500">
              {gmailResult.total_fetched ?? 0} emails fetched.
              {" "}
              {gmailResult.actions_extraction_failed ?? 0} action
              extraction failures.
            </p>
          </div>
        )}

        <p className="text-xs text-slate-400">
          Each sync checks your latest 20 emails. Previously imported
          emails are skipped automatically.
        </p>
      </div>

      <div className="inline-flex rounded-xl bg-slate-100 p-1">
        <button
          type="button"
          onClick={() => handleModeChange("note")}
          className={`flex items-center gap-2 rounded-lg px-5 py-2.5 text-sm font-semibold transition-colors ${
            mode === "note"
              ? "bg-white text-purple-700 shadow-sm"
              : "text-slate-500 hover:text-slate-800"
          }`}
        >
          <FileText className="w-4 h-4" />
          Write a note
        </button>

        <button
          type="button"
          onClick={() => handleModeChange("file")}
          className={`flex items-center gap-2 rounded-lg px-5 py-2.5 text-sm font-semibold transition-colors ${
            mode === "file"
              ? "bg-white text-purple-700 shadow-sm"
              : "text-slate-500 hover:text-slate-800"
          }`}
        >
          <Upload className="w-4 h-4" />
          Upload a file
        </button>
      </div>

      <div className="bg-white border border-slate-200 rounded-2xl p-6 shadow-sm space-y-5">
        {mode === "note" ? (
          <div>
            <label
              htmlFor="information"
              className="block text-sm font-semibold text-slate-800 mb-2"
            >
              What would you like to save?
            </label>

            <textarea
              id="information"
              value={content}
              onChange={(e) => {
                setContent(e.target.value);
                resetResult();
                setError("");
              }}
              placeholder={
                "Example:\n\nI bought a Lenovo laptop for ₹65,000 last month. It has a two-year warranty.\n\nOr:\n\nMy friend recommended the movie Interstellar. I want to watch it sometime."
              }
              rows={9}
              className="w-full resize-y rounded-xl border border-slate-300 p-4 text-sm text-slate-800 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-purple-500 focus:border-transparent"
            />

            <p className="text-xs text-slate-400 mt-2">
              No special format needed. Write notes, plans, purchases,
              recommendations, appointments, or anything useful.
            </p>
          </div>
        ) : (
          <div className="space-y-4">
            <div>
              <h2 className="text-sm font-semibold text-slate-800">
                Upload your document or image
              </h2>

              <p className="text-xs text-slate-500 mt-1">
                Upload invoices, receipts, screenshots, documents,
                certificates, or other useful information.
              </p>
            </div>

            <label
              htmlFor="file-upload"
              className="flex flex-col items-center justify-center gap-3 rounded-xl border-2 border-dashed border-slate-300 bg-slate-50 px-6 py-10 cursor-pointer hover:border-purple-400 hover:bg-purple-50/50 transition-colors"
            >
              <div className="rounded-full bg-purple-100 p-4">
                <Upload className="w-7 h-7 text-purple-600" />
              </div>

              <div className="text-center">
                <p className="text-sm font-semibold text-slate-800">
                  Click to select a file
                </p>
                <p className="text-xs text-slate-500 mt-1">
                  PDF, JPG, PNG or WEBP · Maximum 10 MB
                </p>
              </div>

              <input
                id="file-upload"
                type="file"
                accept=".pdf,.jpg,.jpeg,.png,.webp,application/pdf,image/jpeg,image/png,image/webp"
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0] || null;

                  resetResult();
                  setError("");

                  if (!file) {
                    setSelectedFile(null);
                    return;
                  }

                  if (!isSupportedFile(file)) {
                    setSelectedFile(null);
                    setError(
                      "Only PDF, JPG, JPEG, PNG and WEBP files are supported."
                    );
                    showToast(
                      "error",
                      "Only PDF, JPG, JPEG, PNG and WEBP files are supported."
                    );
                    e.target.value = "";
                    return;
                  }

                  if (file.size > 10 * 1024 * 1024) {
                    setSelectedFile(null);
                    setError("File size must not exceed 10 MB.");
                    showToast("error", "File size must not exceed 10 MB.");
                    e.target.value = "";
                    return;
                  }

                  setSelectedFile(file);
                }}
              />
            </label>

            {selectedFile && (
              <div className="flex items-center justify-between gap-3 rounded-xl border border-purple-200 bg-purple-50 p-4">
                <div className="flex items-center gap-3 min-w-0">
                  {selectedFile.type === "application/pdf" ? (
                    <FileText className="w-6 h-6 text-purple-600 shrink-0" />
                  ) : (
                    <ImageIcon className="w-6 h-6 text-purple-600 shrink-0" />
                  )}

                  <div className="min-w-0">
                    <p className="text-sm font-semibold text-slate-800 truncate">
                      {selectedFile.name}
                    </p>
                    <p className="text-xs text-slate-500">
                      {(selectedFile.size / (1024 * 1024)).toFixed(2)} MB
                    </p>
                  </div>
                </div>

                <button
                  type="button"
                  onClick={() => {
                    setSelectedFile(null);
                    resetResult();
                  }}
                  className="text-xs font-semibold text-red-600 hover:text-red-700 shrink-0"
                >
                  Remove
                </button>
              </div>
            )}

            <div className="rounded-lg bg-amber-50 border border-amber-100 p-3">
              <p className="text-xs text-amber-800">
                Text-based PDFs are supported. Scanned PDFs may not
                work yet. Images are read using AI.
              </p>
            </div>
          </div>
        )}

        {error && (
          <div className="flex items-start gap-2 rounded-lg bg-red-50 border border-red-200 p-3 text-sm text-red-700">
            <AlertCircle className="w-5 h-5 shrink-0" />
            <p>{error}</p>
          </div>
        )}

        <div className="flex justify-end">
          <button
            onClick={mode === "note" ? handleSave : handleUpload}
            disabled={
              loading ||
              (mode === "note" ? !content.trim() : !selectedFile)
            }
            className="inline-flex items-center gap-2 rounded-xl bg-purple-600 px-6 py-3 text-sm font-semibold text-white hover:bg-purple-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
          >
            {loading ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                Processing...
              </>
            ) : mode === "note" ? (
              <>
                <Save className="w-4 h-4" />
                Save Information
              </>
            ) : (
              <>
                <Upload className="w-4 h-4" />
                Upload and Organize
              </>
            )}
          </button>
        </div>
      </div>

      <div className="bg-purple-50 border border-purple-100 rounded-2xl p-6">
        <div className="flex items-center gap-2 mb-4">
          <Lightbulb className="w-5 h-5 text-purple-600" />
          <h2 className="font-semibold text-slate-900">
            What happens after you save?
          </h2>
        </div>

        <div className="grid sm:grid-cols-3 gap-4">
          <div>
            <div className="text-sm font-semibold text-purple-700">
              01. Understand
            </div>
            <p className="text-xs text-slate-600 mt-1">
              AI reads and understands the information.
            </p>
          </div>

          <div>
            <div className="text-sm font-semibold text-purple-700">
              02. Organize
            </div>
            <p className="text-xs text-slate-600 mt-1">
              Important details are extracted and structured.
            </p>
          </div>

          <div>
            <div className="text-sm font-semibold text-purple-700">
              03. Remember
            </div>
            <p className="text-xs text-slate-600 mt-1">
              Information is saved for future questions.
            </p>
          </div>
        </div>
      </div>

      {success && (
        <div className="bg-white border border-green-200 rounded-2xl p-6 shadow-sm space-y-4">
          <div className="flex items-center gap-3">
            <div className="bg-green-100 p-2 rounded-full">
              <CheckCircle2 className="w-6 h-6 text-green-600" />
            </div>

            <div>
              <h2 className="font-semibold text-slate-900">
                {record ? "Information organized!" : "File saved!"}
              </h2>
              <p className="text-sm text-slate-500">
                {successMessage}
              </p>
            </div>
          </div>

          {record && (
            <div className="border-t border-slate-100 pt-4 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="font-semibold text-slate-900">
                    {record.title || "Saved information"}
                  </h3>
                  {record.type && (
                    <p className="text-xs text-slate-500 mt-1">
                      {formatLabel(record.type)}
                    </p>
                  )}
                </div>

                <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-50 px-3 py-1.5 text-xs font-medium text-amber-700">
                  <ClockIcon />
                  Pending review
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
                  Your information has been saved. You can find it
                  in My Information.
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
            </div>
          )}

          <p className="text-xs text-slate-500">
            You can find this information in My Information and ask
            the Personal Assistant about it later.
          </p>
        </div>
      )}
    </div>
  );
}

function ClockIcon() {
  return (
    <span className="inline-block h-1.5 w-1.5 rounded-full bg-amber-500" />
  );
}
