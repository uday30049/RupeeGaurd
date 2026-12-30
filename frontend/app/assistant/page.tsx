
"use client";

import { useRef, useState } from "react";
import { useAuth } from "../../components/AuthProvider";
import {
  Bot,
  User,
  Send,
  Loader2,
  Sparkles,
  MessageSquare,
  Database,
  AlertCircle,
  FileText,
} from "lucide-react";

interface Source {
  reference_number: number;
  record_id: string;
  title: string;
  verification_status: string;
}

interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: Source[];
}

const suggestedQuestions = [
  "What information have I saved?",
  "What movies do I want to watch?",
  "What purchases am I planning?",
  "Do I have any upcoming deadlines?",
];

export default function AssistantPage() {
  const { apiFetch } = useAuth();

  const [messages, setMessages] = useState<Message[]>([]);
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const inputRef = useRef<HTMLTextAreaElement>(null);

  async function sendMessage(value?: string) {
    const userQuestion = (value ?? question).trim();

    if (!userQuestion || loading) return;

    // Capture the previous conversation before adding the new message.
    const history = messages
      .slice(-12)
      .map((message) => ({
        role: message.role,
        content: message.content,
      }));

    const userMessage: Message = {
      id: crypto.randomUUID(),
      role: "user",
      content: userQuestion,
    };

    setMessages((previous) => [
      ...previous,
      userMessage,
    ]);

    setQuestion("");
    setError("");
    setLoading(true);

    try {
      const response = await apiFetch("/api/ask", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          question: userQuestion,
          history,
        }),
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "Something went wrong. Please try again."
        );
      }

      const assistantMessage: Message = {
        id: crypto.randomUUID(),
        role: "assistant",
        content: data.answer,
        sources: data.sources || [],
      };

      setMessages((previous) => [
        ...previous,
        assistantMessage,
      ]);

    } catch (err) {

      setError(
        err instanceof Error
          ? err.message
          : "Unable to connect to the assistant."
      );

    } finally {

      setLoading(false);
      inputRef.current?.focus();
    }
  }

  function handleSubmit(
    event: React.FormEvent<HTMLFormElement>
  ) {
    event.preventDefault();
    sendMessage();
  }

  function clearConversation() {
    if (loading) return;

    setMessages([]);
    setError("");
    setQuestion("");
  }

  function getVerificationLabel(status: string) {
    switch (status) {
      case "confirmed":
        return "Confirmed";

      case "pending":
        return "Pending review";

      case "rejected":
        return "Rejected";

      default:
        return "Legacy record";
    }
  }

  function getVerificationStyle(status: string) {
    switch (status) {
      case "confirmed":
        return "bg-green-50 text-green-700";

      case "pending":
        return "bg-amber-50 text-amber-700";

      case "rejected":
        return "bg-red-50 text-red-700";

      default:
        return "bg-slate-100 text-slate-500";
    }
  }

  return (
    <div className="max-w-5xl mx-auto min-h-[calc(100vh-4rem)] flex flex-col">

      <div className="flex items-center justify-between mb-8">
        <div>
          <div className="flex items-center gap-3 mb-2">

            <div className="w-11 h-11 rounded-xl bg-indigo-100 flex items-center justify-center">
              <Sparkles className="w-6 h-6 text-indigo-600" />
            </div>

            <div>
              <h1 className="text-2xl font-bold text-slate-900">
                Personal Assistant
              </h1>

              <p className="text-sm text-slate-500">
                Your information, remembered and connected.
              </p>
            </div>

          </div>
        </div>

        {messages.length > 0 && (
          <button
            onClick={clearConversation}
            disabled={loading}
            className="text-sm text-slate-500 hover:text-indigo-600 disabled:opacity-50 transition"
          >
            Clear conversation
          </button>
        )}
      </div>

      <div className="flex-1 bg-white border border-slate-200 rounded-2xl shadow-sm flex flex-col overflow-hidden">

        <div className="flex-1 p-5 sm:p-8 space-y-6">

          {messages.length === 0 && (
            <div className="min-h-[430px] flex flex-col items-center justify-center text-center">

              <div className="w-16 h-16 rounded-2xl bg-indigo-50 flex items-center justify-center mb-5">
                <Bot className="w-9 h-9 text-indigo-600" />
              </div>

              <h2 className="text-xl font-semibold text-slate-900 mb-2">
                What would you like to know?
              </h2>

              <p className="text-slate-500 text-sm max-w-md mb-8">
                Ask me about your saved notes, purchases,
                plans, movies, appointments and other
                personal information.
              </p>

              <div className="w-full max-w-xl grid sm:grid-cols-2 gap-3">
                {suggestedQuestions.map((suggestion) => (
                  <button
                    key={suggestion}
                    onClick={() => sendMessage(suggestion)}
                    disabled={loading}
                    className="text-left p-4 rounded-xl border border-slate-200 hover:border-indigo-300 hover:bg-indigo-50/50 transition text-sm text-slate-700 disabled:opacity-50"
                  >
                    <MessageSquare className="w-4 h-4 text-indigo-500 mb-2" />
                    {suggestion}
                  </button>
                ))}
              </div>

            </div>
          )}

          {messages.map((message) => (
            <div
              key={message.id}
              className={`flex gap-3 ${
                message.role === "user"
                  ? "justify-end"
                  : "justify-start"
              }`}
            >

              {message.role === "assistant" && (
                <div className="w-9 h-9 shrink-0 rounded-xl bg-indigo-100 flex items-center justify-center">
                  <Bot className="w-5 h-5 text-indigo-600" />
                </div>
              )}

              <div className="max-w-[85%] min-w-0">

                <div
                  className={`rounded-2xl px-4 py-3 text-sm leading-7 whitespace-pre-wrap ${
                    message.role === "user"
                      ? "bg-indigo-600 text-white rounded-tr-sm"
                      : "bg-slate-100 text-slate-800 rounded-tl-sm"
                  }`}
                >
                  {message.content}
                </div>

                {message.role === "assistant" &&
                  message.sources &&
                  message.sources.length > 0 && (

                    <div className="mt-3 p-4 rounded-xl border border-slate-200 bg-white">

                      <div className="flex items-center gap-2 mb-3">
                        <Database className="w-4 h-4 text-indigo-500" />

                        <span className="text-sm font-semibold text-slate-700">
                          Supporting records
                        </span>

                        <span className="text-xs text-slate-400">
                          ({message.sources.length})
                        </span>
                      </div>

                      <div className="space-y-3">
                        {message.sources.map((source) => (

                          <div
                            key={source.record_id}
                            className="flex items-start gap-3 p-3 rounded-lg bg-slate-50 border border-slate-100"
                          >

                            <div className="w-7 h-7 shrink-0 rounded-lg bg-indigo-100 flex items-center justify-center">
                              <span className="text-xs font-semibold text-indigo-700">
                                {source.reference_number}
                              </span>
                            </div>

                            <div className="flex-1 min-w-0">

                              <div className="flex items-start gap-2">
                                <FileText className="w-4 h-4 shrink-0 text-slate-400 mt-0.5" />

                                <p className="text-sm font-medium text-slate-700 break-words">
                                  {source.title}
                                </p>
                              </div>

                              <div className="mt-2">
                                <span
                                  className={`inline-flex text-xs font-medium px-2 py-1 rounded-md ${getVerificationStyle(
                                    source.verification_status
                                  )}`}
                                >
                                  {getVerificationLabel(
                                    source.verification_status
                                  )}
                                </span>
                              </div>

                            </div>
                          </div>

                        ))}
                      </div>

                      <p className="text-xs text-slate-400 mt-3">
                        These records were cited as supporting
                        information in this answer.
                      </p>

                    </div>
                  )}

              </div>

              {message.role === "user" && (
                <div className="w-9 h-9 shrink-0 rounded-xl bg-slate-200 flex items-center justify-center">
                  <User className="w-5 h-5 text-slate-600" />
                </div>
              )}

            </div>
          ))}

          {loading && (
            <div className="flex items-center gap-3">

              <div className="w-9 h-9 rounded-xl bg-indigo-100 flex items-center justify-center">
                <Bot className="w-5 h-5 text-indigo-600" />
              </div>

              <div className="flex items-center gap-2 bg-slate-100 rounded-xl px-4 py-3">
                <Loader2 className="w-4 h-4 animate-spin text-indigo-600" />

                <span className="text-sm text-slate-500">
                  Thinking...
                </span>
              </div>

            </div>
          )}

          {error && (
            <div className="flex items-center gap-2 text-sm text-red-600 bg-red-50 border border-red-100 rounded-xl p-3">
              <AlertCircle className="w-4 h-4 shrink-0" />
              {error}
            </div>
          )}

        </div>

        <div className="border-t border-slate-200 p-4 sm:p-5">

          <form
            onSubmit={handleSubmit}
            className="flex gap-3 items-end"
          >

            <textarea
              ref={inputRef}
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              onKeyDown={(event) => {
                if (
                  event.key === "Enter" &&
                  !event.shiftKey
                ) {
                  event.preventDefault();
                  sendMessage();
                }
              }}
              placeholder="Ask something about your saved information..."
              rows={1}
              disabled={loading}
              className="flex-1 resize-none min-h-[48px] max-h-32 rounded-xl border border-slate-300 px-4 py-3 text-sm text-slate-800 outline-none focus:ring-2 focus:ring-indigo-200 focus:border-indigo-400 disabled:bg-slate-50"
            />

            <button
              type="submit"
              disabled={!question.trim() || loading}
              className="w-12 h-12 shrink-0 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white flex items-center justify-center transition disabled:opacity-40 disabled:cursor-not-allowed"
            >
              {loading ? (
                <Loader2 className="w-5 h-5 animate-spin" />
              ) : (
                <Send className="w-5 h-5" />
              )}
            </button>

          </form>

          <p className="text-xs text-slate-400 text-center mt-3">
            Answers use your saved records and relevant
            conversation context.
          </p>

        </div>
      </div>
    </div>
  );
}
