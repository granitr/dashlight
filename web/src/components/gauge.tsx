"use client";

import { fmt } from "@/lib/units";
import { cn } from "@/lib/utils";

const START = 135; // degrees, 0 = 3 o'clock, clockwise
const SWEEP = 270;

function polar(cx: number, cy: number, r: number, deg: number) {
  const a = (deg * Math.PI) / 180;
  return { x: cx + r * Math.cos(a), y: cy + r * Math.sin(a) };
}

function arc(cx: number, cy: number, r: number, from: number, to: number) {
  const s = polar(cx, cy, r, from);
  const e = polar(cx, cy, r, to);
  const large = to - from > 180 ? 1 : 0;
  return `M ${s.x} ${s.y} A ${r} ${r} 0 ${large} 1 ${e.x} ${e.y}`;
}

export interface GaugeProps {
  value: number | null;
  min: number;
  max: number;
  warn?: number | null;
  warnLow?: number | null;
  label: string;
  unit: string;
  decimals?: number;
  className?: string;
  stale?: boolean;
}

/** 270° radial gauge. Value arc turns amber/red past the warning thresholds. */
export function Gauge({ value, min, max, warn, warnLow, label, unit, decimals = 0, className, stale }: GaugeProps) {
  const cx = 100, cy = 100, r = 78;
  const frac = (v: number) => Math.min(1, Math.max(0, (v - min) / (max - min || 1)));
  const f = value === null ? 0 : frac(value);
  const danger = value !== null && ((warn != null && value >= warn) || (warnLow != null && value <= warnLow));
  const color = danger ? "var(--bad)" : "var(--primary)";
  const ticks = Array.from({ length: 11 }, (_, i) => i / 10);

  return (
    <div className={cn("@container relative aspect-square w-full", stale && "opacity-60", className)}>
      <svg viewBox="0 0 200 200" className="size-full overflow-visible">
        <defs>
          <filter id="gauge-glow" x="-50%" y="-50%" width="200%" height="200%">
            <feGaussianBlur stdDeviation="3" result="b" />
            <feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge>
          </filter>
        </defs>
        {/* track */}
        <path d={arc(cx, cy, r, START, START + SWEEP)} fill="none" stroke="var(--muted)" strokeWidth={12} strokeLinecap="round" />
        {/* warning zones */}
        {warn != null && warn < max && (
          <path d={arc(cx, cy, r, START + SWEEP * frac(warn), START + SWEEP)} fill="none"
            stroke="var(--bad)" strokeOpacity={0.25} strokeWidth={12} strokeLinecap="round" />
        )}
        {warnLow != null && warnLow > min && (
          <path d={arc(cx, cy, r, START, START + SWEEP * frac(warnLow))} fill="none"
            stroke="var(--warn)" strokeOpacity={0.25} strokeWidth={12} strokeLinecap="round" />
        )}
        {/* value */}
        <path
          d={arc(cx, cy, r, START, START + SWEEP)}
          fill="none"
          stroke={color}
          strokeWidth={12}
          strokeLinecap="round"
          pathLength={100}
          strokeDasharray="100 100"
          strokeDashoffset={100 - f * 100}
          filter="url(#gauge-glow)"
          style={{ transition: "stroke-dashoffset 450ms cubic-bezier(.2,.8,.2,1), stroke 300ms" }}
          opacity={value === null ? 0 : 1}
        />
        {/* ticks */}
        {ticks.map((tk) => {
          const deg = START + SWEEP * tk;
          const major = Math.round(tk * 10) % 5 === 0;
          const a = polar(cx, cy, r - 15, deg);
          const b = polar(cx, cy, major ? r - 25 : r - 20, deg);
          return <line key={tk} x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke="var(--muted-foreground)" strokeOpacity={0.45} strokeWidth={1.5} />;
        })}
        <text x={polar(cx, cy, r, START).x + 6} y={polar(cx, cy, r, START).y + 18} textAnchor="middle"
          className="fill-muted-foreground text-[10px] tabular">{fmt(min, 0)}</text>
        <text x={polar(cx, cy, r, START + SWEEP).x - 6} y={polar(cx, cy, r, START + SWEEP).y + 18} textAnchor="middle"
          className="fill-muted-foreground text-[10px] tabular">{fmt(max, 0)}</text>
      </svg>
      {/* text sized in container units so it scales with the gauge */}
      <div className="pointer-events-none absolute inset-x-0 top-[30%] flex flex-col items-center">
        <span className={cn("font-mono text-[15cqw] leading-none font-semibold tracking-tight tabular", danger && "text-bad")}>
          {fmt(value, decimals)}
        </span>
        <span className="mt-[2cqw] text-[5.5cqw] leading-none text-muted-foreground">{unit}</span>
      </div>
      <span title={label} className="absolute top-[68%] left-1/2 max-w-[46%] -translate-x-1/2 truncate text-center text-[5.5cqw] font-medium text-foreground/80">
        {label}
      </span>
    </div>
  );
}

/** Thin horizontal bar version for compact tiles. */
export function BarMeter({ value, min, max, warn, warnLow }: Pick<GaugeProps, "value" | "min" | "max" | "warn" | "warnLow">) {
  const f = value === null ? 0 : Math.min(1, Math.max(0, (value - min) / (max - min || 1)));
  const danger = value !== null && ((warn != null && value >= warn) || (warnLow != null && value <= warnLow));
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-muted">
      <div
        className={cn("h-full rounded-full transition-[width] duration-500", danger ? "bg-bad" : "bg-primary")}
        style={{ width: `${f * 100}%` }}
      />
    </div>
  );
}
