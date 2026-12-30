
"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  LayoutDashboard,
  Bot,
  PlusCircle,
  Database,
  Link2,
  ListTodo,
  Lightbulb,
  LogOut,
} from "lucide-react";
import { useAuth } from "./AuthProvider";

const navigation = [
  { name: "Dashboard", href: "/", icon: LayoutDashboard },
  { name: "Personal Assistant", href: "/assistant", icon: Bot },
  { name: "Add Information", href: "/add-information", icon: PlusCircle },
  { name: "My Information", href: "/my-information", icon: Database },
  { name: "Connected Sources", href: "/connected-sources", icon: Link2 },
  { name: "Action Center", href: "/actions", icon: ListTodo },
  { name: "Personal Insights", href: "/insights", icon: Lightbulb },
];

export default function Sidebar() {
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout } = useAuth();

  async function handleLogout() {
    await logout();
    router.replace("/login");
  }

  const displayName = user?.name || user?.email || "User";

  const initials = displayName
    .split(/[\s@._-]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0].toUpperCase())
    .join("");

  return (
    <aside className="flex h-screen w-64 shrink-0 flex-col overflow-hidden bg-slate-950 text-white">

      {/* BRAND */}

      <div className="shrink-0 border-b border-slate-800 px-6 py-6">
        <h1 className="text-2xl font-bold tracking-tight">
          Recall
        </h1>

        <p className="mt-1 text-xs text-slate-400">
          Your personal AI memory
        </p>
      </div>

      {/* NAVIGATION */}

      <nav className="min-h-0 flex-1 space-y-1 overflow-y-auto overscroll-contain px-3 py-6 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
        {navigation.map((item) => {
          const Icon = item.icon;

          const active =
            pathname === item.href ||
            (item.href !== "/" &&
              pathname.startsWith(item.href + "/"));

          return (
            <Link
              key={item.href}
              href={item.href}
              aria-current={active ? "page" : undefined}
              className={`flex items-center gap-3 rounded-lg px-3 py-3 text-sm transition ${
                active
                  ? "bg-slate-800 font-medium text-white"
                  : "text-slate-400 hover:bg-slate-900 hover:text-white"
              }`}
            >
              <Icon size={18} />
              {item.name}
            </Link>
          );
        })}
      </nav>

      {/* FIXED ACCOUNT SECTION */}

      <div className="shrink-0 border-t border-slate-800 bg-slate-950 p-4">
        <div className="mb-4 flex items-center gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-slate-700 text-sm font-semibold">
            {initials || "U"}
          </div>

          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium text-white">
              {displayName}
            </p>

            <p className="truncate text-xs text-slate-400">
              {user?.email}
            </p>
          </div>
        </div>

        <button
          onClick={handleLogout}
          className="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm text-slate-400 transition hover:bg-red-950/40 hover:text-red-400"
        >
          <LogOut size={18} />
          Sign out
        </button>
      </div>
    </aside>
  );
}
