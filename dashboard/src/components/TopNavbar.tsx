import { Bell, Menu, Search } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import solarSweeperMark from "../assets/mark-for-light-bg.svg";
import { useSolarData } from "../hooks/useSolarData";

interface TopNavbarProps {
  title: string;
  onOpenSidebar: () => void;
}

export function TopNavbar({ title, onOpenSidebar }: TopNavbarProps) {
  const [search, setSearch] = useState("");
  const navigate = useNavigate();
  const { alerts, sites, devices } = useSolarData();
  const query = search.trim().toLowerCase();
  const matches = query ? [
    ...sites.map((site) => ({ label: site.name, keywords: site.location, url: `/sites/${site.id}` })),
    ...devices.map((device) => ({ label: device.id, keywords: device.type, url: `/devices?q=${encodeURIComponent(device.id)}` })),
    ...alerts.map((alert) => ({ label: `${alert.type} · ${alert.device}`, keywords: alert.message, url: `/alerts?q=${encodeURIComponent(alert.id)}` }))
  ].filter((item) => `${item.label} ${item.keywords}`.toLowerCase().includes(query)).slice(0, 7) : [];
  const activeAlerts = alerts.filter((alert) => alert.status !== "Resolved").length;

  return (
    <header className="print:hidden relative z-20 flex h-16 shrink-0 items-center gap-3 border-b border-slate-200 bg-white/95 px-4 backdrop-blur lg:px-6">
      <button
        type="button"
        aria-label="Open sidebar"
        onClick={onOpenSidebar}
        className="shrink-0 rounded-lg p-2 text-slate-600 hover:bg-slate-100 lg:hidden"
      >
        <Menu className="h-5 w-5" />
      </button>
      <div className="flex min-w-0 flex-1 items-center gap-2">
        <img src={solarSweeperMark} alt="Solar Sweeper" className="size-7 shrink-0 object-contain lg:hidden" />
        <h1 className="truncate text-lg font-bold text-slate-950">{title}</h1>
      </div>
      <form className="relative hidden w-[45%] max-w-md shrink-0 items-center rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 md:flex"
        onSubmit={(event) => {
          event.preventDefault();
          if (matches[0]) {
            navigate(matches[0].url);
            setSearch("");
          }
        }}>
        <Search className="size-4 shrink-0 text-slate-400" />
        <input
          aria-label="Search sites, devices, alerts"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          onKeyDown={(event) => { if (event.key === "Escape") setSearch(""); }}
          placeholder="Search sites, devices, alerts"
          className="ml-2 min-w-0 flex-1 bg-transparent text-sm text-slate-700 outline-none placeholder:text-slate-400"
        />
        {query ? (
          <div className="absolute inset-x-0 top-full mt-2 rounded-lg border border-slate-200 bg-white p-2 shadow-card">
            {matches.length ? matches.map((result) => (
              <Link key={result.url} to={result.url} onClick={() => setSearch("")}
                className="block rounded-lg px-3 py-2 text-sm text-slate-800 hover:bg-slate-100">
                {result.label}
              </Link>
            )) : <p className="px-3 py-2 text-sm text-slate-600">No matches</p>}
          </div>
        ) : null}
      </form>
      <button
        type="button"
        aria-label="Open alerts"
        onClick={() => navigate("/alerts")}
        className="relative shrink-0 rounded-lg border border-slate-200 bg-white p-2 text-slate-600 hover:bg-slate-50"
      >
        <Bell className="h-5 w-5" />
        {activeAlerts > 0 ? (
          <span className="absolute -right-1 -top-1 flex h-5 min-w-5 items-center justify-center rounded-full bg-red-600 px-1 text-xs font-bold text-white">
            {activeAlerts}
          </span>
        ) : null}
      </button>
    </header>
  );
}
