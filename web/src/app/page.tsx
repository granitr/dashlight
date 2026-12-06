"use client";

import * as React from "react";
import Link from "next/link";
import useSWR from "swr";
import {
  Activity,
  ArrowRight,
  BatteryMedium,
  CarFront,
  CircleCheck,
  Loader2,
  Radar,
  ScanLine,
  ShieldCheck,
  TriangleAlert,
} from "lucide-react";

import { Page, PageHeader } from "@/components/app-shell";
import { CodeChip } from "@/components/code-card";
import { LiveGauge, useSensor } from "@/components/live";
import { useObd, useWatch } from "@/components/obd-provider";
import { RepairCheckCard } from "@/components/repair-check";
import { ConnectPrompt, EmptyState } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useScan, useSensors } from "@/hooks/use-data";
import { api } from "@/lib/api";
import type { Reading, Scan } from "@/lib/types";
import { convert, fmt, maskVin, timeAgo } from "@/lib/units";
import { cn } from "@/lib/utils";

const DASH_GAUGES = ["RPM", "SPEED", "COOLANT_TEMP", "OIL_TEMP", "ENGINE_LOAD", "CONTROL_MODULE_VOLTAGE"];

function Ring({ value, total, className }: { value: number; total: number; className?: string }) {
  const f = total ? value / total : 0;
  const r = 16, c = 2 * Math.PI * r;
  return (
    <svg viewBox="0 0 40 40" className={cn("size-12 -rotate-90", className)}>
      <circle cx="20" cy="20" r={r} fill="none" stroke="var(--muted)" strokeWidth="4" />
      <circle cx="20" cy="20" r={r} fill="none" stroke={f === 1 ? "var(--ok)" : "var(--warn)"} strokeWidth="4"
        strokeLinecap="round" strokeDasharray={`${c * f} ${c}`} style={{ transition: "stroke-dasharray 600ms" }} />
    </svg>
  );
}

function StatCard({ icon: Icon, label, children, tone = "default", href }: {
  icon: React.ComponentType<{ className?: string }>;
  label: string;
  children: React.ReactNode;
  tone?: "default" | "bad" | "ok" | "warn";
  href?: string;
}) {
  const body = (
    <Card className={cn(
      "relative h-full gap-3 overflow-hidden py-5 transition-colors",
      href && "hover:border-primary/30",
      tone === "bad" && "border-bad/30 bg-gradient-to-br from-bad/10 to-transparent",
      tone === "ok" && "bg-gradient-to-br from-ok/5 to-transparent",
    )}>
      <CardHeader className="px-5">
        <CardDescription className="flex items-center gap-2 text-xs font-medium">
          <Icon className={cn("size-4", { bad: "text-bad", ok: "text-ok", warn: "text-warn", default: "text-muted-foreground" }[tone])} />
          {label}
        </CardDescription>
      </CardHeader>
      <CardContent className="px-5">{children}</CardContent>
    </Card>
  );
  return href ? <Link href={href} className="block">{body}</Link> : body;
}

function Battery({ scan }: { scan: Scan | null }) {
  const { state, t } = useObd();
  const live = useSensor("CONTROL_MODULE_VOLTAGE");
  const v = live.has && !live.stale ? live.value : state?.info?.battery_voltage ?? scan?.info.battery_voltage ?? null;
  const tone = v === null ? "default" : v < 11.8 ? "bad" : v > 13.2 ? "ok" : "default";
  const hint = v === null ? "" : v > 13.2 ? t("dash.batt_charging") : v < 11.8 ? t("dash.batt_low") : v < 12.4 ? t("dash.batt_partial") : t("dash.batt_ok");
  return (
    <StatCard icon={BatteryMedium} label={t("dash.battery")} tone={tone}>
      <div className="flex items-baseline gap-1.5">
        <span className="font-mono text-3xl font-semibold tabular">{fmt(v, 1)}</span>
        <span className="text-sm text-muted-foreground">V</span>
      </div>
      <p className="mt-1 text-xs text-muted-foreground">{hint}</p>
    </StatCard>
  );
}

function MilDistance() {
  const { state, units, t } = useObd();
  const connected = state?.connection === "connected";
  const { data } = useSWR<Reading[]>(connected ? `/api/live?names=DISTANCE_W_MIL,DISTANCE_SINCE_DTC_CLEAR&c=${state?.connected_at}` : null,
    (k: string) => api.get<Reading[]>(k), { revalidateOnFocus: false, shouldRetryOnError: false });
  const d = data?.find((r) => r.name === "DISTANCE_W_MIL");
  if (!d || typeof d.value !== "number" || d.value <= 0) return null;
  const c = convert(d.value, d.unit, units);
  return (
    <p className="mt-1 text-xs text-bad/90">
      {t("dash.mil_distance")}: <span className="font-mono font-medium">{fmt(c.value, 0)} {c.unit}</span>
    </p>
  );
}

function LivePanel() {
  const { t } = useObd();
  const { sensors, byName, connected } = useSensors();
  const names = DASH_GAUGES.filter((n) => byName.has(n)).slice(0, 4);
  useWatch(names);
  if (!connected) return <ConnectPrompt className="h-full border-none" />;
  if (!sensors.length) {
    return <div className="grid grid-cols-2 gap-6 p-6 md:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="aspect-square rounded-full" />)}</div>;
  }
  return (
    <div className="grid grid-cols-2 gap-x-6 gap-y-2 px-4 pb-2 md:grid-cols-4">
      {names.map((n) => <LiveGauge key={n} meta={byName.get(n)!} />)}
      {!names.length && <p className="col-span-full py-10 text-center text-sm text-muted-foreground">{t("live.no_sensors")}</p>}
    </div>
  );
}

export default function Dashboard() {
  const { state, t, lang } = useObd();
  const { scan, isLoading, scanning, run, connected } = useScan();

  const stored = [...new Set(scan?.codes.stored.flatMap((e) => e.codes) ?? [])];
  const pending = [...new Set(scan?.codes.pending.flatMap((e) => e.codes) ?? [])];
  const permanent = scan?.codes.permanent.flatMap((e) => e.codes) ?? [];
  const active = [...new Set([...stored, ...pending, ...permanent])];
  const monitors = scan?.readiness.monitors ?? [];
  const done = monitors.filter((m) => m.complete).length;
  const vin = state?.vin ?? scan?.vin ?? null;

  return (
    <Page>
      <PageHeader
        title={t("dash.title")}
        subtitle={scan ? `${t("common.last_scan")}: ${timeAgo(scan.ts, lang)}` : undefined}
        actions={
          <Button onClick={run} disabled={!connected || scanning} className="glow-primary">
            {scanning ? <Loader2 className="animate-spin" /> : <ScanLine />}
            {scanning ? t("common.scanning") : scan ? t("common.rescan") : t("common.scan")}
          </Button>
        }
      />

      <RepairCheckCard />

      {isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-32 rounded-xl" />)}</div>
      ) : !scan ? (
        connected ? (
          <EmptyState icon={Radar} title={t("dash.no_scan")}
            action={<Button onClick={run} disabled={scanning}>{scanning ? <Loader2 className="animate-spin" /> : <ScanLine />}{t("common.scan")}</Button>} />
        ) : (
          <ConnectPrompt />
        )
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard icon={TriangleAlert} label={t("dash.mil")} tone={scan.status.mil_on ? "bad" : "ok"} href="/codes/">
            <div className="flex items-center gap-3">
              <span className={cn("relative grid size-9 place-items-center rounded-full",
                scan.status.mil_on ? "bg-bad/20 text-bad" : "bg-ok/15 text-ok")}>
                {scan.status.mil_on && <span className="absolute inset-0 animate-ping rounded-full bg-bad/30" />}
                <TriangleAlert className="relative size-4" />
              </span>
              <span className="text-3xl font-semibold">{scan.status.mil_on ? t("dash.mil_on") : t("dash.mil_off")}</span>
            </div>
            {scan.status.mil_on && <MilDistance />}
          </StatCard>
          <StatCard icon={ScanLine} label={t("dash.codes")} tone={active.length ? "warn" : "ok"} href="/codes/">
            <div className="flex items-baseline gap-2">
              <span className="font-mono text-3xl font-semibold tabular">{active.length}</span>
              <span className="text-sm text-muted-foreground">{active.length ? t("dash.issues") : t("dash.healthy")}</span>
            </div>
            <div className="mt-2 flex gap-1.5 text-[11px]">
              <Badge variant="outline" className="border-bad/25 text-bad">{stored.length} {t("codes.stored").toLowerCase()}</Badge>
              <Badge variant="outline" className="border-warn/25 text-warn">{pending.length} {t("codes.pending").toLowerCase()}</Badge>
            </div>
          </StatCard>
          <StatCard icon={ShieldCheck} label={t("dash.readiness")} tone={!monitors.length ? "default" : done === monitors.length ? "ok" : "warn"} href="/readiness/">
            <div className="flex items-center gap-3">
              <Ring value={done} total={monitors.length} />
              <div>
                <div className="font-mono text-2xl font-semibold tabular">{monitors.length ? `${done}/${monitors.length}` : "—"}</div>
                <div className="text-xs text-muted-foreground">{monitors.length ? t("ready.complete").toLowerCase() : t("ready.not_reported")}</div>
              </div>
            </div>
          </StatCard>
          <Battery scan={scan} />
        </div>
      )}

      <div className="grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader>
            <CardTitle className="flex items-center gap-2"><Activity className="size-4 text-primary" />{t("dash.live")}</CardTitle>
            <CardAction>
              <Button asChild variant="ghost" size="sm"><Link href="/live/">{t("dash.open_live")}<ArrowRight /></Link></Button>
            </CardAction>
          </CardHeader>
          <CardContent className="px-2"><LivePanel /></CardContent>
        </Card>

        <div className="flex flex-col gap-4">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2"><TriangleAlert className="size-4 text-warn" />{t("dash.top_codes")}</CardTitle>
              {active.length > 0 && (
                <CardAction><Button asChild variant="ghost" size="sm"><Link href="/codes/">{t("dash.all_codes")}<ArrowRight /></Link></Button></CardAction>
              )}
            </CardHeader>
            <CardContent className="space-y-2">
              {!scan ? (
                <p className="text-sm text-muted-foreground">{t("dash.no_scan")}</p>
              ) : active.length === 0 ? (
                <div className="flex items-center gap-2 text-sm text-ok"><CircleCheck className="size-4" />{t("dash.healthy")}</div>
              ) : (
                active.slice(0, 5).map((c) => (
                  <Link key={c} href={`/codes/#${c}`}><CodeChip code={c} info={scan.explanations[c]} /></Link>
                ))
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2"><CarFront className="size-4 text-muted-foreground" />{t("dash.vehicle")}</CardTitle>
            </CardHeader>
            <CardContent>
              <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
                <dt className="text-muted-foreground">VIN</dt>
                <dd className="truncate text-right font-mono">{vin ? maskVin(vin.vin, state?.settings.mask_vin ?? true) : "—"}</dd>
                <dt className="text-muted-foreground">Make</dt>
                <dd className="truncate text-right">{vin?.manufacturer ?? "—"}</dd>
                <dt className="text-muted-foreground">{t("dash.engine")}</dt>
                <dd className="truncate text-right capitalize">{scan?.status.engine_type ? (scan.status.engine_type === "compression" ? "Diesel (compression)" : "Petrol (spark)") : "—"}</dd>
                <dt className="text-muted-foreground">{t("dash.protocol")}</dt>
                <dd className="truncate text-right">{state?.info?.protocol ?? scan?.info.protocol ?? "—"}</dd>
                <dt className="text-muted-foreground">{t("dash.adapter")}</dt>
                <dd className="truncate text-right">{state?.info?.adapter ?? scan?.info.adapter ?? "—"}</dd>
                <dt className="text-muted-foreground">ECUs</dt>
                <dd className="truncate text-right">{scan?.status.per_ecu.map((e) => e.ecu.replace(/ \(.*\)/, "")).join(", ") || "—"}</dd>
              </dl>
            </CardContent>
          </Card>
        </div>
      </div>
    </Page>
  );
}
