
"use client";

import Sidebar from "./Sidebar";
import { AnalysisProvider } from "../context/AnalysisContext";

export default function AppShell({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <AnalysisProvider>
      <div className="min-h-screen flex bg-slate-50">
        <Sidebar />

        <main className="flex-1 min-w-0 p-6 lg:p-8">
          {children}
        </main>
      </div>
    </AnalysisProvider>
  );
}
