"use client";

import * as React from "react";
import Link from "next/link";
import useSWR from "swr";
import { CircleCheck, Eraser, Radar, TriangleAlert } from "lucide-react";

import { useObd } from "@/components/obd-provider";
import { Badge } from "@/components/ui/badge";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { useNow } from "@/hooks/use-client";
import { fetcher } from "@/lib/api";
import type { RepairData, RepairEvent } from "@/lib/types";
import { duration, fmt } from "@/lib/units";
import { cn } from "@/lib/utils";

const PASSED_VISIBLE_S = 7 * 86400; // a "repair looks good" card stays for a week

function ago(seconds: number, lang: "en" | "de"): string {
  const rtf = new Intl.RelativeTimeFormat(lang, { numeric: "auto" });
  const s = Math.max(0, seconds);
  if (s < 3600) return rtf.format(-Math.max(1, Math.round(s / 60)), "minute");
  if (s < 86400) return rtf.format(-Math.round(s / 3600), "hour");
  return rtf.format(-Math.round(s / 86400), "day");
}

/** Latest km since the clear reported by the car, if any. */
function latestKm(d: RepairData): number | null {
  for (let i = d.checks.length - 1; i >= 0; i--) if (d.checks[i].km !== null) return d.checks[i].km;
  return null;
}

/** The newest clear for the connected car, revalidated whenever the server logs a change. */
export function useRepairCheck() {
  const { state } = useObd();
  const key = `/api/repair-check?rev=${state?.events_rev ?? 0}&vin=${state?.vin?.vin ?? ""}`;
  const { data } = useSWR<{ event: RepairEvent | null }>(key, fetcher, {
    refreshInterval: 30000,
    keepPreviousData: true,
  });
  return data?.event ?? null;
}

/** "Repair check" card: shown while a watch runs, when codes came back, and for a week after a pass. */
export function RepairCheckCard({ compact = false }: { compact?: boolean }) {
  const { t, lang } = useObd();
  const now = useNow(30000);
  const ev = useRepairCheck();
  if (!ev || !now) return null;
  const d = ev.data;
  if (d.verdict === "superseded") return null;
  if (d.verdict === "passed" && d.verdict_ts && now - d.verdict_ts > PASSED_VISIBLE_S) return null;

  const km = latestKm(d);
  const minutes = Math.round(d.engine_s / 60);
  const tone = d.verdict === "returned" ? "bad" : d.verdict === "passed" ? "ok" : "primary";
  const Icon = d.verdict === "returned" ? TriangleAlert : d.verdict === "passed" ? CircleCheck : Radar;
  const title = d.verdict === "returned" ? t("repair.returned") : d.verdict === "passed" ? t("repair.passed") : t("repair.watching");
  const progress = Math.min(100, Math.max(
    Math.min(d.drives / 2, d.engine_s / 600) * 100,
    km !== null ? (km / 50) * 100 : 0,
  ));

  let description: string;
  if (d.verdict === "returned") description = t("repair.returned_hint");
  else if (d.verdict === "passed")
    description = km !== null && km >= 50 ? t("repair.passed_hint_km", { km: fmt(km, 0) })
      : t("repair.passed_hint", { drives: d.drives, min: minutes });
  else description = t("repair.watching_hint", { ago: ago(now - ev.ts, lang) });

  return (
    <Card className={cn("gap-3 border-l-4",
      tone === "bad" ? "border-l-bad" : tone === "ok" ? "border-l-ok" : "border-l-primary")}>
      <CardHeader>
        <CardTitle className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
          <Icon className={cn("size-4.5 shrink-0", tone === "bad" ? "text-bad" : tone === "ok" ? "text-ok" : "text-primary")} />
          <span className="whitespace-nowrap font-normal text-muted-foreground">{t("repair.title")}</span>
          <span>{title}</span>
        </CardTitle>
        {!compact && <CardDescription>{description}</CardDescription>}
        <CardAction>
          <Badge variant="outline" className="gap-1 font-normal">
            <Eraser className="size-3" />
            {ev.type === "clear_detected" ? t("repair.source_detected") : ago(now - ev.ts, lang)}
          </Badge>
        </CardAction>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        {d.verdict === "returned" && (
          <ul className="space-y-1">
            {d.returned.map((r) => {
              const after = [r.km !== null ? `${fmt(r.km, 1)} km` : null, duration(Math.max(0, r.t - ev.ts))]
                .filter(Boolean).join(" · ");
              return (
                <li key={r.code}>
                  <Link href={`/codes/#${r.code}`} className="font-mono font-semibold text-bad hover:underline">{r.code}</Link>{" "}
                  <span className="text-muted-foreground">
                    {t("repair.returned_line", { after })} ({r.kinds.map((k) => t(`codes.${k}`)).join(", ")})
                  </span>
                </li>
              );
            })}
          </ul>
        )}
        {d.verdict === "watching" && (
          <div className="space-y-1.5">
            <Progress value={progress} className="h-1.5" />
            <p className="text-xs text-muted-foreground">
              {t("repair.progress", { drives: Math.min(d.drives, 2), min: Math.min(minutes, 10) })}
              {km !== null && <> · {t("repair.progress_km", { km: fmt(km, 0) })}</>}
            </p>
          </div>
        )}
        {!compact && (
          <p className="text-xs text-muted-foreground">
            {d.codes_before.length > 0 && <>{t("repair.cleared_codes", { codes: d.codes_before.join(", ") })} · </>}
            {t("repair.checks", { n: d.checks.length })}
          </p>
        )}
      </CardContent>
    </Card>
  );
}
