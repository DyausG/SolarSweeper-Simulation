import { Bot, PanelsTopLeft, Play, Waves } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ChartCard } from "../components/ChartCard";
import { DataTable, type DataTableColumn } from "../components/DataTable";
import { LoadingSkeleton } from "../components/LoadingSkeleton";
import { PageHeader } from "../components/PageHeader";
import { RobotCard } from "../components/RobotCard";
import { StatCard } from "../components/StatCard";
import { useSolarData } from "../hooks/useSolarData";
import type { CleaningHistoryEntry, SectorResult } from "../types/robot";
import { formatDateTime, formatMeasurement } from "../utils/format";

export function CleaningPage() {
  const { loading, robots, cleaningHistory, sectorResults, commandRobot, settings, soilingStudy } = useSolarData();
  if (loading) return <LoadingSkeleton />;

  const dateFormat = new Intl.DateTimeFormat("en-CA", { timeZone: settings.timezone });
  const today = dateFormat.format(new Date());
  const completed = cleaningHistory.filter((row) => dateFormat.format(new Date(row.date)) === today);
  const columns: DataTableColumn<CleaningHistoryEntry>[] = [
    { header: "Date", render: (row) => formatDateTime(row.date, settings.timezone) },
    { header: "Site", accessor: "site" },
    { header: "Robot", accessor: "robot" },
    { header: "Duration", accessor: "duration" },
    { header: "Sectors covered", render: (row) => row.sectorsCleaned ?? "—" },
    { header: "Pump runtime", render: (row) => row.pumpUptimeSec === null ? "—" : `${row.pumpUptimeSec.toFixed(1)} s` },
  ];

  const sectorColumns: DataTableColumn<SectorResult>[] = [
    { header: "Time", render: (row) => formatDateTime(row.timestamp, settings.timezone) },
    { header: "Robot", accessor: "robot" },
    { header: "Sector", render: (row) => row.sector ?? "—" },
    { header: "Debris", render: (row) => row.debris?.replace(/_/g, " ") ?? "—" },
    { header: "Action", render: (row) => row.action?.replace(/_/g, " ") ?? "—" },
    { header: "Duration", render: (row) => formatMeasurement(row.durationMs, " ms") },
    { header: "Result", render: (row) => row.success === null ? "—" : row.success ? "Success" : "Failed" }
  ];

  return (
    <div>
      <PageHeader description="Start cleaning cycles and follow robot progress and completed runs." />
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <StatCard title="Robots Available" value={String(robots.filter((robot) => robot.online && robot.status === "Idle").length)}
          subtitle="Ready to dispatch" icon={Bot} tone="green" />
        <StatCard title="Robots Cleaning" value={String(robots.filter((robot) => robot.status === "Cleaning").length)}
          subtitle="Active cleaning runs" icon={Play} tone="blue" />
        <StatCard title="Completed Today" value={String(completed.length)} subtitle="Reported cycles" icon={PanelsTopLeft} tone="green" />
        <StatCard title="Pump Runtime Today" value={`${completed.reduce((sum, row) => sum + (row.pumpUptimeSec ?? 0), 0).toFixed(1)} s`}
          subtitle="Across completed cycles" icon={Waves} tone="blue" />
      </div>
      <div className="mt-6 grid gap-4 xl:grid-cols-2">
        {robots.map((robot) => <RobotCard key={robot.id} robot={robot} timeZone={settings.timezone} onStart={(id) => commandRobot(id, "start")} />)}
        {!robots.length ? <p className="text-sm text-slate-600">No robots are registered.</p> : null}
      </div>
      <section className="mt-6 rounded-lg border border-slate-200 bg-white p-5 shadow-card">
        <h2 className="mb-4 text-base font-bold text-slate-950">Cleaning History</h2>
        <DataTable columns={columns} data={cleaningHistory} getRowKey={(row) => row.id} />
      </section>
      <section className="mt-6 rounded-lg border border-slate-200 bg-white p-5 shadow-card">
        <h2 className="mb-4 text-base font-bold text-slate-950">Recent Sector Results</h2>
        <DataTable columns={sectorColumns} data={sectorResults} getRowKey={(row) => row.id}
          emptyTitle="No sectors reported" emptyDescription="Results appear as the daemon completes each sector." />
      </section>
      {soilingStudy && (
        <div className="mt-6">
          <ChartCard
            title="Solar Output by Cleaning Schedule"
            description={`Uncleaned panel output was ${soilingStudy.lossPct}% lower than daily-cleaned panel output across ${soilingStudy.samples} matched daylight intervals.`}
            actions={<a href={soilingStudy.sourceUrl} target="_blank" rel="noreferrer" className="text-sm font-semibold text-blue-700">
              University of Cyprus dataset
            </a>}
          >
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={soilingStudy.daily} margin={{ right: 16 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip formatter={(value) => `${Number(value).toFixed(1)} Wh`} />
                  <Legend />
                  <Bar dataKey="untreatedWh" name="Uncleaned" fill="#d97706" />
                  <Bar dataKey="seasonalWh" name="Seasonally cleaned" fill="#64748b" />
                  <Bar dataKey="dailyCleanedWh" name="Daily cleaned" fill="#2563eb" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </ChartCard>
        </div>
      )}
    </div>
  );
}
