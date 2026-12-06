"use client";

import * as React from "react";
import { Area, AreaChart, CartesianGrid, Line, LineChart, XAxis, YAxis } from "recharts";

import { ChartContainer, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@/components/ui/chart";
import { BarMeter, Gauge } from "@/components/gauge";
import { useLiveVersion, useObd } from "@/components/obd-provider";
import { useNow } from "@/hooks/use-client";
import type { SensorMeta } from "@/lib/types";
import { convert, convertBound, fmt } from "@/lib/units";
import { cn } from "@/lib/utils";

const STALE_S = 10;

/** Latest reading of a sensor, converted to the chosen units. */
export function useSensor(name: string) {
  const { store, units } = useObd();
  useLiveVersion([name]);
  const now = useNow(2000);
  const s = store.latest.get(name);
  const c = convert(typeof s?.value === "number" ? s.value : null, s?.unit ?? null, units);
  const stale = !s || (now > 0 && now - s.t > STALE_S);
  return { value: c.value, unit: c.unit, rawUnit: s?.unit ?? null, text: s?.text ?? null, t: s?.t, stale, has: !!s };
}

function bounds(meta: SensorMeta, rawUnit: string | null, units: "metric" | "imperial") {
  const lo = convertBound(meta.min, rawUnit, units) ?? 0;
  const hi = convertBound(meta.max, rawUnit, units) ?? 100;
  return {
    min: Math.min(lo, hi),
    max: Math.max(lo, hi),
    warn: convertBound(meta.warn, rawUnit, units),
    warnLow: convertBound(meta.warn_low, rawUnit, units),
  };
}

export function LiveGauge({ meta, className }: { meta: SensorMeta; className?: string }) {
  const { units } = useObd();
  const s = useSensor(meta.name);
  const b = bounds(meta, s.rawUnit, units);
  return (
    <Gauge
      className={className}
      value={s.value}
      {...b}
      label={meta.label}
      unit={s.unit}
      decimals={meta.decimals}
      stale={s.has && s.stale}
    />
  );
}

export function Sparkline({ name, className }: { name: string; className?: string }) {
  const { store, units } = useObd();
  useLiveVersion([name]);
  const data = (store.history.get(name) ?? []).slice(-60).map((p) => ({
    t: p.t,
    v: convert(typeof p.value === "number" ? p.value : null, p.unit, units).value,
  }));
  if (data.length < 2) return <div className={cn("h-10", className)} />;
  return (
    <ChartContainer config={{ v: { label: name, color: "var(--chart-1)" } }} className={cn("h-10 w-full aspect-auto", className)}>
      <AreaChart data={data} margin={{ top: 2, bottom: 2, left: 0, right: 0 }}>
        <defs>
          <linearGradient id={`spark-${name}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="var(--color-v)" stopOpacity={0.35} />
            <stop offset="100%" stopColor="var(--color-v)" stopOpacity={0} />
          </linearGradient>
        </defs>
        <YAxis hide domain={["auto", "auto"]} />
        <Area dataKey="v" type="monotone" stroke="var(--color-v)" strokeWidth={1.5}
          fill={`url(#spark-${name})`} isAnimationActive={false} dot={false} />
      </AreaChart>
    </ChartContainer>
  );
}

export function LiveTile({ meta, onRemove }: { meta: SensorMeta; onRemove?: () => void }) {
  const { units } = useObd();
  const s = useSensor(meta.name);
  const b = bounds(meta, s.rawUnit, units);
  const numeric = typeof s.value === "number";
  return (
    <div className={cn("group relative flex flex-col gap-2 rounded-xl border bg-card p-4", s.has && s.stale && "opacity-60")}>
      <div className="flex items-start justify-between gap-2">
        <span className="text-xs font-medium text-muted-foreground">{meta.label}</span>
        {onRemove && (
          <button onClick={onRemove} className="text-xs text-muted-foreground opacity-0 transition group-hover:opacity-100 hover:text-foreground" aria-label="Remove">✕</button>
        )}
      </div>
      <div className="flex items-baseline gap-1.5">
        <span className="font-mono text-2xl font-semibold tabular">
          {numeric ? fmt(s.value, meta.decimals) : s.text ?? "—"}
        </span>
        {numeric && <span className="text-xs text-muted-foreground">{s.unit}</span>}
      </div>
      {numeric && meta.min !== null && meta.max !== null && <BarMeter value={s.value} {...b} />}
      <Sparkline name={meta.name} />
    </div>
  );
}

const PALETTE = ["var(--chart-1)", "var(--chart-2)", "var(--chart-3)", "var(--chart-4)", "var(--chart-5)"];

/** Rolling chart of one sensor over the last two minutes (refreshes ~3×/s). */
export function LiveChart({ meta, colorIndex = 0 }: { meta: SensorMeta; colorIndex?: number }) {
  const { store, units } = useObd();
  const now = useNow(333);
  const hist = store.history.get(meta.name) ?? [];
  const data = hist.map((p) => ({
    x: Math.round((p.t - now) * 10) / 10,
    v: convert(typeof p.value === "number" ? p.value : null, p.unit, units).value,
  }));
  const unit = convert(0, hist.at(-1)?.unit ?? null, units).unit;
  const config: ChartConfig = { v: { label: `${meta.label}${unit ? ` (${unit})` : ""}`, color: PALETTE[colorIndex % PALETTE.length] } };
  return (
    <ChartContainer config={config} className="aspect-auto h-44 w-full">
      <LineChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -8 }}>
        <CartesianGrid vertical={false} strokeDasharray="3 3" />
        <XAxis dataKey="x" type="number" domain={[-120, 0]} ticks={[-120, -90, -60, -30, 0]}
          tickFormatter={(v) => (v === 0 ? "now" : `${v}s`)} tickLine={false} axisLine={false} fontSize={11} />
        <YAxis domain={["auto", "auto"]} tickLine={false} axisLine={false} width={44} fontSize={11}
          tickFormatter={(v) => fmt(v, meta.decimals > 1 ? 1 : 0)} />
        <ChartTooltip content={<ChartTooltipContent labelFormatter={(_, p) => `${p?.[0]?.payload?.x}s`} />} />
        <Line dataKey="v" type="monotone" stroke="var(--color-v)" strokeWidth={2} dot={false} isAnimationActive={false} connectNulls />
      </LineChart>
    </ChartContainer>
  );
}
