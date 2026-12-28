
"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Mail,
  RefreshCw,
  CheckCircle2,
  AlertCircle,
  Loader2,
  ArrowDownToLine,
  Unplug,
} from "lucide-react";

const API_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

interface GmailSyncResult {
  total_fetched?: number;
  imported?: number;
  skipped?: number;
  filtered?: number;
  failed?: number;
  actions_extraction_failed?: number;
  message?: string;
}

export default function ConnectedSourcesPage() {
  const [gmailConnected, setGmailConnected] = useState(false);
  const [checkingStatus, setCheckingStatus] = useState(true);
  const [connecting, setConnecting] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [disconnecting, setDisconnecting] = useState(false);

  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const [syncResult, setSyncResult] =
    useState<GmailSyncResult | null>(null);

  const checkGmailStatus = useCallback(async () => {
    setCheckingStatus(true);
    setError("");

    try {
      const response = await fetch(
        `${API_URL}/api/gmail/status`
      );

      if (!response.ok) {
        throw new Error("Unable to check Gmail connection.");
      }

      const data = await response.json();
      setGmailConnected(Boolean(data.connected));
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Something went wrong while checking Gmail."
      );
    } finally {
      setCheckingStatus(false);
    }
  }, []);

  useEffect(() => {
    checkGmailStatus();

    const params = new URLSearchParams(window.location.search);
    const gmailStatus = params.get("gmail");

    if (gmailStatus === "connected") {
      setNotice("Gmail connected successfully.");
      window.history.replaceState(
        {},
        "",
        window.location.pathname
      );
    } else if (gmailStatus === "error") {
      setError(
        "Gmail connection failed. Please try connecting again."
      );
      window.history.replaceState(
        {},
        "",
        window.location.pathname
      );
    }
  }, [checkGmailStatus]);

  const handleConnectGmail = async () => {
    setConnecting(true);
    setError("");
    setNotice("");

    try {
      const response = await fetch(
        `${API_URL}/api/gmail/connect`
      );

      if (!response.ok) {
        throw new Error("Unable to start Gmail connection.");
      }

      const data = await response.json();

      if (!data.authorization_url) {
        throw new Error("Gmail authorization URL was not returned.");
      }

      window.location.assign(data.authorization_url);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to connect Gmail."
      );
      setConnecting(false);
    }
  };

  const handleSyncGmail = async () => {
    setSyncing(true);
    setError("");
    setNotice("");
    setSyncResult(null);

    try {
      const response = await fetch(
        `${API_URL}/api/gmail/sync`,
        {
          method: "POST",
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "Gmail sync failed."
        );
      }

      setSyncResult(data);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Something went wrong during Gmail sync."
      );
    } finally {
      setSyncing(false);
    }
  };

  const handleDisconnectGmail = async () => {
    const confirmed = window.confirm(
      "Are you sure you want to disconnect Gmail from Recall? Previously imported emails and records will not be deleted."
    );

    if (!confirmed) {
      return;
    }

    setDisconnecting(true);
    setError("");
    setNotice("");
    setSyncResult(null);

    try {
      const response = await fetch(
        `${API_URL}/api/gmail/disconnect`,
        {
          method: "POST",
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "Unable to disconnect Gmail."
        );
      }

      setGmailConnected(false);

      if (data.token_revoked) {
        setNotice(
          "Gmail disconnected successfully. Google authorization was also revoked. Your previously imported data is safe."
        );
      } else {
        setNotice(
          "Gmail disconnected from Recall. Google token revocation could not be confirmed, but your local connection has been removed. Previously imported data is safe."
        );
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Something went wrong while disconnecting Gmail."
      );
    } finally {
      setDisconnecting(false);
    }
  };

  return (
    <div className="max-w-5xl mx-auto space-y-8">
      <div>
        <h1 className="text-3xl font-bold text-slate-900">
          Connected Sources
        </h1>
        <p className="text-slate-500 mt-2">
          Connect your accounts and bring information into Recall.
        </p>
      </div>

      {error && (
        <div className="flex items-start gap-3 rounded-lg border border-red-200 bg-red-50 p-4 text-red-700">
          <AlertCircle className="w-5 h-5 shrink-0 mt-0.5" />
          <p className="text-sm">{error}</p>
        </div>
      )}

      {notice && (
        <div className="flex items-start gap-3 rounded-lg border border-green-200 bg-green-50 p-4 text-green-700">
          <CheckCircle2 className="w-5 h-5 shrink-0 mt-0.5" />
          <p className="text-sm">{notice}</p>
        </div>
      )}

      <div className="bg-white border border-slate-200 rounded-xl p-6 shadow-sm">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-5">
          <div className="flex items-start gap-4">
            <div className="bg-red-50 p-3 rounded-xl">
              <Mail className="w-7 h-7 text-red-600" />
            </div>

            <div>
              <h2 className="text-lg font-semibold text-slate-900">
                Gmail
              </h2>

              <p className="text-sm text-slate-500 mt-1">
                Import emails and extract useful information,
                reminders, and follow-up actions.
              </p>

              <div className="mt-3 flex items-center gap-2">
                {checkingStatus ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin text-slate-400" />
                    <span className="text-sm text-slate-500">
                      Checking connection...
                    </span>
                  </>
                ) : gmailConnected ? (
                  <>
                    <CheckCircle2 className="w-4 h-4 text-green-600" />
                    <span className="text-sm font-medium text-green-700">
                      Connected
                    </span>
                  </>
                ) : (
                  <>
                    <AlertCircle className="w-4 h-4 text-amber-600" />
                    <span className="text-sm font-medium text-amber-700">
                      Not connected
                    </span>
                  </>
                )}
              </div>
            </div>
          </div>

          <div className="flex flex-wrap gap-2">
            <button
              onClick={checkGmailStatus}
              disabled={
                checkingStatus ||
                connecting ||
                syncing ||
                disconnecting
              }
              className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg border border-slate-300 text-slate-700 text-sm font-medium hover:bg-slate-50 disabled:opacity-50"
            >
              <RefreshCw
                className={`w-4 h-4 ${
                  checkingStatus ? "animate-spin" : ""
                }`}
              />
              Refresh
            </button>

            {!gmailConnected && !checkingStatus && (
              <button
                onClick={handleConnectGmail}
                disabled={connecting || disconnecting}
                className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg bg-purple-600 text-white text-sm font-medium hover:bg-purple-700 disabled:opacity-50"
              >
                {connecting ? (
                  <Loader2 className="w-4 h-4 animate-spin" />
                ) : (
                  <Mail className="w-4 h-4" />
                )}

                {connecting ? "Connecting..." : "Connect Gmail"}
              </button>
            )}

            {gmailConnected && (
              <>
                <button
                  onClick={handleSyncGmail}
                  disabled={syncing || disconnecting}
                  className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg bg-purple-600 text-white text-sm font-medium hover:bg-purple-700 disabled:opacity-50"
                >
                  {syncing ? (
                    <Loader2 className="w-4 h-4 animate-spin" />
                  ) : (
                    <ArrowDownToLine className="w-4 h-4" />
                  )}

                  {syncing ? "Syncing..." : "Sync Emails"}
                </button>

                <button
                  onClick={handleDisconnectGmail}
                  disabled={syncing || disconnecting}
                  className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg border border-red-200 text-red-600 text-sm font-medium hover:bg-red-50 disabled:opacity-50"
                >
                  {disconnecting ? (
                    <Loader2 className="w-4 h-4 animate-spin" />
                  ) : (
                    <Unplug className="w-4 h-4" />
                  )}

                  {disconnecting
                    ? "Disconnecting..."
                    : "Disconnect"}
                </button>
              </>
            )}
          </div>
        </div>

        <div className="mt-6 pt-5 border-t border-slate-100">
          <h3 className="text-sm font-semibold text-slate-800">
            How Gmail sync works
          </h3>

          <ul className="mt-3 space-y-2 text-sm text-slate-600">
            <li>
              • Recall checks your latest 20 Gmail messages.
            </li>
            <li>
              • Previously imported emails are skipped.
            </li>
            <li>
              • New emails are processed and saved to your
              Recall knowledge base.
            </li>
            <li>
              • Relevant follow-up actions can be extracted
              and added to your Action Center.
            </li>
          </ul>
        </div>
      </div>

      {syncResult && (
        <div className="bg-white border border-green-200 rounded-xl p-6 shadow-sm">
          <div className="flex items-center gap-2 mb-5">
            <CheckCircle2 className="w-5 h-5 text-green-600" />
            <h2 className="text-lg font-semibold text-slate-900">
              Sync completed
            </h2>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 gap-4">
            <div className="bg-slate-50 rounded-lg p-4">
              <p className="text-sm text-slate-500">
                Emails fetched
              </p>
              <p className="text-2xl font-bold text-slate-900 mt-1">
                {syncResult.total_fetched ?? 0}
              </p>
            </div>

            <div className="bg-slate-50 rounded-lg p-4">
              <p className="text-sm text-slate-500">
                Imported
              </p>
              <p className="text-2xl font-bold text-green-700 mt-1">
                {syncResult.imported ?? 0}
              </p>
            </div>

            <div className="bg-slate-50 rounded-lg p-4">
              <p className="text-sm text-slate-500">
                Skipped
              </p>
              <p className="text-2xl font-bold text-slate-900 mt-1">
                {syncResult.skipped ?? 0}
              </p>
            </div>

            <div className="bg-slate-50 rounded-lg p-4">
              <p className="text-sm text-slate-500">
                Filtered
              </p>
              <p className="text-2xl font-bold text-slate-900 mt-1">
                {syncResult.filtered ?? 0}
              </p>
            </div>

            <div className="bg-slate-50 rounded-lg p-4">
              <p className="text-sm text-slate-500">
                Failed
              </p>
              <p className="text-2xl font-bold text-red-600 mt-1">
                {syncResult.failed ?? 0}
              </p>
            </div>

            <div className="bg-slate-50 rounded-lg p-4">
              <p className="text-sm text-slate-500">
                Action extraction failures
              </p>
              <p className="text-2xl font-bold text-slate-900 mt-1">
                {syncResult.actions_extraction_failed ?? 0}
              </p>
            </div>
          </div>

          <p className="text-sm text-slate-500 mt-5">
            {syncResult.message || "Gmail sync completed."}
          </p>
        </div>
      )}
    </div>
  );
}
