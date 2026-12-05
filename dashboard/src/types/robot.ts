export type RobotStatus = "Idle" | "Cleaning" | "Paused" | "Emergency Stopped" | "Maintenance" | "Offline";
export type RobotAction = "start" | "pause" | "resume" | "stop" | "reset";

export interface RobotCommand {
  id: string;
  action: RobotAction;
  status: "Pending" | "Confirmed" | "Unconfirmed";
}

export type RobotCommandResult = Pick<RobotCommand, "id" | "status">;

export interface CleaningRobot {
  id: string;
  name: string;
  currentSiteId: string;
  currentSite: string;
  status: RobotStatus;
  online: boolean;
  supportsPause: boolean;
  canPause: boolean;
  edgeState: string | null;
  lastSeen: string | null;
  lastCommand: RobotCommand | null;
  batteryPct: number | null;
  waterTankPct: number | null;
  progressPct: number | null;
  sweptAreaPct: number | null;
  modelCleanlinessPct: number | null;
  reservoirMl: number | null;
  waterUsedMl: number | null;
  section: string;
  cpuTempC: number | null;
  uptimeSec: number | null;
}

export interface CleaningHistoryEntry {
  id: string;
  date: string;
  site: string;
  robot: string;
  duration: string;
  sectorsCleaned: number | null;
  pumpUptimeSec: number | null;
  status: "Completed";
}

export interface SectorResult {
  id: string;
  timestamp: string;
  robot: string;
  sector: number | null;
  debris: string | null;
  action: string | null;
  durationMs: number | null;
  success: boolean | null;
}
