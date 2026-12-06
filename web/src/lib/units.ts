import type { Units } from "./types";

// python-OBD reports metric units; convert for display when imperial is chosen.
type Conv = { unit: string; f: (v: number) => number };

const IMPERIAL: Record<string, Conv> = {
  kph: { unit: "mph", f: (v) => v * 0.621371 },
  "km/h": { unit: "mph", f: (v) => v * 0.621371 },
  km: { unit: "mi", f: (v) => v * 0.621371 },
  "°C": { unit: "°F", f: (v) => v * 1.8 + 32 },
  degC: { unit: "°F", f: (v) => v * 1.8 + 32 },
  kPa: { unit: "psi", f: (v) => v * 0.145038 },
  "g/s": { unit: "lb/min", f: (v) => v * 0.132277 },
  "L/h": { unit: "gal/h", f: (v) => v * 0.264172 },
};

const PRETTY: Record<string, string> = {
  kph: "km/h",
  degC: "°C",
  percent: "%",
  count: "",
  revolutions_per_minute: "rpm",
  "rpm": "rpm",
};

export function convert(value: number | null, unit: string | null, units: Units):
  { value: number | null; unit: string } {
  const u = unit ?? "";
  if (value === null || units === "metric" || !IMPERIAL[u]) {
    return { value, unit: PRETTY[u] ?? u };
  }
  const c = IMPERIAL[u];
  return { value: c.f(value), unit: c.unit };
}

/** Convert a gauge bound (given in the sensor's metric unit) the same way. */
export function convertBound(v: number | null, unit: string | null, units: Units): number | null {
  if (v === null) return null;
  return convert(v, unit, units).value;
}

export function fmt(value: number | null | undefined, decimals = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return value.toLocaleString(undefined, {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}

export function maskVin(vin: string, mask: boolean): string {
  if (!mask || vin.length < 17) return vin;
  return vin.slice(0, 3) + "•".repeat(8) + vin.slice(11, 13) + "••••";
}

export function timeAgo(ts: number, lang: "en" | "de" = "en"): string {
  const s = Math.max(0, Date.now() / 1000 - ts);
  const rtf = new Intl.RelativeTimeFormat(lang, { numeric: "auto" });
  if (s < 60) return rtf.format(-Math.round(s), "second");
  if (s < 3600) return rtf.format(-Math.round(s / 60), "minute");
  if (s < 86400) return rtf.format(-Math.round(s / 3600), "hour");
  return rtf.format(-Math.round(s / 86400), "day");
}

export function dateTime(ts: number, lang: "en" | "de" = "en"): string {
  return new Date(ts * 1000).toLocaleString(lang === "de" ? "de-DE" : "en-GB", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

export function duration(seconds: number): string {
  const s = Math.round(seconds);
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const r = s % 60;
  return h ? `${h}h ${m}m` : m ? `${m}m ${r}s` : `${r}s`;
}
