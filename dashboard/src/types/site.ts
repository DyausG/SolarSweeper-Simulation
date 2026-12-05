export type SiteHealth = "Normal" | "Power Loss" | "Cleaning" | "Offline" | "Warning";

export interface SolarSite {
  id: string;
  name: string;
  shortName: string;
  location: string;
  capacityMw: number;
  panels: number;
  recorded?: boolean;
  onlineDevices: number;
  totalDevices: number;
  currentProductionMw: number | null;
  expectedProductionMw: number | null;
  powerLossPct: number | null;
  cleaningStatus: string;
  weatherCondition: string;
  health: SiteHealth;
  ambientTempC: number | null;
  panelTempC: number | null;
  humidityPct: number | null;
  irradianceWm2: number | null;
  windKph: number | null;
  lastCleaning: string | null;
  nextCleaning: string;
  robotState: string;
  waterTankPct: number | null;
  cleaningProgressPct: number | null;
  sweptAreaPct: number | null;
  modelCleanlinessPct: number | null;
  reservoirMl: number | null;
  waterUsedMl: number | null;
}

export interface PortfolioSummary {
  totalSites: number;
  activeDevices: number;
  currentPowerMw: number | null;
  estimatedPowerLossPct: number | null;
  activeAlerts: number;
  cleaningRobotsActive: number;
}
