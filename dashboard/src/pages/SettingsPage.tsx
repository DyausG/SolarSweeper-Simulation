import { Save } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { PageHeader } from "../components/PageHeader";
import { LoadingSkeleton } from "../components/LoadingSkeleton";
import { useSolarData } from "../hooks/useSolarData";
import type { DashboardSettings } from "../types/settings";

const notificationLabels: Record<keyof DashboardSettings["notifications"], string> = {
  powerLoss: "Power loss alerts", deviceOffline: "Robot connection lost",
  cleaning: "Completed cleaning cycles", emergency: "Emergency stops and edge faults"
};

export function SettingsPage() {
  const { settings, connection, mqttOnline, connected, updateSettings, loading } = useSolarData();
  const [draft, setDraft] = useState(settings);
  const [saving, setSaving] = useState(false);
  const saved = JSON.stringify(settings);
  useEffect(() => setDraft(JSON.parse(saved) as DashboardSettings), [saved]);

  if (loading) return <LoadingSkeleton />;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    try {
      await updateSettings(draft);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div>
      <PageHeader description="Dashboard preferences and connection status." />
      <form onSubmit={submit} className="grid gap-6 xl:grid-cols-2">
        <section className="space-y-4 rounded-lg border border-slate-200 bg-white p-5 shadow-card">
          <h2 className="font-bold text-slate-950">Dashboard preferences</h2>
          <label className="block text-sm font-semibold">
            Reconnect interval (seconds)
            <input className="mt-2 block w-full rounded-lg border border-slate-200 p-2" type="number" min="1" max="60" required
              value={draft.refreshIntervalSec} onChange={(event) => setDraft({ ...draft, refreshIntervalSec: Number(event.target.value) })} />
          </label>
          <label className="block text-sm font-semibold">
            Display and reporting timezone
            <input className="mt-2 block w-full rounded-lg border border-slate-200 p-2" required maxLength={80}
              value={draft.timezone} onChange={(event) => setDraft({ ...draft, timezone: event.target.value })} />
          </label>
        </section>
        <section className="space-y-4 rounded-lg border border-slate-200 bg-white p-5 shadow-card">
          <h2 className="font-bold text-slate-950">Connections</h2>
          <dl className="space-y-3 text-sm">
            <div><dt className="font-semibold">MQTT broker</dt><dd>{connection.mqttHost}:{connection.mqttPort} · {mqttOnline ? "Connected" : "Disconnected"}</dd></div>
            <div><dt className="font-semibold">Dashboard stream</dt><dd>{connected ? "Connected" : "Reconnecting"}</dd></div>
            <div><dt className="font-semibold">Weather provider</dt><dd>{connection.weatherProvider}</dd></div>
          </dl>
        </section>
        <section className="space-y-3 rounded-lg border border-slate-200 bg-white p-5 shadow-card xl:col-span-2">
          <h2 className="font-bold text-slate-950">Dashboard notifications</h2>
          {(Object.keys(notificationLabels) as (keyof DashboardSettings["notifications"])[]).map((key) => (
            <label key={key} className="flex items-center justify-between gap-3 rounded-lg bg-slate-50 p-3 text-sm font-semibold">
              {notificationLabels[key]}
              <input type="checkbox" checked={draft.notifications[key]}
                onChange={(event) => setDraft({ ...draft, notifications: { ...draft.notifications, [key]: event.target.checked } })} />
            </label>
          ))}
        </section>
        <div>
          <button type="submit" disabled={saving} className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-5 py-3 text-sm font-bold text-white disabled:bg-slate-300">
            <Save className="h-4 w-4" />{saving ? "Saving…" : "Save Settings"}
          </button>
        </div>
      </form>
    </div>
  );
}
