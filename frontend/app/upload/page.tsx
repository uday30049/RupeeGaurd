
"use client";

import { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Upload,
  FileSpreadsheet,
  X,
  Loader2,
  AlertCircle,
  CheckCircle2,
} from "lucide-react";

import { useAnalysis } from "../../context/AnalysisContext";

export default function UploadPage() {
  const { fetchAnalysis, loading, error } = useAnalysis();
  const router = useRouter();

  const fileInputRef = useRef<HTMLInputElement>(null);

  const [file, setFile] = useState<File | null>(null);
  const [validationError, setValidationError] = useState("");

  function handleFileChange(selectedFile?: File) {
    setValidationError("");

    if (!selectedFile) return;

    const extension = selectedFile.name.split(".").pop()?.toLowerCase();

    if (extension !== "csv") {
      setValidationError("Please select a CSV file.");
      setFile(null);
      return;
    }

    if (selectedFile.size > 10 * 1024 * 1024) {
      setValidationError("File size must be less than 10 MB.");
      setFile(null);
      return;
    }

    setFile(selectedFile);
  }

  async function handleUpload() {
    if (!file) {
      setValidationError("Please select a CSV file first.");
      return;
    }

    setValidationError("");

    const success = await fetchAnalysis(file);

    if (success) {
      router.push("/");
    }
  }

  return (
    <div className="max-w-4xl mx-auto space-y-8">

      {/* HEADER */}

      <div>
        <h1 className="text-2xl font-bold text-slate-900">
          Upload Transactions
        </h1>

        <p className="text-sm text-slate-500 mt-1">
          Upload your transaction CSV file to start an AI-powered financial audit.
        </p>
      </div>

      {/* UPLOAD CARD */}

      <div className="bg-white border border-slate-200 rounded-2xl shadow-sm p-8">

        <div
          onClick={() => fileInputRef.current?.click()}
          className="border-2 border-dashed border-slate-300 hover:border-purple-400 hover:bg-purple-50/30 rounded-xl p-12 text-center cursor-pointer transition"
        >
          <div className="w-16 h-16 bg-purple-100 rounded-2xl flex items-center justify-center mx-auto mb-4">
            <Upload className="w-8 h-8 text-purple-600" />
          </div>

          <h2 className="font-semibold text-slate-800 text-lg">
            Choose a transaction file
          </h2>

          <p className="text-sm text-slate-500 mt-2">
            Click to browse your computer
          </p>

          <p className="text-xs text-slate-400 mt-3">
            CSV files only · Maximum size 10 MB
          </p>

          <input
            ref={fileInputRef}
            type="file"
            accept=".csv,text/csv"
            className="hidden"
            onChange={(e) => handleFileChange(e.target.files?.[0])}
          />
        </div>

        {/* SELECTED FILE */}

        {file && (
          <div className="mt-5 flex items-center justify-between gap-3 bg-slate-50 border border-slate-200 rounded-lg p-4">

            <div className="flex items-center gap-3 min-w-0">
              <FileSpreadsheet className="w-7 h-7 text-green-600 shrink-0" />

              <div className="min-w-0">
                <p className="text-sm font-semibold text-slate-800 truncate">
                  {file.name}
                </p>

                <p className="text-xs text-slate-500 mt-1">
                  {(file.size / (1024 * 1024)).toFixed(2)} MB
                </p>
              </div>
            </div>

            <button
              onClick={() => {
                setFile(null);
                if (fileInputRef.current) {
                  fileInputRef.current.value = "";
                }
              }}
              className="p-2 hover:bg-slate-200 rounded-lg"
              disabled={loading}
            >
              <X className="w-4 h-4 text-slate-500" />
            </button>

          </div>
        )}

        {/* ERRORS */}

        {(validationError || error) && (
          <div className="mt-5 flex items-start gap-2 bg-red-50 border border-red-200 rounded-lg p-4 text-sm text-red-700">
            <AlertCircle className="w-5 h-5 shrink-0" />
            <span>{validationError || error}</span>
          </div>
        )}

        {/* UPLOAD BUTTON */}

        <button
          onClick={handleUpload}
          disabled={!file || loading}
          className="w-full mt-6 bg-purple-600 hover:bg-purple-700 disabled:bg-slate-300 disabled:cursor-not-allowed text-white font-semibold py-3 rounded-lg flex items-center justify-center gap-2 transition"
        >
          {loading ? (
            <>
              <Loader2 className="w-5 h-5 animate-spin" />
              Analyzing Transactions...
            </>
          ) : (
            <>
              <Upload className="w-5 h-5" />
              Upload and Analyze
            </>
          )}
        </button>

      </div>

      {/* INFORMATION */}

      <div className="bg-blue-50 border border-blue-100 rounded-xl p-5">
        <div className="flex items-center gap-2 mb-2">
          <CheckCircle2 className="w-5 h-5 text-blue-600" />

          <h3 className="font-semibold text-blue-900">
            What happens next?
          </h3>
        </div>

        <ul className="text-sm text-blue-800 space-y-2 ml-7 list-disc">
          <li>Transaction data is processed by the audit workflow.</li>
          <li>Suspicious transactions are identified and investigated.</li>
          <li>Relevant consumer policy references are attached.</li>
          <li>AI generates audit summaries and recommendations.</li>
        </ul>
      </div>

    </div>
  );
}
