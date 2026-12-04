export function formatMeasurement(value: number | null, unit = "", decimals?: number): string {
  if (value === null) return "—";
  return `${decimals === undefined ? value : value.toFixed(decimals)}${unit}`;
}

export const formatPercent = (value: number | null) => formatMeasurement(value, "%", 1);
export const formatKw = (value: number | null) => formatMeasurement(value, " kW", 2);
export const formatMw = (value: number | null) => formatMeasurement(value, " MW", 2);

export function formatDateTime(timestamp: string | null, timeZone?: string): string {
  return timestamp ? new Date(timestamp).toLocaleString([], {
    timeZone, month: "short", day: "numeric", hour: "2-digit", minute: "2-digit"
  }) : "—";
}
