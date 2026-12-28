
"use client";

import { useState } from "react";
import {
  Sparkles,
  Plus,
  CheckCircle2,
  AlertCircle,
  Loader2,
  FileText,
  RotateCcw,
} from "lucide-react";

const API_URL = (
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");

interface Extraction {
  type: string;
  title: string;
  status: string;
  attributes: Record<string, unknown>;
  uncertain_fields: string[];
}

interface SaveResult {
  status: string;
  message: string;
  source_id: string;
  record_id?: string;
  extraction?: Extraction;
  verification_status?: string;
}

export default function AddInformationPage() {
  const [content, setContent] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<SaveResult | null>(null);
  const [error, setError] = useState("");

  function generateTitle(value: string) {
    const firstLine = value
      .trim()
      .split(/\n/)
      .find((line) => line.trim());

    if (!firstLine) return "Personal note";

    return firstLine.length > 80
      ? `${firstLine.substring(0, 77)}...`
      : firstLine;
  }

  async function saveInformation(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (!content.trim() || loading) return;

    setLoading(true);
    setError("");
    setResult(null);

    try {
      const response = await fetch(`${API_URL}/api/sources`, {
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
          data.detail || "Unable to save your information."
        );
      }

      setResult(data);

      if (data.status === "success") {
        setContent("");
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Something went wrong. Please try again."
      );
    } finally {
      setLoading(false);
    }
  }

  function resetForm() {
    setContent("");
    setResult(null);
    setError("");
  }

  return (
    <div className="max-w-4xl mx-auto">

      {/* HEADER */}

      <div className="mb-8">
        <div className="flex items-center gap-3 mb-3">
          <div className="w-11 h-11 rounded-xl bg-purple-100 flex items-center justify-center">
            <Plus className="w-6 h-6 text-purple-600" />
          </div>

          <div>
            <h1 className="text-2xl font-bold text-slate-900">
              Add Information
            </h1>

            <p className="text-sm text-slate-500">
              Give your assistant something to remember.
            </p>
          </div>
        </div>
      </div>

      {/* INPUT CARD */}

      <div className="bg-white border border-slate-200 rounded-2xl shadow-sm p-6 sm:p-8">

        <div className="flex items-center gap-2 mb-4">
          <FileText className="w-5 h-5 text-purple-600" />

          <h2 className="font-semibold text-slate-800">
            What would you like to remember?
          </h2>
        </div>

        <form onSubmit={saveInformation}>

          <textarea
            value={content}
            onChange={(event) => {
              setContent(event.target.value);
              setResult(null);
              setError("");
            }}
            placeholder={`Write anything here...

For example:
I want to watch Interstellar this weekend.

I bought a Lenovo laptop for ₹65,000.

I am planning to buy an iPhone next month.`}
            rows={9}
            disabled={loading}
            className="w-full resize-y min-h-[220px] rounded-xl border border-slate-300 p-4 text-sm text-slate-800 leading-7 outline-none focus:ring-2 focus:ring-purple-200 focus:border-purple-400 disabled:bg-slate-50"
          />

          <div className="flex flex-col sm:flex-row items-center justify-between gap-3 mt-4">

            <p className="text-xs text-slate-400">
              No categories or forms. Just write naturally.
            </p>

            <button
              type="submit"
              disabled={!content.trim() || loading}
              className="w-full sm:w-auto flex items-center justify-center gap-2 px-6 py-3 rounded-xl bg-purple-600 hover:bg-purple-700 text-white text-sm font-medium transition disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {loading ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  Processing...
                </>
              ) : (
                <>
                  <Sparkles className="w-4 h-4" />
                  Save Information
                </>
              )}
            </button>

          </div>
        </form>
      </div>

      {/* ERROR */}

      {error && (
        <div className="mt-6 p-4 rounded-xl border border-red-200 bg-red-50 flex items-start gap-3">
          <AlertCircle className="w-5 h-5 text-red-600 shrink-0" />

          <div>
            <p className="text-sm font-semibold text-red-700">
              Unable to save information
            </p>

            <p className="text-sm text-red-600 mt-1">
              {error}
            </p>
          </div>
        </div>
      )}

      {/* SUCCESS */}

      {result && (
        <div className="mt-6 bg-white border border-slate-200 rounded-2xl shadow-sm p-6">

          <div className="flex items-center gap-3 mb-5">
            {result.status === "success" ? (
              <CheckCircle2 className="w-6 h-6 text-green-600" />
            ) : (
              <AlertCircle className="w-6 h-6 text-amber-600" />
            )}

            <div>
              <h2 className="font-semibold text-slate-900">
                {result.status === "success"
                  ? "Information saved successfully!"
                  : "Information saved, extraction needs attention"}
              </h2>

              <p className="text-sm text-slate-500 mt-1">
                {result.message}
              </p>
            </div>
          </div>

          {result.extraction && (
            <div className="bg-slate-50 rounded-xl p-5 space-y-4">

              <div>
                <p className="text-xs uppercase tracking-wide text-slate-400 mb-1">
                  Identified information
                </p>

                <h3 className="font-semibold text-slate-800">
                  {result.extraction.title}
                </h3>
              </div>

              <div className="grid grid-cols-2 gap-4">

                <div>
                  <p className="text-xs text-slate-400 mb-1">
                    Category
                  </p>

                  <p className="text-sm text-slate-700 capitalize">
                    {result.extraction.type.replace(/_/g, " ")}
                  </p>
                </div>

                <div>
                  <p className="text-xs text-slate-400 mb-1">
                    Information status
                  </p>

                  <p className="text-sm text-slate-700 capitalize">
                    {result.extraction.status}
                  </p>
                </div>

              </div>

              {Object.keys(result.extraction.attributes).length > 0 && (
                <div>
                  <p className="text-xs text-slate-400 mb-2">
                    Extracted details
                  </p>

                  <div className="space-y-2">
                    {Object.entries(result.extraction.attributes).map(
                      ([key, value]) => (
                        <div
                          key={key}
                          className="flex justify-between gap-4 text-sm"
                        >
                          <span className="text-slate-500 capitalize">
                            {key.replace(/_/g, " ")}
                          </span>

                          <span className="text-slate-800 text-right">
                            {typeof value === "object"
                              ? JSON.stringify(value)
                              : String(value)}
                          </span>
                        </div>
                      )
                    )}
                  </div>
                </div>
              )}

              <div className="pt-3 border-t border-slate-200 flex items-center justify-between gap-3">
                <span className="text-sm text-slate-500">
                  Verification
                </span>

                <span className="text-xs font-medium text-amber-700 bg-amber-100 px-3 py-1 rounded-full">
                  {result.verification_status || "Pending"}
                </span>
              </div>

              {result.extraction.uncertain_fields.length > 0 && (
                <div className="text-sm text-amber-700">
                  Needs attention:{" "}
                  {result.extraction.uncertain_fields.join(", ")}
                </div>
              )}

            </div>
          )}

          <div className="flex flex-wrap gap-3 mt-5">

            <button
              onClick={resetForm}
              className="flex items-center gap-2 px-4 py-2.5 rounded-lg bg-purple-600 hover:bg-purple-700 text-white text-sm transition"
            >
              <Plus className="w-4 h-4" />
              Add Another
            </button>

            <button
              onClick={() => {
                window.location.href = "/assistant";
              }}
              className="flex items-center gap-2 px-4 py-2.5 rounded-lg border border-slate-200 hover:bg-slate-50 text-slate-700 text-sm transition"
            >
              <RotateCcw className="w-4 h-4" />
              Ask Assistant
            </button>

          </div>

        </div>
      )}

      {/* EXPLANATION */}

      {!result && (
        <div className="mt-6 flex items-start gap-3 p-4 rounded-xl bg-purple-50 border border-purple-100">
          <Sparkles className="w-5 h-5 text-purple-600 shrink-0 mt-0.5" />

          <p className="text-sm text-purple-800 leading-6">
            Your assistant will understand your note, identify useful
            details and save them so you can find them later.
            You don't need to organise anything yourself.
          </p>
        </div>
      )}

    </div>
  );
}
