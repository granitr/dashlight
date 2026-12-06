"use client";

import * as React from "react";
import useSWR from "swr";
import {
  CarFront, CircleAlert, CircleCheck, CircleHelp, Info, Loader2, MessageCircleQuestion, ScanSearch, ShieldAlert, ShieldCheck,
} from "lucide-react";
import { toast } from "sonner";

import { Page, PageHeader } from "@/components/app-shell";
import { errorMessage, useObd } from "@/components/obd-provider";
import { ReportDialog } from "@/components/report-dialog";
import { ConnectPrompt } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { api, fetcher } from "@/lib/api";
import { hasKey } from "@/lib/i18n";
import type { Lang, Scan, ScanSummary, Severity, UsedCarFinding, UsedCarResult, UsedCarVerdict } from "@/lib/types";
import { dateTime, fmt, maskVin } from "@/lib/units";
import { cn } from "@/lib/utils";

type T = ReturnType<typeof useObd>["t"];

const SEVERITY: Record<Severity, { icon: React.ComponentType<{ className?: string }>; className: string }> = {
  red: { icon: CircleAlert, className: "text-bad" },
  ask: { icon: CircleHelp, className: "text-warn" },
  info: { icon: Info, className: "text-muted-foreground" },
  ok: { icon: CircleCheck, className: "text-ok" },
};

const VERDICT: Record<UsedCarVerdict, { icon: React.ComponentType<{ className?: string }>; box: string; text: string }> = {
  ok: { icon: ShieldCheck, box: "border-ok/40 bg-ok/10", text: "text-ok" },
  ask: { icon: CircleHelp, box: "border-warn/40 bg-warn/10", text: "text-warn" },
  red: { icon: ShieldAlert, box: "border-bad/40 bg-bad/10", text: "text-bad" },
};

/** Values to fill into a finding's text (same fields as dashlight/web/usedcar.py describe()). */
function findingVars(f: UsedCarFinding, t: T, mask: boolean): Record<string, string> {
  const v = f.value;
  if (Array.isArray(v)) return { codes: v.join(", ") };
  if (typeof v === "number") return { km: fmt(v, 0), v: fmt(v, 1) };
  if (v && typeof v === "object") {
    const o = v as Record<string, number | string | null>;
    const out: Record<string, string> = {};
    for (const [k, x] of Object.entries(o)) if (x !== null) out[k] = typeof x === "number" ? fmt(x, 0) : String(x);
    if (f.id === "recently_cleared") {
      out.since = [
        typeof o.km === "number" ? `${fmt(o.km, 0)} km` : null,
        typeof o.warmups === "number" ? `${o.warmups} ${t("uc.warmups")}` : null,
      ].filter(Boolean).join(", ");
    }
    if (typeof o.car === "string") out.car = maskVin(o.car, mask);
    if (typeof o.papers === "string") out.papers = maskVin(o.papers, mask);
    return out;
  }
  return {};
}

function findingTitle(f: UsedCarFinding, t: T, mask: boolean): string {
  const okKey = `uc.f.${f.id}.ok`;
  const key = f.severity === "ok" && hasKey(okKey) ? okKey : `uc.f.${f.id}`;
  return hasKey(key) ? t(key, findingVars(f, t, mask)) : f.id;
}

function findingWhy(f: UsedCarFinding, t: T): string | null {
  const key = `uc.f.${f.id}.why`;
  return f.severity !== "ok" && hasKey(key) ? t(key) : null;
}

function question(f: UsedCarFinding, t: T, mask: boolean): string | null {
  const key = `uc.q.${f.id}`;
  return (f.severity === "ask" || f.severity === "red") && hasKey(key) ? t(key, findingVars(f, t, mask)) : null;
}

function Result({ scan, lang }: { scan: Scan; lang: Lang }) {
  const { t, state } = useObd();
  const a = scan.used_car!.assessment;
  const mask = state?.settings.mask_vin ?? true;
  const V = VERDICT[a.verdict];
  const questions = a.findings.map((f) => question(f, t, mask)).filter((q): q is string => !!q);
  return (
    <div className="space-y-4">
      <div className={cn("flex flex-wrap items-center gap-4 rounded-xl border p-5", V.box)}>
        <V.icon className={cn("size-10 shrink-0", V.text)} />
        <div className="min-w-0 flex-1">
          <div className={cn("text-2xl font-semibold tracking-tight", V.text)}>{t(`uc.v_${a.verdict}`)}</div>
          <p className="text-sm text-muted-foreground">{t(`uc.v_${a.verdict}_hint`)} {t("uc.disclaimer")}</p>
          <p className="mt-1 text-xs text-muted-foreground">
            {t("uc.result_from", { when: dateTime(scan.ts, lang) })}
            {scan.vin?.vin && <> · <span className="font-mono">{maskVin(scan.vin.vin, mask)}</span></>}
          </p>
        </div>
        <ReportDialog scanId={scan.id} vin={scan.vin?.vin} />
      </div>

      <div className="grid items-start gap-4 lg:grid-cols-5">
        <Card className="lg:col-span-3">
          <CardHeader><CardTitle>{t("uc.findings")}</CardTitle></CardHeader>
          <CardContent>
            <ul className="divide-y">
              {a.findings.map((f) => {
                const S = SEVERITY[f.severity];
                const why = findingWhy(f, t);
                return (
                  <li key={f.id} className="flex gap-3 py-3 first:pt-0 last:pb-0">
                    <S.icon className={cn("mt-0.5 size-4.5 shrink-0", S.className)} />
                    <div className="min-w-0">
                      <div className="text-sm font-medium">{findingTitle(f, t, mask)}</div>
                      {why && <p className="text-xs text-muted-foreground">{why}</p>}
                    </div>
                  </li>
                );
              })}
            </ul>
          </CardContent>
        </Card>
        <div className="space-y-4 lg:col-span-2">
          {questions.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2"><MessageCircleQuestion className="size-4.5" />{t("uc.questions")}</CardTitle>
              </CardHeader>
              <CardContent>
                <ol className="list-decimal space-y-2 pl-5 text-sm">{questions.map((q) => <li key={q}>{q}</li>)}</ol>
              </CardContent>
            </Card>
          )}
          {a.not_reported.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle>{t("uc.not_reported")}</CardTitle>
                <CardDescription>{t("uc.not_reported_hint")}</CardDescription>
              </CardHeader>
              <CardContent>
                <ul className="space-y-1 text-sm text-muted-foreground">
                  {a.not_reported.map((n) => {
                    const key = `uc.n.${n}`;
                    return <li key={n}>· {hasKey(key) ? t(key) : n}</li>;
                  })}
                </ul>
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}

export default function UsedCarPage() {
  const { t, lang, state } = useObd();
  const connected = state?.connection === "connected";
  const [papersVin, setPapersVin] = React.useState("");
  const [running, setRunning] = React.useState(false);
  const [fresh, setFresh] = React.useState<Scan | null>(null);

  // the last saved check, so a reload keeps the result
  const { data: scans, isLoading } = useSWR<ScanSummary[]>("/api/history/scans", fetcher);
  const lastId = scans?.find((s) => s.type === "used_car")?.id;
  const { data: saved } = useSWR<Scan>(!fresh && lastId ? `/api/history/scans/${lastId}?lang=${lang}` : null, fetcher);
  const result = fresh ?? saved ?? null;

  const run = async () => {
    setRunning(true);
    try {
      const r = await api.post<UsedCarResult>(`/api/used-car?lang=${lang}`, { papers_vin: papersVin.trim() || null });
      setFresh(r.scan);
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setRunning(false);
    }
  };

  return (
    <Page>
      <PageHeader title={t("uc.title")} subtitle={t("uc.subtitle")} />

      <div className="grid gap-4 lg:grid-cols-5">
        <Card className="lg:col-span-3">
          <CardHeader><CardTitle className="flex items-center gap-2"><CarFront className="size-4.5" />{t("uc.what")}</CardTitle></CardHeader>
          <CardContent className="space-y-3 text-sm text-muted-foreground">
            <p>{t("uc.what_body")}</p>
            <p><span className="font-medium text-foreground">{t("uc.cant")}: </span>{t("uc.cant_body")}</p>
          </CardContent>
        </Card>
        <Card className="lg:col-span-2">
          <CardContent className="space-y-3">
            {connected ? (
              <>
                <div className="space-y-1.5">
                  <Label htmlFor="papers-vin">{t("uc.papers_vin")}</Label>
                  <Input id="papers-vin" value={papersVin} maxLength={25} spellCheck={false} autoComplete="off"
                    placeholder="WDD…" className="font-mono uppercase"
                    onChange={(e) => setPapersVin(e.target.value)}
                    onKeyDown={(e) => { if (e.key === "Enter" && !running) run(); }} />
                  <p className="text-xs text-muted-foreground">{t("uc.papers_vin_hint")}</p>
                </div>
                <Button className="w-full glow-primary" onClick={run} disabled={running}>
                  {running ? <Loader2 className="animate-spin" /> : <ScanSearch />}
                  {running ? t("uc.running") : result ? t("uc.rerun") : t("uc.run")}
                </Button>
              </>
            ) : (
              <ConnectPrompt className="border-0 p-0" />
            )}
          </CardContent>
        </Card>
      </div>

      {isLoading ? <Skeleton className="h-64 rounded-xl" /> : result?.used_car ? <Result scan={result} lang={lang} /> : null}
    </Page>
  );
}
