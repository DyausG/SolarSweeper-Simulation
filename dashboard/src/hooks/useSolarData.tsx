import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { api, ApiError, WS_URL } from "../services/api";
import type { ActivityEntry } from "../types/activity";
import type { AlertStatus, SolarAlert } from "../types/alert";
import type { Device } from "../types/device";
import type { CleaningHistoryEntry, CleaningRobot, RobotAction, RobotCommandResult, SectorResult } from "../types/robot";
import type { DashboardSettings } from "../types/settings";
import type { PortfolioSummary, SolarSite } from "../types/site";
import type { TelemetryReading } from "../types/telemetry";
import type { WeatherSnapshot } from "../types/weather";
import { useToast } from "./useToast";

interface Snapshot {
  mode: "demo" | "live";
  mqttOnline: boolean;
  recording: { name: string; url: string; start: string; end: string } | null;
  soilingStudy: {
    sourceUrl: string;
    samples: number;
    lossPct: number;
    daily: { date: string; untreatedWh: number; seasonalWh: number; dailyCleanedWh: number }[];
  } | null;
  summary: PortfolioSummary;
  sites: SolarSite[];
  devices: Device[];
  alerts: SolarAlert[];
  robots: CleaningRobot[];
  cleaningHistory: CleaningHistoryEntry[];
  telemetry: TelemetryReading[];
  sectorResults: SectorResult[];
  weather: WeatherSnapshot[];
  activities: ActivityEntry[];
  settings: DashboardSettings;
  connection: { mqttHost: string; mqttPort: number; weatherProvider: string };
}

interface SolarDataContextValue extends Snapshot {
  loading: boolean;
  connected: boolean;
  error: string;
  updateAlertStatus: (id: string, status: AlertStatus) => Promise<void>;
  commandRobot: (id: string, action: RobotAction) => Promise<RobotCommandResult | undefined>;
  updateSettings: (settings: DashboardSettings) => Promise<boolean>;
}

const empty: Snapshot = {
  mode: "live", mqttOnline: false, recording: null, soilingStudy: null, summary: {
    totalSites: 0, activeDevices: 0, activeAlerts: 0, cleaningRobotsActive: 0,
    currentPowerMw: null, estimatedPowerLossPct: null
  },
  sectorResults: [], sites: [], robots: [], devices: [], alerts: [], cleaningHistory: [], telemetry: [], weather: [], activities: [],
  settings: { refreshIntervalSec: 3, timezone: "Asia/Kolkata", notifications: {
    powerLoss: true, deviceOffline: true, cleaning: true, emergency: true
  } },
  connection: { mqttHost: "", mqttPort: 1883, weatherProvider: "" }
};
const SolarDataContext = createContext<SolarDataContextValue | undefined>(undefined);

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : "Request failed";
}

export function SolarDataProvider({ children }: { children: ReactNode }) {
  const { addToast } = useToast();
  const [snapshot, setSnapshot] = useState(empty);
  const [loading, setLoading] = useState(true);
  const [connected, setConnected] = useState(false);
  const [error, setError] = useState("");
  const last = useRef<Snapshot>();
  const addToastRef = useRef(addToast);
  addToastRef.current = addToast;

  useEffect(() => {
    let active = true;
    let timer: number;
    let socket: WebSocket | undefined;
    const controller = new AbortController();

    function apply(next: Snapshot) {
      const old = last.current;
      if (old) {
        const notifications = next.settings.notifications;
        const knownAlerts = new Set(old.alerts.map((alert) => alert.id));
        for (const alert of next.alerts.filter((item) => item.status === "New" && !knownAlerts.has(item.id))) {
          if (alert.type === "Power Loss Detected" ? notifications.powerLoss : notifications.emergency) {
            addToastRef.current(alert.type, alert.message, alert.severity === "Critical" ? "error" : "warning");
          }
        }
        if (notifications.cleaning && next.cleaningHistory[0]?.id !== old.cleaningHistory[0]?.id && next.cleaningHistory[0]) {
          addToastRef.current("Cleaning completed", next.cleaningHistory[0].robot, "success");
        }
        if (notifications.deviceOffline) {
          for (const robot of next.robots.filter((item) => !item.online && old.robots.some((before) => before.id === item.id && before.online))) {
            addToastRef.current("Edge connection lost", robot.name, "warning");
          }
        }
      }
      last.current = next;
      setSnapshot(next);
      setLoading(false);
      setError("");
    }

    async function reconnect() {
      try {
        const next = await api<Snapshot>("/dashboard", { signal: controller.signal });
        if (active) apply(next);
      } catch (failure) {
        if (!active) return;
        setLoading(false);
        setError(errorMessage(failure));
        if (failure instanceof ApiError && failure.status === 401) {
          window.location.reload();
          return;
        }
      }
      if (!active) return;
      socket = new WebSocket(WS_URL);
      socket.onopen = () => { if (active) setConnected(true); };
      socket.onmessage = (event) => { if (active) apply(JSON.parse(event.data) as Snapshot); };
      socket.onclose = () => {
        if (!active) return;
        setConnected(false);
        timer = window.setTimeout(reconnect, (last.current?.settings.refreshIntervalSec ?? 3) * 1000);
      };
    }

    void reconnect();
    return () => {
      active = false;
      controller.abort();
      window.clearTimeout(timer);
      socket?.close();
    };
  }, []);

  const updateAlertStatus = useCallback(async (id: string, status: AlertStatus) => {
    try {
      await api(`/alerts/${encodeURIComponent(id)}?status=${status}`, { method: "PATCH" });
      addToast(`Alert ${status.toLowerCase()}`, "The alert history has been updated.", "success");
    } catch (failure) {
      addToast("Alert update failed", errorMessage(failure), "error");
    }
  }, [addToast]);

  const commandRobot = useCallback(async (id: string, action: RobotAction) => {
    try {
      const result = await api<RobotCommandResult>(`/robots/${encodeURIComponent(id)}/commands/${action}`, { method: "POST" });
      if (result.status === "Confirmed") {
        const labels = {
          start: "Cleaning started", pause: "Cleaning paused", resume: "Cleaning resumed",
          stop: "Stop latched", reset: "Fault reset confirmed"
        };
        addToast(labels[action], `${id} reported the requested state.`, action === "stop" ? "warning" : "success");
      } else {
        const message = action === "stop" ? "Use the local emergency stop and check the machine." : "Check the robot state before retrying.";
        addToast("Robot command unconfirmed", message, "warning");
      }
      return result;
    } catch (failure) {
      addToast("Robot command failed", errorMessage(failure), "error");
    }
  }, [addToast]);

  const updateSettings = useCallback(async (settings: DashboardSettings) => {
    try {
      await api("/settings", { method: "PUT", body: JSON.stringify(settings) });
      addToast("Settings saved", "Dashboard preferences were updated.", "success");
      return true;
    } catch (failure) {
      addToast("Settings update failed", errorMessage(failure), "error");
      return false;
    }
  }, [addToast]);

  const value = useMemo(() => ({ ...snapshot, loading, connected, error, updateAlertStatus, commandRobot, updateSettings }),
    [snapshot, loading, connected, error, updateAlertStatus, commandRobot, updateSettings]);
  return <SolarDataContext.Provider value={value}>{children}</SolarDataContext.Provider>;
}

export function useSolarData() {
  const context = useContext(SolarDataContext);
  if (!context) throw new Error("useSolarData must be used inside SolarDataProvider");
  return context;
}
