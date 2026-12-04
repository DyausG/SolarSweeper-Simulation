export type RobotStatus = "Idle" | "Cleaning" | "Emergency Stopped" | "Maintenance" | "Offline";
export type RobotAction = "start" | "stop" | "reset";

export interface RobotCommand {
  id: string;
  action: RobotAction;
  status: "Pending" | "Confirmed" | "Unconfirmed";
}

export interface CleaningRobot {
  id: string;
  name: string;
  currentSiteId: string;
  currentSite: string;
  status: RobotStatus;
  online: boolean;
  edgeState: string | null;
  lastSeen: string | null;
  lastCommand: RobotCommand | null;
  batteryPct: number | null;
  waterTankPct: number | null;
  progressPct: number | null;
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
