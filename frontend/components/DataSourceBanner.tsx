
"use client";

import { Info, Upload } from "lucide-react";
import Link from "next/link";
import { useAnalysis } from "../context/AnalysisContext";

export default function DataSourceBanner() {
  const { dataSource } = useAnalysis();

  if (!dataSource) return null;

  if (dataSource === "sample") {
    return (
      <div className="mb-6 flex items-start gap-3 rounded-xl border border-blue-200 bg-blue-50 p-4">
        <Info className="mt-0.5 h-5 w-5 shrink-0 text-blue-600" />

        <div className="flex-1">
          <p className="text-sm font-semibold text-blue-900">
            You're viewing sample data
          </p>

          <p className="mt-1 text-sm text-blue-800">
            RupeeGuard has loaded demonstration transactions
            to showcase its audit capabilities. Upload your
            own CSV to analyze your transactions.
          </p>

          <Link
            href="/upload"
            className="mt-2 inline-flex items-center gap-2 text-sm font-semibold text-blue-700 hover:text-blue-900"
          >
            <Upload className="h-4 w-4" />
            Upload your transactions
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="mb-6 flex items-start gap-3 rounded-xl border border-emerald-200 bg-emerald-50 p-4">
      <Info className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" />

      <div>
        <p className="text-sm font-semibold text-emerald-900">
          Analysis based on your uploaded data
        </p>

        <p className="mt-1 text-sm text-emerald-800">
          These insights were generated from the CSV
          file you uploaded.
        </p>
      </div>
    </div>
  );
}
