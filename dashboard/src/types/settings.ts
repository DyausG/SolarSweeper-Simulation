export interface DashboardSettings {
  refreshIntervalSec: number;
  timezone: string;
  notifications: {
    powerLoss: boolean;
    deviceOffline: boolean;
    cleaning: boolean;
    emergency: boolean;
  };
}
