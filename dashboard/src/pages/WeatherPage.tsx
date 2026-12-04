import { formatMeasurement } from "../utils/format";
import { CloudSun, Droplets, Gauge } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useMemo, useState } from "react";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import solarSweeperMark from "../assets/mark-for-light-bg.svg";
import { ChartCard } from "../components/ChartCard";
import { LoadingSkeleton } from "../components/LoadingSkeleton";
import { PageHeader } from "../components/PageHeader";
import { WeatherCard } from "../components/WeatherCard";
import { useSolarData } from "../hooks/useSolarData";

export function WeatherPage() {
  const { loading, weather, settings, recording } = useSolarData();
  const [selectedSiteId, setSelectedSiteId] = useState("gamma");
  const selectedWeather = useMemo(
    () => weather.find((snapshot) => snapshot.siteId === selectedSiteId) ?? weather[0],
    [selectedSiteId, weather]
  );

  if (loading) {
    return <LoadingSkeleton />;
  }

  if (recording) {
    const recordedAt = new Date(recording.end).toLocaleString([], {
      timeZone: settings.timezone, dateStyle: "medium", timeStyle: "short"
    });
    return (
      <div>
        <PageHeader description={`NIST array observations from ${recordedAt} · ${settings.timezone}`} />
        <div className="grid gap-4 xl:grid-cols-3">
          {weather.map((sample) => <WeatherCard key={sample.siteId} weather={sample} />)}
        </div>
      </div>
    );
  }

  return (
    <div>
      <PageHeader
        description="Site weather view connecting cloud cover, precipitation probability, wind, irradiance, and cleaning recommendations."
      />

      <div className="grid gap-4 xl:grid-cols-3">
        {weather.map((snapshot) => (
          <button key={snapshot.siteId} type="button" onClick={() => setSelectedSiteId(snapshot.siteId)} className="text-left">
            <WeatherCard weather={snapshot} />
          </button>
        ))}
      </div>

      {selectedWeather ? (
        <div className="mt-6 grid gap-6 xl:grid-cols-[minmax(0,1.5fr)_minmax(320px,0.8fr)]">
          <ChartCard
            title="Site Forecast"
            description={`${selectedWeather.site} forecast with cloud cover, rain probability, and solar irradiance estimate.`}
          >
            <div className="h-80">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={selectedWeather.forecast} margin={{ top: 10, right: 24, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="day" tick={{ fontSize: 12 }} />
                  <YAxis tick={{ fontSize: 12 }} />
                  <Tooltip />
                  <Line type="monotone" dataKey="irradianceWm2" name="Irradiance W/m2" stroke="#2563eb" strokeWidth={3} />
                  <Line type="monotone" dataKey="cloudCoverPct" name="Cloud Cover %" stroke="#64748b" strokeWidth={2} />
                  <Line type="monotone" dataKey="precipitationChancePct" name="Rain Chance %" stroke="#0f766e" strokeWidth={2} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </ChartCard>

          <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-card">
            <div className="flex items-start gap-3">
              <span className="shrink-0 rounded-lg bg-blue-50 p-3">
                <img src={solarSweeperMark} alt="" className="size-6 object-contain" />
              </span>
              <div>
                <h2 className="text-base font-bold text-slate-950">Cleaning Recommendation</h2>
                <p className="mt-2 text-sm leading-6 text-slate-600">{selectedWeather.recommendation}</p>
              </div>
            </div>
            <div className="mt-5 grid gap-3">
              <WeatherMetric icon={CloudSun} label="Condition" value={selectedWeather.condition} />
              <WeatherMetric icon={Droplets} label="Humidity" value={formatMeasurement(selectedWeather.humidityPct, "%")} />
              <WeatherMetric icon={Gauge} label="Solar Irradiance" value={formatMeasurement(selectedWeather.irradianceWm2, " W/m²")} />
            </div>
            <div className="mt-5 h-44">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={selectedWeather.forecast}>
                  <XAxis dataKey="day" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="precipitationChancePct" name="Rain Chance %" fill="#60a5fa" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </section>
        </div>
      ) : <p className="text-sm text-slate-600">Weather is unavailable for the registered sites.</p>}
    </div>
  );
}

function WeatherMetric({ icon: Icon, label, value }: { icon: LucideIcon; label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-3 rounded-lg bg-slate-50 p-3 text-sm">
      <span className="flex items-center gap-2 text-slate-600">
        <Icon className="h-4 w-4 text-blue-600" />
        {label}
      </span>
      <span className="text-right font-bold text-slate-950">{value}</span>
    </div>
  );
}
