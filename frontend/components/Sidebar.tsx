
"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard,
  BrainCircuit,
  MessageSquare,
  PlusCircle,
  Database,
  ListTodo,
  Lightbulb,
  Cable,
} from "lucide-react";

const navigation = [
  {
    name: "Dashboard",
    href: "/",
    icon: LayoutDashboard,
  },
  {
    name: "Personal Assistant",
    href: "/assistant",
    icon: MessageSquare,
  },
  {
    name: "Add Information",
    href: "/add-information",
    icon: PlusCircle,
  },
  {
    name: "My Information",
    href: "/my-information",
    icon: Database,
  },
  {
    name: "Connected Sources",
    href: "/connected-sources",
    icon: Cable,
  },
  {
    name: "Action Center",
    href: "/actions",
    icon: ListTodo,
  },
  {
    name: "Personal Insights",
    href: "/insights",
    icon: Lightbulb,
  },
];

export default function Sidebar() {
  const pathname = usePathname();

  return (
    <aside className="w-64 min-h-screen bg-slate-950 text-white flex flex-col shrink-0">
      <div className="px-6 py-6 border-b border-slate-800">
        <div className="flex items-center gap-3">
          <div className="bg-purple-600 p-2 rounded-lg">
            <BrainCircuit className="w-6 h-6" />
          </div>

          <div>
            <h1 className="text-xl font-bold tracking-wide">
              Recall
            </h1>
            <p className="text-xs text-slate-400">
              Personal Knowledge Assistant
            </p>
          </div>
        </div>
      </div>

      <nav className="flex-1 px-3 py-6 space-y-2">
        <p className="px-3 mb-3 text-xs font-semibold uppercase tracking-wider text-slate-500">
          Workspace
        </p>

        {navigation.map((item) => {
          const Icon = item.icon;

          const active =
            item.href === "/"
              ? pathname === "/"
              : pathname.startsWith(item.href);

          return (
            <Link
              key={item.href}
              href={item.href}
              className={`flex items-center gap-3 px-3 py-3 rounded-lg text-sm transition-colors ${
                active
                  ? "bg-purple-600 text-white"
                  : "text-slate-300 hover:bg-slate-800 hover:text-white"
              }`}
            >
              <Icon className="w-5 h-5" />
              <span>{item.name}</span>
            </Link>
          );
        })}
      </nav>

      <div className="p-4 border-t border-slate-800">
        <div className="text-xs text-slate-500">
          Recall
        </div>

        <div className="text-sm text-slate-400 mt-1">
          Your personal knowledge and action assistant
        </div>
      </div>
    </aside>
  );
}
