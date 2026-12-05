import {
  BellRing,
  Bot,
  PanelsTopLeft,
  PlugZap,
  RadioTower,
  Sparkles,
  TrendingDown
} from "lucide-react";
import { useMemo, useState } from "react";
import { Area, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import solarSweeperMark from "../assets/mark-for-light-bg.svg";
import { ChartCard } from "../components/ChartCard";
import { Drawer } from "../components/Drawer";
import { LoadingSkeleton } from "../components/LoadingSkeleton";
import { PageHeader } from "../components/PageHeader";
import { StatCard } from "../components/StatCard";
import { StatusBadge } from "../components/StatusBadge";
import { useGeneration, type Timeframe } from "../hooks/useGeneration";
import { useSolarData } from "../hooks/useSolarData";
import type { SolarSite } from "../types/site";
import { formatDateTime, formatKw, formatMeasurement, formatMw, formatPercent } from "../utils/format";

const timeframeOptions: Timeframe[] = ["Today", "7 Days", "30 Days"];

export function OverviewPage() {
  const { loading, summary, sites, activities, settings, recording } = useSolarData();
  const [timeframe, setTimeframe] = useState<Timeframe>("Today");
  const [selectedSiteId, setSelectedSiteId] = useState<string | null>(null);
  const selectedSite = sites.find((site) => site.id === selectedSiteId);
  const { points: generationData, error: generationError } = useGeneration(timeframe);
  const prioritySite = useMemo(() => sites.reduce<SolarSite | null>(
    (highest, site) => site.powerLossPct !== null && site.powerLossPct > (highest?.powerLossPct ?? 0) ? site : highest,
    null
  ), [sites]);

  if (loading) {
    return <LoadingSkeleton />;
  }

  return (
    <div>
      <PageHeader
        description="Solar monitoring and cleaning"
      />

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-6">
        <StatCard
          title="Total Solar Sites"
          value={String(summary.totalSites)}
          subtitle="Registered sites"
          icon={SolarSiteIcon}
          tone="blue"
        />
        <StatCard
          title="Active Devices"
          value={String(summary.activeDevices)}
          subtitle="Reporting devices"
          icon={RadioTower}
          tone="green"
        />
        <StatCard
          title={recording ? "Last Recorded Power" : "Current Power Generation"}
          value={formatMw(summary.currentPowerMw)}
          subtitle={recording ? formatDateTime(recording.end, settings.timezone) : "Across monitored sites"}
          icon={PlugZap}
          tone="blue"
        />
        <StatCard
          title="Estimated Power Loss"
          value={formatPercent(summary.estimatedPowerLossPct)}
          subtitle={prioritySite?.name ?? "Across monitored sites"}
          icon={TrendingDown}
          tone="amber"
        />
        <StatCard
          title="Active Alerts"
          value={String(summary.activeAlerts)}
          subtitle="Unresolved events"
          icon={BellRing}
          tone={summary.activeAlerts > 0 ? "red" : "green"}
        />
        <StatCard
          title="Cleaning Robots Active"
          value={String(summary.cleaningRobotsActive)}
          subtitle="Autonomous sweepers"
          icon={CleaningRobotIcon}
          tone="green"
        />
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-[minmax(0,2fr)_minmax(320px,0.9fr)]">
        <ChartCard
          title="Energy Generation vs Expected"
          description={recording ? "Recorded NIST DC energy compared with modeled output." : "Energy integrated from available meter samples in each interval."}
          actions={
            <div className="flex rounded-lg border border-slate-200 bg-slate-50 p-1">
              {timeframeOptions.map((option) => (
                <button
                  key={option}
                  type="button"
                  onClick={() => setTimeframe(option)}
                  className={`rounded-md px-3 py-1.5 text-sm font-semibold ${
                    timeframe === option ? "bg-blue-600 text-white shadow-sm" : "text-slate-600 hover:bg-white"
                  }`}
                >
                  {recording && option === "Today" ? "Latest Day" : option}
                </button>
              ))}
            </div>
          }
        >
          {generationData.length === 0 ? <p className="text-sm text-slate-500">{generationError ?? "No meter samples in this period."}</p> : null}
          <div className="h-[360px]">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={generationData} margin={{ top: 10, right: 24, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="time" tick={{ fontSize: 12 }} />
                <YAxis yAxisId="power" tick={{ fontSize: 12 }} />
                <YAxis yAxisId="loss" orientation="right" tick={{ fontSize: 12 }} />
                <Tooltip
                  formatter={(value, name) => [
                    name === "Power Loss"
                      ? `${Number(value).toFixed(1)}%`
                      : `${Number(value).toFixed(2)} MWh`,
                    name
                  ]}
                  labelFormatter={(label) => String(label)}
                />
                <Legend />
                <Line yAxisId="power" type="monotone" dataKey="expectedPower" name="Expected Energy" stroke="#0f766e" strokeWidth={3} dot={false} />
                <Line yAxisId="power" type="monotone" dataKey="actualPower" name="Actual Energy" stroke="#2563eb" strokeWidth={3} dot={false} />
                <Area yAxisId="loss" type="monotone" dataKey="lossPct" name="Power Loss" stroke="#d97706" fill="#fef3c7" />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>

        <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-card">
          <div className="flex items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-bold text-slate-950">Estimated Power Loss</h2>
              <p className="mt-1 text-sm text-slate-500">Measured output compared with expected output</p>
            </div>
          </div>
          <div className="mt-6 flex flex-col items-center">
            <div
              className="flex h-44 w-44 items-center justify-center rounded-full"
              style={{
                background: `conic-gradient(#d97706 ${(summary.estimatedPowerLossPct ?? 0) * 3.6}deg, #e2e8f0 0deg)`
              }}
            >
              <div className="flex h-32 w-32 flex-col items-center justify-center rounded-full bg-white shadow-inner">
                <span className="text-3xl font-bold text-slate-950">{formatPercent(summary.estimatedPowerLossPct)}</span>
                <span className="text-xs font-semibold uppercase text-slate-500">Power Loss</span>
              </div>
            </div>
          </div>
          <div className="mt-6 grid gap-3 text-sm">
            <GaugeMetric label="Highest-loss site" value={prioritySite?.name ?? "—"} />
            <GaugeMetric label="Estimated shortfall at site" value={formatKw(
              prioritySite?.currentProductionMw != null && prioritySite.expectedProductionMw != null
                ? Math.max(0, prioritySite.expectedProductionMw - prioritySite.currentProductionMw) * 1000 : null
            )} />
            <GaugeMetric label="Last cleaned" value={formatDateTime(prioritySite?.lastCleaning ?? null, settings.timezone)} />
          </div>
        </section>
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-[minmax(0,1.6fr)_minmax(320px,0.8fr)]">
        <ChartCard title="Solar Site Status" description="Select a site for production and equipment details.">
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {sites.map((site) => (
              <button
                key={site.id}
                type="button"
                onClick={() => setSelectedSiteId(site.id)}
                className="rounded-lg border border-slate-200 bg-slate-50 p-4 text-left transition hover:border-blue-300 hover:bg-blue-50"
              >
                <div className="flex items-center justify-between gap-3">
                  <div>
                    <p className="font-bold text-slate-950">{site.shortName}</p>
                    <p className="mt-1 text-sm text-slate-500">{site.name}</p>
                  </div>
                  <StatusBadge status={site.health} />
                </div>
                <div className="mt-4 h-2 rounded-full bg-white">
                  <div
                    className={`h-2 rounded-full ${
                      site.health === "Power Loss"
                        ? "bg-amber-500"
                        : site.health === "Offline"
                          ? "bg-red-500"
                          : site.health === "Cleaning"
                            ? "bg-blue-500"
                            : "bg-emerald-500"
                    }`}
                    style={{ width: `${Math.max(8, 100 - (site.powerLossPct ?? 100))}%` }}
                  />
                </div>
                <p className="mt-3 flex items-center justify-between text-sm text-slate-600">
                  Loss <span className="font-bold">{formatPercent(site.powerLossPct)}</span>
                </p>
                <div className="mt-2 space-y-1 border-t border-slate-200/80 pt-2 text-xs text-slate-600">
                  <p className="flex items-center justify-between">
                    <span>Swept area</span>
                    <span className="font-bold text-slate-900">{formatMeasurement(site.sweptAreaPct, "%")}</span>
                  </p>
                  <p className="flex items-center justify-between">
                    <span>Model cleanliness</span>
                    <span className="font-bold text-slate-900">{formatMeasurement(site.modelCleanlinessPct, "%")}</span>
                  </p>
                  <p className="flex items-center justify-between">
                    <span>Water used</span>
                    <span className="font-bold text-slate-900">{formatMeasurement(site.waterUsedMl, " mL")}</span>
                  </p>
                  <p className="flex items-center justify-between">
                    <span>Reservoir</span>
                    <span className="font-bold text-slate-900">{formatMeasurement(site.reservoirMl, " mL")}</span>
                  </p>
                </div>
              </button>
            ))}
          </div>
        </ChartCard>

        <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-card">
          <h2 className="text-base font-bold text-slate-950">Recent Activity</h2>
          <div className="mt-4 space-y-4">
            {activities.slice(0, 6).map((activity) => (
              <div key={activity.id} className="flex gap-3">
                <span
                  className={`mt-1 h-2.5 w-2.5 rounded-full ${
                    activity.tone === "critical"
                      ? "bg-red-500"
                      : activity.tone === "warning"
                        ? "bg-amber-500"
                        : activity.tone === "success"
                          ? "bg-emerald-500"
                          : "bg-blue-500"
                  }`}
                />
                <div>
                  <p className="text-sm font-semibold text-slate-800">{activity.message}</p>
                  <p className="mt-1 text-xs text-slate-500">{formatDateTime(activity.timestamp, settings.timezone)}</p>
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>

      <Drawer open={Boolean(selectedSite)} title={selectedSite?.name ?? "Site Detail"} onClose={() => setSelectedSiteId(null)}>
        {selectedSite ? (
          <div className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-2">
              <GaugeMetric label="Location" value={selectedSite.location} />
              <GaugeMetric label={selectedSite.recorded ? "Last Recorded Power" : "Current Production"} value={formatMw(selectedSite.currentProductionMw)} />
              <GaugeMetric label="Expected Production" value={formatMw(selectedSite.expectedProductionMw)} />
              <GaugeMetric label="Power Loss" value={formatPercent(selectedSite.powerLossPct)} />
              <GaugeMetric label="Panels" value={selectedSite.panels.toLocaleString()} />
              <GaugeMetric label="Robot State" value={selectedSite.robotState} />
              <GaugeMetric label="Swept area" value={formatMeasurement(selectedSite.sweptAreaPct, "%")} />
              <GaugeMetric label="Model cleanliness" value={formatMeasurement(selectedSite.modelCleanlinessPct, "%")} />
              <GaugeMetric label="Water used" value={formatMeasurement(selectedSite.waterUsedMl, " mL")} />
              <GaugeMetric label="Reservoir" value={formatMeasurement(selectedSite.reservoirMl, " mL")} />
            </div>
            <div className="rounded-lg border border-slate-200 p-4">
              <div className="mb-3 flex items-center gap-2 font-bold text-slate-900">
                <PanelsTopLeft className="h-5 w-5 text-blue-600" />
                Cleaning Status
              </div>
              <p className="text-sm leading-6 text-slate-600">
                {selectedSite.cleaningStatus}. Last cleaned {formatDateTime(selectedSite.lastCleaning, settings.timezone)}; next cleaning {selectedSite.nextCleaning}.
              </p>
            </div>
          </div>
        ) : null}
      </Drawer>
    </div>
  );
}

function SolarSiteIcon({ className }: { className: string }) {
  return <img src={solarSweeperMark} alt="" className={`${className} object-contain`} />;
}

function CleaningRobotIcon({ className }: { className: string }) {
  return (
    <span className={`${className} relative block`}>
      <Bot className="absolute bottom-0 left-0 size-4" />
      <Sparkles className="absolute right-0 top-0 size-3" />
    </span>
  );
}

function GaugeMetric({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-4 rounded-lg bg-slate-50 p-3">
      <span className="text-sm text-slate-500">{label}</span>
      <span className="text-right text-sm font-bold text-slate-900">{value}</span>
    </div>
  );
}
