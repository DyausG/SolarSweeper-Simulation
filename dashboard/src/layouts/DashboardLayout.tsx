import { useLayoutEffect, useRef, useState } from "react";
import { Outlet, useLocation, useMatch } from "react-router-dom";
import solarSweeperMark from "../assets/mark-for-light-bg.svg";
import { AppSidebar } from "../components/AppSidebar";
import { TopNavbar } from "../components/TopNavbar";

import { useSolarData } from "../hooks/useSolarData";

const titleByPath: Record<string, string> = {
  "/dashboard": "Overview",
  "/telemetry": "Live Telemetry",
  "/sites": "Solar Sites",
  "/devices": "Devices",
  "/cleaning": "Cleaning Operations",
  "/alerts": "Alerts",
  "/weather": "Weather",
  "/reports": "Reports",
  "/emergency-stop": "Emergency Stop",
  "/settings": "Settings"
};

export function DashboardLayout() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const { error, loading, mqttOnline, sites, recording } = useSolarData();
  const { pathname } = useLocation();
  const mainRef = useRef<HTMLElement>(null);
  const siteMatch = useMatch("/sites/:siteId");
  const title = siteMatch
    ? sites.find((site) => site.id === siteMatch.params.siteId)?.name ?? "Site Detail"
    : recording && pathname === "/telemetry" ? "Telemetry" : titleByPath[pathname] ?? "Solar Sweeper";

  useLayoutEffect(() => {
    mainRef.current?.scrollTo(0, 0);
  }, [pathname]);

  return (
    <div className="flex h-dvh flex-col overflow-hidden lg:flex-row print:block print:h-auto print:overflow-visible">
      <AppSidebar mobileOpen={mobileOpen} recordedTelemetry={Boolean(recording)} onCloseMobile={() => setMobileOpen(false)} />
      <div className="flex min-h-0 min-w-0 flex-1 flex-col print:block">
        <TopNavbar title={title} onOpenSidebar={() => setMobileOpen(true)} />
        <main ref={mainRef} className="min-h-0 flex-1 overflow-y-auto px-4 py-6 [scrollbar-gutter:stable] lg:px-6 print:overflow-visible">
          <div className="mb-4 hidden items-center gap-2 print:flex">
            <img src={solarSweeperMark} alt="" className="size-8 object-contain" />
            <span className="font-bold text-slate-950">Solar Sweeper · {title}</span>
          </div>
          {error || (!loading && !mqttOnline) ? (
            <p role="status" className="mb-4 rounded-lg bg-amber-50 px-4 py-2 text-sm text-amber-800 print:hidden">
              {error || "MQTT broker disconnected. Robot status may be stale."}
            </p>
          ) : null}
          <Outlet />
        </main>
      </div>
    </div>
  );
}
