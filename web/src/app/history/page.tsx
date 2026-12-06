"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import useSWR from "swr";
import { Bar, BarChart, CartesianGrid, Line, LineChart, XAxis, YAxis } from "recharts";
import { ArrowLeft, CarFront, Download, Eraser, FileClock, Radio, ScanLine, Trash2 } from "lucide-react";
import { toast } from "sonner";

import { Page, PageHeader } from "@/components/app-shell";
import { CodeCard } from "@/components/code-card";
import { ReportDialog } from "@/components/report-dialog";
import { errorMessage, useObd } from "@/components/obd-provider";
import { EmptyState } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ChartContainer, ChartTooltip, ChartTooltipContent } from "@/components/ui/chart";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useNow } from "@/hooks/use-client";
import { api, downloadUrl, fetcher } from "@/lib/api";
import type { CodeKind, RecordingDetail, RecordingSummary, RepairEvent, Scan, ScanSummary } from "@/lib/types";
import { dateTime, duration, fmt, maskVin } from "@/lib/units";
import { cn } from "@/lib/utils";

const PALETTE = ["var(--chart-1)", "var(--chart-2)", "var(--chart-3)", "var(--chart-4)", "var(--chart-5)"];

function ScanTimeline({ scans }: { scans: ScanSummary[] }) {
  const { t, lang } = useObd();
  const data = [...scans].reverse().map((s) => ({
    label: new Date(s.ts * 1000).toLocaleDateString(lang === "de" ? "de-DE" : "en-GB", { day: "2-digit", month: "short" }),
    stored: s.codes.filter((c) => c.kind === "stored").length,
    pending: s.codes.filter((c) => c.kind === "pending").length,
  }));
  return (
    <Card>
      <CardHeader><CardTitle className="text-sm">{t("hist.timeline")}</CardTitle></CardHeader>
      <CardContent className="px-3">
        <ChartContainer className="aspect-auto h-48 w-full" config={{
          stored: { label: t("codes.stored"), color: "var(--bad)" },
          pending: { label: t("codes.pending"), color: "var(--warn)" },
        }}>
          <BarChart data={data} margin={{ left: -20, right: 8 }}>
            <CartesianGrid vertical={false} strokeDasharray="3 3" />
            <XAxis dataKey="label" tickLine={false} axisLine={false} fontSize={11} />
            <YAxis allowDecimals={false} tickLine={false} axisLine={false} fontSize={11} />
            <ChartTooltip content={<ChartTooltipContent />} />
            <Bar dataKey="stored" stackId="a" fill="var(--color-stored)" radius={[0, 0, 4, 4]} />
            <Bar dataKey="pending" stackId="a" fill="var(--color-pending)" radius={[4, 4, 0, 0]} />
          </BarChart>
        </ChartContainer>
      </CardContent>
    </Card>
  );
}

function ScanList() {
  const { t, lang, state } = useObd();
  const router = useRouter();
  const { data, isLoading, mutate } = useSWR<ScanSummary[]>("/api/history/scans", fetcher);
  if (isLoading) return <Skeleton className="h-64 rounded-xl" />;
  if (!data?.length) return <EmptyState icon={ScanLine} title={t("hist.no_scans")} />;
  return (
    <div className="space-y-4">
      {data.length > 1 && <ScanTimeline scans={data.slice(0, 30)} />}
      <div className="divide-y overflow-hidden rounded-xl border bg-card">
        {data.map((s) => {
          const unique = [...new Set(s.codes.map((c) => c.code))];
          return (
            <div key={s.id} className="flex items-center gap-4 px-4 py-3 transition-colors hover:bg-accent/40">
              <button className="flex min-w-0 flex-1 items-center gap-4 text-left" onClick={() => router.push(`/history/?scan=${s.id}`)}>
                <span className={cn("size-2.5 shrink-0 rounded-full", s.mil_on ? "bg-bad" : "bg-ok")} />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2 text-sm font-medium">
                    {dateTime(s.ts, lang)}
                    {s.type === "used_car" && (
                      <Badge variant="outline" className="gap-1 font-normal"><CarFront className="size-3" />{t("hist.used_car")}</Badge>
                    )}
                  </div>
                  <div className="truncate font-mono text-xs text-muted-foreground">
                    {s.vin ? maskVin(s.vin, state?.settings.mask_vin ?? true) : "—"}
                  </div>
                </div>
                <div className="hidden flex-wrap justify-end gap-1 sm:flex">
                  {unique.slice(0, 4).map((c) => <Badge key={c} variant="secondary" className="font-mono">{c}</Badge>)}
                  {unique.length > 4 && <Badge variant="outline">+{unique.length - 4}</Badge>}
                  {!unique.length && <span className="text-xs text-ok">{t("codes.no_codes")}</span>}
                </div>
              </button>
              <Button size="icon-sm" variant="ghost" aria-label={t("common.delete")} onClick={async () => {
                await api.del(`/api/history/scans/${s.id}`);
                mutate();
              }}><Trash2 /></Button>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function ScanDetail({ id }: { id: string }) {
  const { lang, t } = useObd();
  const { data } = useSWR<Scan>(`/api/history/scans/${id}?lang=${lang}`, fetcher);
  if (!data) return <Skeleton className="h-64 rounded-xl" />;
  const kinds = new Map<string, CodeKind[]>();
  (["stored", "pending", "permanent"] as CodeKind[]).forEach((k) =>
    data.codes[k].forEach((e) => e.codes.forEach((c) => kinds.set(c, [...new Set([...(kinds.get(c) ?? []), k])]))));
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader className="flex-row flex-wrap items-start justify-between gap-3">
          <div className="space-y-1.5">
          <CardTitle>{dateTime(data.ts, lang)}</CardTitle>
          <CardDescription>
            {data.info.protocol} · MIL {data.status.mil_on ? "on" : "off"} · {data.readiness.monitors.filter((m) => m.complete).length}/{data.readiness.monitors.length} monitors complete
          </CardDescription>
          </div>
          <ReportDialog scanId={data.id} vin={data.vin?.vin} />
        </CardHeader>
      </Card>
      {kinds.size === 0
        ? <EmptyState icon={ScanLine} title={t("codes.no_codes")} />
        : [...kinds.entries()].map(([c, k]) => data.explanations[c] && <CodeCard key={c} info={data.explanations[c]} kinds={k} />)}
    </div>
  );
}

function RecordingList() {
  const { t, lang } = useObd();
  const now = useNow(1000);
  const router = useRouter();
  const { data, isLoading } = useSWR<RecordingSummary[]>("/api/recordings", fetcher);
  if (isLoading) return <Skeleton className="h-48 rounded-xl" />;
  if (!data?.length) return <EmptyState icon={Radio} title={t("hist.no_recordings")} action={<Button asChild variant="outline"><Link href="/live/">{t("nav.live")}</Link></Button>} />;
  return (
    <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
      {data.map((r) => (
        <button key={r.id} onClick={() => router.push(`/history/?rec=${r.id}`)}
          className="rounded-xl border bg-card p-4 text-left transition-colors hover:border-primary/40">
          <div className="flex items-center justify-between gap-2">
            <span className="truncate font-medium">{r.name}</span>
            <span className="flex shrink-0 gap-1">
              {r.auto && <Badge variant="outline" className="font-normal">{t("hist.auto")}</Badge>}
              {!r.ended && <Badge className="bg-bad/15 text-bad">● live</Badge>}
            </span>
          </div>
          <div className="mt-1 text-xs text-muted-foreground">
            {dateTime(r.started, lang)} · {duration((r.ended ?? now) - r.started)} · {r.sample_count.toLocaleString()} {t("hist.samples")}
          </div>
          <div className="mt-3 flex flex-wrap gap-1">
            {r.sensors.map((s) => <Badge key={s} variant="secondary" className="font-mono text-[10px]">{s}</Badge>)}
          </div>
        </button>
      ))}
    </div>
  );
}

const VERDICT_STYLE: Record<string, string> = {
  watching: "bg-primary/15 text-primary",
  returned: "bg-bad/15 text-bad",
  passed: "bg-ok/15 text-ok",
  superseded: "bg-muted text-muted-foreground",
};

function EventList() {
  const { t, lang, state } = useObd();
  const { data, isLoading } = useSWR<RepairEvent[]>(`/api/events?rev=${state?.events_rev ?? 0}`, fetcher);
  if (isLoading) return <Skeleton className="h-48 rounded-xl" />;
  if (!data?.length) return <EmptyState icon={Eraser} title={t("hist.no_events")} body={t("hist.no_events_hint")} />;
  const verdict = (e: RepairEvent) => ({
    watching: t("repair.watching"), returned: t("repair.returned"), passed: t("repair.passed"),
    superseded: t("repair.superseded"),
  })[e.data.verdict];
  return (
    <div className="divide-y overflow-hidden rounded-xl border bg-card">
      {data.map((e) => (
        <div key={e.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3">
          <Eraser className="size-4 shrink-0 text-muted-foreground" />
          <div className="min-w-0 flex-1">
            <div className="text-sm font-medium">{e.type === "clear" ? t("hist.ev_clear") : t("hist.ev_detected")}</div>
            <div className="text-xs text-muted-foreground">
              {dateTime(e.ts, lang)}
              {e.vin && <> · <span className="font-mono">{maskVin(e.vin, state?.settings.mask_vin ?? true)}</span></>}
              {e.data.codes_before.length > 0 && <> · {t("repair.cleared_codes", { codes: e.data.codes_before.join(", ") })}</>}
            </div>
          </div>
          <div className="flex flex-wrap gap-1">
            {e.data.returned.map((r) => <Badge key={r.code} variant="secondary" className="font-mono">{r.code}</Badge>)}
            <Badge className={VERDICT_STYLE[e.data.verdict]}>{verdict(e)}</Badge>
          </div>
        </div>
      ))}
    </div>
  );
}

function RecordingView({ id }: { id: string }) {
  const { t, lang } = useObd();
  const now = useNow(1000);
  const router = useRouter();
  const { data } = useSWR<RecordingDetail>(`/api/recordings/${id}`, fetcher);
  if (!data) return <Skeleton className="h-96 rounded-xl" />;
  const names = Object.keys(data.series);
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">{data.name}</h2>
          <p className="text-sm text-muted-foreground">
            {dateTime(data.started, lang)} · {duration((data.ended ?? now) - data.started)}
          </p>
        </div>
        <div className="flex gap-2">
          <Button asChild variant="outline"><a href={downloadUrl(`/api/recordings/${id}/csv`)}><Download />{t("common.export_csv")}</a></Button>
          <Button variant="ghost" onClick={async () => {
            try {
              await api.del(`/api/recordings/${id}`);
              router.push("/history/?tab=recordings");
            } catch (e) { toast.error(errorMessage(e)); }
          }}><Trash2 />{t("common.delete")}</Button>
        </div>
      </div>
      {names.length === 0 && <EmptyState icon={Radio} title={t("hist.no_samples")} />}
      <div className="grid gap-4 lg:grid-cols-2">
        {names.map((n, i) => {
          const pts = data.series[n];
          const vals = pts.map((p) => p[1]).filter((v): v is number => v !== null);
          const stats = vals.length ? { min: Math.min(...vals), max: Math.max(...vals), avg: vals.reduce((a, b) => a + b, 0) / vals.length } : null;
          const chart = pts.map(([tt, v]) => ({ x: Math.round((tt - data.started) * 10) / 10, v }));
          return (
            <Card key={n} className="gap-2">
              <CardHeader className="flex-row items-center justify-between">
                <CardTitle className="font-mono text-sm">{n}</CardTitle>
                {stats && (
                  <div className="flex gap-3 font-mono text-xs text-muted-foreground tabular">
                    <span>min {fmt(stats.min, 1)}</span><span>avg {fmt(stats.avg, 1)}</span><span>max {fmt(stats.max, 1)}</span>
                  </div>
                )}
              </CardHeader>
              <CardContent className="px-3">
                <ChartContainer className="aspect-auto h-44 w-full" config={{ v: { label: n, color: PALETTE[i % PALETTE.length] } }}>
                  <LineChart data={chart} margin={{ left: -8, right: 8, top: 8 }}>
                    <CartesianGrid vertical={false} strokeDasharray="3 3" />
                    <XAxis dataKey="x" type="number" domain={["dataMin", "dataMax"]} tickLine={false} axisLine={false} fontSize={11}
                      tickFormatter={(v) => duration(v)} />
                    <YAxis domain={["auto", "auto"]} tickLine={false} axisLine={false} width={44} fontSize={11} />
                    <ChartTooltip content={<ChartTooltipContent labelFormatter={(_, p) => duration(p?.[0]?.payload?.x ?? 0)} />} />
                    <Line dataKey="v" type="monotone" stroke="var(--color-v)" strokeWidth={2} dot={false} isAnimationActive={false} connectNulls />
                  </LineChart>
                </ChartContainer>
              </CardContent>
            </Card>
          );
        })}
      </div>
    </div>
  );
}

function History() {
  const { t } = useObd();
  const params = useSearchParams();
  const router = useRouter();
  const scan = params.get("scan");
  const rec = params.get("rec");
  const tab = params.get("tab") ?? (rec ? "recordings" : "scans");

  if (scan || rec) {
    return (
      <Page>
        <Button variant="ghost" className="self-start" onClick={() => router.push(`/history/?tab=${rec ? "recordings" : "scans"}`)}>
          <ArrowLeft />{t("common.back")}
        </Button>
        {scan ? <ScanDetail id={scan} /> : <RecordingView id={rec!} />}
      </Page>
    );
  }
  return (
    <Page>
      <PageHeader title={t("hist.title")} subtitle={t("hist.subtitle")} />
      <Tabs value={tab} onValueChange={(v) => router.replace(`/history/?tab=${v}`)}>
        <TabsList>
          <TabsTrigger value="scans"><FileClock />{t("hist.scans")}</TabsTrigger>
          <TabsTrigger value="recordings"><Radio />{t("hist.recordings")}</TabsTrigger>
          <TabsTrigger value="events"><Eraser />{t("hist.events")}</TabsTrigger>
        </TabsList>
        <TabsContent value="scans" className="mt-4"><ScanList /></TabsContent>
        <TabsContent value="recordings" className="mt-4"><RecordingList /></TabsContent>
        <TabsContent value="events" className="mt-4"><EventList /></TabsContent>
      </Tabs>
    </Page>
  );
}

export default function HistoryPage() {
  return (
    <React.Suspense>
      <History />
    </React.Suspense>
  );
}
