import { Pause, Play } from "lucide-react";
import { useEffect, useState } from "react";
import type { CleaningRobot, RobotAction, RobotCommandResult } from "../types/robot";
import { formatDateTime, formatMeasurement } from "../utils/format";
import { StatusBadge } from "./StatusBadge";

interface RobotCardProps {
  robot: CleaningRobot;
  timeZone: string;
  onCommand: (robotId: string, action: RobotAction) => Promise<RobotCommandResult | undefined>;
}

const actionLabels = { start: "Start Cleaning", pause: "Pause Cleaning", resume: "Resume Cleaning" };
type CleaningAction = keyof typeof actionLabels;

export function RobotCard({ robot, timeZone, onCommand }: RobotCardProps) {
  const [sending, setSending] = useState<CleaningAction | null>(null);
  const [confirmed, setConfirmed] = useState<{ id: string; action: CleaningAction } | null>(null);
  const command = robot.lastCommand;
  const awaitingSnapshot = confirmed && confirmed.id !== command?.id ? confirmed.action : null;
  const pending = sending ?? awaitingSnapshot ?? (command?.status === "Pending" ? command.action : null);
  const action = robot.status === "Paused" ? "resume" :
    robot.supportsPause && (robot.status === "Cleaning" || pending === "start") ? "pause" : "start";
  const available = action === "pause" ? robot.canPause :
    action === "resume" ? robot.supportsPause : robot.status === "Idle";
  const Icon = action === "pause" ? Pause : Play;

  useEffect(() => {
    if (!confirmed) return;
    if (command?.id === confirmed.id) {
      setConfirmed(null);
      return;
    }
    const timer = window.setTimeout(() => setConfirmed(null), 3000);
    return () => window.clearTimeout(timer);
  }, [confirmed, command?.id]);

  async function send() {
    setSending(action);
    try {
      const result = await onCommand(robot.id, action);
      if (result?.status === "Confirmed") setConfirmed({ id: result.id, action });
    } finally {
      setSending(null);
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
        <Metric label="Swept area" value={formatMeasurement(robot.sweptAreaPct, "%")} />
        <Metric label="Model cleanliness" value={formatMeasurement(robot.modelCleanlinessPct, "%")} />
        <Metric label="Water used" value={formatMeasurement(robot.waterUsedMl, " mL")} />
        <Metric label="Reservoir" value={formatMeasurement(robot.reservoirMl, " mL")} />
      </div>
      {robot.progressPct !== null ? (
        <div className="mt-4 h-2 rounded-full bg-slate-100" role="progressbar" aria-label="Sector progress"
          aria-valuemin={0} aria-valuemax={100} aria-valuenow={robot.progressPct}>
          <div className="h-2 rounded-full bg-blue-600" style={{ width: `${robot.progressPct}%` }} />
        </div>
      ) : null}
      {command ? <p className="mt-3 text-sm text-slate-600">Last command · {command.action} · {command.status}</p> : null}
      <button type="button" disabled={Boolean(pending) || !robot.online || !available}
        onClick={send}
        className="mt-4 inline-flex items-center gap-2 rounded-lg bg-blue-600 px-3 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:bg-slate-300">
        <Icon className="h-4 w-4" />
        {pending === "pause" ? "Pausing after this sector…" : actionLabels[action]}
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
