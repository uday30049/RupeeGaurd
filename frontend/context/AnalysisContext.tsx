
"use client";

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from "react";

// --------------------------------------------------
// TYPES
// --------------------------------------------------

export interface FlaggedAnomaly {
  case_id: string;
  transaction_id?: string;
  transaction_ids?: string[];

  merchant?: string | null;
  merchant_or_payee?: string | null;

  amount: number;

  date?: string;
  dates?: string[];

  type?: string;

  risk_score?: number;
  risk_level?: "Critical" | "High" | "Medium" | string;

  evidence_bullets?: string[];

  policy_citations?: string[] | null;
  rbi_citation?: string;

  recommended_action?: string;

  draft_notice?: string | null;
  disputed?: boolean;
}

export interface RiskInsight {
  transaction_id?: string;
  risk_level?: string;
  explanation?: string;
}

export interface AIAnalysis {
  audit_summary?: string;
  key_patterns?: string[];
  risk_insights?: RiskInsight[];
  recommendations?: string[];
  policy_observations?: string[];
  error?: string;
}

export interface AnalyzeResponse {
  total_spend: number;
  potential_savings: number;

  flagged_transaction_value?: number;

  flagged_anomalies: FlaggedAnomaly[];

  execution_logs: string[];

  drafted_emails?: Record<string, string>;

  auditor_findings?: FlaggedAnomaly[];
  policy_matches?: FlaggedAnomaly[];

  ai_analysis?: AIAnalysis;
}

type DataSource = "sample" | "uploaded" | null;

interface AnalysisContextType {
  analysis: AnalyzeResponse | null;
  loading: boolean;
  error: string | null;
  dataSource: DataSource;

  fetchAnalysis: (
    file?: File,
    useSample?: boolean
  ) => Promise<boolean>;
}

// --------------------------------------------------
// CONTEXT
// --------------------------------------------------

const AnalysisContext = createContext<
  AnalysisContextType | undefined
>(undefined);

const API_URL = (
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");

// --------------------------------------------------
// PROVIDER
// --------------------------------------------------

export function AnalysisProvider({
  children,
}: {
  children: React.ReactNode;
}) {
  const [analysis, setAnalysis] =
    useState<AnalyzeResponse | null>(null);

  const [loading, setLoading] = useState(false);

  const [error, setError] =
    useState<string | null>(null);

  const [dataSource, setDataSource] =
    useState<DataSource>(null);

  const initialFetchStarted = useRef(false);

  // --------------------------------------------------
  // FETCH ANALYSIS
  // --------------------------------------------------

  const fetchAnalysis = useCallback(
    async (
      file?: File,
      useSample?: boolean
    ): Promise<boolean> => {
      setLoading(true);
      setError(null);

      const formData = new FormData();

      if (file) {
        formData.append("file", file);
      }

      if (useSample) {
        formData.append("use_sample", "true");
      }

      try {
        const response = await fetch(
          `${API_URL}/api/analyze`,
          {
            method: "POST",
            body: formData,
          }
        );

        if (!response.ok) {
          const errorData = await response
            .json()
            .catch(() => null);

          throw new Error(
            errorData?.detail ||
              "Failed to fetch analysis."
          );
        }

        const data: AnalyzeResponse =
          await response.json();

        setAnalysis(data);

        // Track whether the results came from
        // the sample dataset or uploaded CSV.
        setDataSource(
          file
            ? "uploaded"
            : useSample
            ? "sample"
            : null
        );

        return true;

      } catch (err: unknown) {
        setError(
          err instanceof Error
            ? err.message
            : "Something went wrong."
        );

        return false;

      } finally {
        setLoading(false);
      }
    },
    []
  );

  // --------------------------------------------------
  // INITIAL SAMPLE DATA
  // --------------------------------------------------

  useEffect(() => {
    if (initialFetchStarted.current) return;

    initialFetchStarted.current = true;

    fetchAnalysis(undefined, true);

  }, [fetchAnalysis]);

  // --------------------------------------------------
  // PROVIDER VALUE
  // --------------------------------------------------

  return (
    <AnalysisContext.Provider
      value={{
        analysis,
        loading,
        error,
        dataSource,
        fetchAnalysis,
      }}
    >
      {children}
    </AnalysisContext.Provider>
  );
}

// --------------------------------------------------
// CUSTOM HOOK
// --------------------------------------------------

export function useAnalysis() {
  const context = useContext(AnalysisContext);

  if (!context) {
    throw new Error(
      "useAnalysis must be used inside AnalysisProvider."
    );
  }

  return context;
}
