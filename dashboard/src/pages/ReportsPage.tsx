import { CalendarDays, Download, FileText, Gauge, PanelsTopLeft, Zap } from "lucide-react";
import { useEffect, useState } from "react";
import {
  Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis
} from "recharts";
import { ChartCard } from "../components/ChartCard";
import { DataTable, type DataTableColumn } from "../components/DataTable";
import { PageHeader } from "../components/PageHeader";
import { StatCard } from "../components/StatCard";
import { useSolarData } from "../hooks/useSolarData";
import { api } from "../services/api";
import type { CleaningHistoryEntry } from "../types/robot";
import { exportCsv } from "../utils/csv";
import { formatDateTime, formatMeasurement, formatPercent } from "../utils/format";

interface Report {
  daily: { label: string; generated: number; expected: number; lost: number; lossPct: number | null }[];
  cycles: CleaningHistoryEntry[];
  generatedMwh: number | null;
  expectedMwh: number | null;
  lostMwh: number | null;
  efficiencyPct: number | null;
}

function inputDate(date: Date, timeZone: string) {
  const parts = new Intl.DateTimeFormat("en", { timeZone, year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(date);
  return ["year", "month", "day"].map((type) => parts.find((part) => part.type === type)?.value).join("-");
}

export function ReportsPage() {
  const { settings, cleaningHistory, recording } = useSolarData();
  const timeZone = settings.timezone;
  const end = recording ? Date.parse(recording.end) : Date.now();
  const [fromOverride, setFromDate] = useState<string>();
  const [toOverride, setToDate] = useState<string>();
  const fromDate = fromOverride ?? inputDate(new Date(end - 6 * 86400_000), timeZone);
  const toDate = toOverride ?? inputDate(new Date(end), timeZone);
  const [report, setReport] = useState<Report>();
  const [error, setError] = useState("");
  const lastCycle = cleaningHistory[0]?.id;

  useEffect(() => {
    const controller = new AbortController();
    setReport(undefined);
    setError("");
    if (!fromDate || !toDate || fromDate > toDate) {
      setError("Choose a valid start and end date.");
      return;
    }
    const query = new URLSearchParams({ start: fromDate, end: toDate });
    api<Report>(`/reports?${query}`, { signal: controller.signal }).then(setReport).catch((failure) => {
      if (!controller.signal.aborted) setError(failure.message);
    });
    return () => controller.abort();
  }, [fromDate, toDate, timeZone, lastCycle]);

  const columns: DataTableColumn<CleaningHistoryEntry>[] = [
    { header: "Date", render: (row) => formatDateTime(row.date, timeZone) },
    { header: "Site", accessor: "site" },
    { header: "Robot", accessor: "robot" },
    { header: "Duration", accessor: "duration" },
    { header: "Sectors covered", render: (row) => row.sectorsCleaned ?? "—" },
    { header: "Pump runtime", render: (row) => formatMeasurement(row.pumpUptimeSec, " s", 1) }
  ];

  return (
    <div>
      <PageHeader description={`Energy and cleaning results · ${timeZone}`}
        actions={<div className="flex flex-wrap gap-2 print:hidden">
          {recording && <button type="button" onClick={() => {
            const today = Date.now();
            setFromDate(inputDate(new Date(today - 6 * 86400_000), timeZone));
            setToDate(inputDate(new Date(today), timeZone));
          }} className="rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-700">
            Recent Robot Runs
          </button>}
          <label className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm">
            <CalendarDays className="h-4 w-4 text-blue-600" />
            From <input type="date" value={fromDate} onChange={(event) => setFromDate(event.target.value)} />
          </label>
          <label className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm">
            To <input type="date" value={toDate} onChange={(event) => setToDate(event.target.value)} />
          </label>
          <button type="button" disabled={!report?.daily.length}
            onClick={() => report && exportCsv("solar-sweeper-energy.csv", report.daily)}
            className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white disabled:bg-slate-300">
            <Download className="h-4 w-4" /> Export CSV
          </button>
          <button type="button" disabled={!report} onClick={() => window.print()}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-semibold disabled:text-slate-400">
            <FileText className="h-4 w-4" /> Print / Save PDF
          </button>
        </div>}
      />
      {error ? <p role="alert" className="mb-4 text-sm text-red-700">{error}</p> : null}
      {!report ? (!error ? <p role="status">Loading report…</p> : null) : (
        <>
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            <StatCard title="Generation Efficiency" value={formatPercent(report.efficiencyPct)} subtitle="Generated divided by expected energy" icon={Gauge} tone="green" />
            <StatCard title="Energy Generated" value={formatMeasurement(report.generatedMwh, " MWh", 2)} subtitle={recording ? "Recorded NIST DC energy" : "Integrated meter readings"} icon={Zap} tone="blue" />
            <StatCard title="Estimated Energy Lost" value={formatMeasurement(report.lostMwh, " MWh", 2)} subtitle="Daily shortfall against expected output" icon={PanelsTopLeft} tone="amber" />
            <StatCard title="Cleaning Cycles" value={String(report.cycles.length)} subtitle="Completed runs reported by the edge" icon={FileText} tone="blue" />
          </div>
          {report.daily.length ? (
            <div className="mt-6 grid gap-6 xl:grid-cols-2">
              <ChartCard title="Daily Energy (MWh)">
                <div className="h-80">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={report.daily}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="label" tick={{ fontSize: 12 }} /><YAxis /><Tooltip /><Legend />
                      <Bar dataKey="generated" name="Generated" fill="#2563eb" />
                      <Bar dataKey="expected" name="Expected" fill="#0f766e" />
                      <Bar dataKey="lost" name="Estimated loss" fill="#f59e0b" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </ChartCard>
              <ChartCard title="Daily Estimated Power Loss (%)">
                <div className="h-80">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={report.daily}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="label" tick={{ fontSize: 12 }} /><YAxis /><Tooltip />
                      <Line type="monotone" dataKey="lossPct" name="Power loss (%)" stroke="#d97706" strokeWidth={3} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </ChartCard>
            </div>
          ) : <p className="mt-4 text-sm text-slate-600">No meter readings in the selected range.</p>}
          <section className="mt-6 rounded-lg border border-slate-200 bg-white p-5 shadow-card">
            <h2 className="mb-4 font-bold">Completed Cleaning Cycles</h2>
            <DataTable columns={columns} data={report.cycles} getRowKey={(row) => row.id} emptyTitle="No completed cycles" emptyDescription="No runs were recorded in this period." />
          </section>
        </>
      )}
    </div>
  );
}
