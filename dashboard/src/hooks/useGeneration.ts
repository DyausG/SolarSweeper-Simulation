import { useEffect, useState } from "react";
import { api } from "../services/api";
import { useSolarData } from "./useSolarData";

export type Timeframe = "Today" | "7 Days" | "30 Days";
interface GenerationPoint {
  time: string;
  actualPower: number;
  expectedPower: number;
  lossPct: number | null;
}
const daysByFrame = { Today: "1", "7 Days": "7", "30 Days": "30" };

export function useGeneration(timeframe: Timeframe, siteId?: string) {
  const { settings, telemetry } = useSolarData();
  const latest = telemetry.reduce((latest, reading) => reading.timestamp > latest ? reading.timestamp : latest, "");
  const query = new URLSearchParams({ days: daysByFrame[timeframe] });
  if (siteId) query.set("siteId", siteId);
  const url = `/generation?${query}`;
  const [result, setResult] = useState<{ url: string; points: GenerationPoint[]; error?: string }>();
  useEffect(() => {
    const controller = new AbortController();
    api<GenerationPoint[]>(url, { signal: controller.signal }).then((points) => setResult({ url, points }))
      .catch((error) => {
        if (!controller.signal.aborted) setResult({ url, points: [], error: String(error.message) });
      });
    return () => controller.abort();
  }, [url, latest, settings.timezone]);
  return result?.url === url ? result : { points: [], error: undefined };
}
