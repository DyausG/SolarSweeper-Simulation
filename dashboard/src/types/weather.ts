export interface ForecastDay {
  day: string;
  condition: string;
  highC: number;
  lowC: number;
  cloudCoverPct: number | null;
  precipitationChancePct: number | null;
  irradianceWm2: number | null;
}

export interface WeatherSnapshot {
  siteId: string;
  site: string;
  temperatureC: number;
  humidityPct: number | null;
  condition: string;
  cloudCoverPct: number | null;
  windKph: number | null;
  precipitationChancePct: number | null;
  irradianceWm2: number | null;
  recommendation: string;
  forecast: ForecastDay[];
  observedAt?: string;
}
