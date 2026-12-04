import { Play } from "lucide-react";
import { useState } from "react";
import type { CleaningRobot } from "../types/robot";
import { formatDateTime, formatMeasurement } from "../utils/format";
import { StatusBadge } from "./StatusBadge";

interface RobotCardProps {
  robot: CleaningRobot;
  timeZone: string;
  onStart: (robotId: string) => Promise<void>;
}

export function RobotCard({ robot, timeZone, onStart }: RobotCardProps) {
  const [sending, setSending] = useState(false);
  const command = robot.lastCommand;

  async function start() {
    setSending(true);
    try {
      await onStart(robot.id);
    } finally {
      setSending(false);
    }
  }

  return (
    <article className="rounded-lg border border-slate-200 bg-white p-4 shadow-card">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 className="font-bold text-slate-950">{robot.name}</h3>
          <p className="mt-1 text-sm text-slate-500">{robot.currentSite}</p>
        </div>
        <StatusBadge status={robot.status} />
      </div>
      <div className="mt-4 grid gap-3 text-sm sm:grid-cols-2">
        <Metric label="Edge state" value={robot.edgeState ?? "Waiting for heartbeat"} />
        <Metric label="Last heartbeat" value={formatDateTime(robot.lastSeen, timeZone)} />
        <Metric label="Section" value={robot.section} />
        <Metric label="CPU temperature" value={formatMeasurement(robot.cpuTempC, " °C")} />
      </div>
      {robot.progressPct !== null ? (
        <div className="mt-4 h-2 rounded-full bg-slate-100" role="progressbar" aria-label="Sector progress"
          aria-valuemin={0} aria-valuemax={100} aria-valuenow={robot.progressPct}>
          <div className="h-2 rounded-full bg-blue-600" style={{ width: `${robot.progressPct}%` }} />
        </div>
      ) : null}
      {command ? <p className="mt-3 text-sm text-slate-600">Last command · {command.action} · {command.status}</p> : null}
      <button type="button" disabled={sending || !robot.online || robot.status !== "Idle" || command?.status === "Pending"}
        onClick={start}
        className="mt-4 inline-flex items-center gap-2 rounded-lg bg-blue-600 px-3 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:bg-slate-300">
        <Play className="h-4 w-4" />
        {sending ? "Awaiting edge…" : "Start Cleaning"}
      </button>
    </article>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg bg-slate-50 p-3">
      <p className="text-xs font-semibold uppercase text-slate-500">{label}</p>
      <p className="mt-1 truncate font-bold text-slate-900">{value}</p>
    </div>
  );
}
