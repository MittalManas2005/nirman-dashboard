import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../lib/auth";

const NAV = [
  { to: "/", label: "Dashboard", end: true },
  { to: "/beneficiaries", label: "Beneficiaries" },
  { to: "/ingest", label: "Ingest" },
  { to: "/ocr", label: "OCR verification" },
  { to: "/review", label: "Review queue" },
  { to: "/suggestions", label: "Next-stage suggestions" },
  { to: "/campaigns", label: "Campaigns & messages" },
  { to: "/settings", label: "Settings" },
  { to: "/audit", label: "Audit log" },
];

export default function Layout() {
  const { user, logout } = useAuth();
  return (
    <div className="min-h-screen flex">
      <aside className="w-56 shrink-0 bg-white border-r border-slate-200 flex flex-col">
        <div className="px-4 py-4 border-b border-slate-100">
          <div className="text-lg font-bold text-indigo-700">Nirmaan One</div>
          <div className="text-xs text-slate-400">Beneficiary lifecycle</div>
        </div>
        <nav className="flex-1 py-2">
          {NAV.map((n) => (
            <NavLink
              key={n.to}
              to={n.to}
              end={n.end}
              className={({ isActive }) =>
                `block px-4 py-2 text-sm ${isActive ? "bg-indigo-50 text-indigo-700 font-medium border-r-2 border-indigo-600" : "text-slate-600 hover:bg-slate-50"}`
              }
            >
              {n.label}
            </NavLink>
          ))}
        </nav>
        <div className="px-4 py-3 border-t border-slate-100 text-xs text-slate-500">
          <div className="truncate">{user?.email}</div>
          <button className="text-indigo-600 hover:underline mt-1" onClick={logout}>Sign out</button>
        </div>
      </aside>
      <main className="flex-1 min-w-0 p-6">
        <Outlet />
      </main>
    </div>
  );
}
