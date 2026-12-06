"use client";

import * as React from "react";
import { CircleCheck, CircleDashed, Loader2, RefreshCw, ShieldAlert, ShieldCheck } from "lucide-react";
import { toast } from "sonner";

import { Page, PageHeader } from "@/components/app-shell";
import { errorMessage, useObd } from "@/components/obd-provider";
import { ConnectPrompt, EmptyState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useScan } from "@/hooks/use-data";
import { api } from "@/lib/api";
import type { Readiness } from "@/lib/types";
import { timeAgo } from "@/lib/units";
import { cn } from "@/lib/utils";

const ABOUT: Record<string, { en: string; de: string }> = {
  Misfire: { en: "Watches crankshaft speed for misfiring cylinders.", de: "Überwacht die Kurbelwellendrehzahl auf Zündaussetzer." },
  "Fuel System": { en: "Checks that fuel mixture corrections stay within limits.", de: "Prüft, ob die Gemischkorrektur im Rahmen bleibt." },
  Component: { en: "Electrical checks of sensors and actuators.", de: "Elektrische Prüfung von Sensoren und Stellern." },
  Catalyst: { en: "Measures how well the catalytic converter stores oxygen.", de: "Misst die Sauerstoffspeicherung des Katalysators." },
  "Heated Catalyst": { en: "Checks the catalyst heater.", de: "Prüft die Katalysatorheizung." },
  "Evaporative System": { en: "Looks for fuel vapour leaks (e.g. a loose fuel cap).", de: "Sucht Kraftstoffdampf-Lecks (z. B. offener Tankdeckel)." },
  "Secondary Air System": { en: "Checks the air pump used during cold starts.", de: "Prüft die Sekundärluftpumpe beim Kaltstart." },
  "Oxygen Sensor": { en: "Checks oxygen sensor response.", de: "Prüft das Ansprechverhalten der Lambdasonden." },
  "Oxygen Sensor Heater": { en: "Checks the oxygen sensor heaters.", de: "Prüft die Lambdasondenheizung." },
  "EGR/VVT System": { en: "Checks exhaust gas recirculation / variable valve timing.", de: "Prüft Abgasrückführung / variable Ventilsteuerung." },
  "NMHC Catalyst": { en: "Diesel oxidation catalyst efficiency.", de: "Wirkungsgrad des Diesel-Oxidationskatalysators." },
  "NOx/SCR Aftertreatment": { en: "NOx reduction (AdBlue/SCR or NOx trap).", de: "NOx-Reduktion (AdBlue/SCR oder NOx-Speicher)." },
  "Boost Pressure": { en: "Turbo/boost pressure control.", de: "Ladedruckregelung des Turboladers." },
  "Exhaust Gas Sensor": { en: "Diesel exhaust gas (NOx/lambda) sensors.", de: "Diesel-Abgassensoren (NOx/Lambda)." },
  "Particulate Filter": { en: "Diesel particulate filter loading and regeneration.", de: "Beladung und Regeneration des Partikelfilters." },
};

export default function ReadinessPage() {
  const { t, lang, state } = useObd();
  const { scan, isLoading } = useScan();
  const [fresh, setFresh] = React.useState<{ r: Readiness; ts: number } | null>(null);
  const [busy, setBusy] = React.useState(false);
  const connected = state?.connection === "connected";
  const data = fresh?.r ?? scan?.readiness ?? null;
  const ts = fresh?.ts ?? scan?.ts;

  const refresh = async () => {
    setBusy(true);
    try {
      setFresh({ r: await api.get<Readiness>("/api/readiness"), ts: Date.now() / 1000 });
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  const monitors = data?.monitors ?? [];
  const done = monitors.filter((m) => m.complete).length;
  const ok = monitors.length > 0 && done === monitors.length;

  return (
    <Page>
      <PageHeader
        title={t("ready.title")}
        subtitle={t("ready.subtitle")}
        actions={<Button variant="outline" onClick={refresh} disabled={!connected || busy}>
          {busy ? <Loader2 className="animate-spin" /> : <RefreshCw />}{t("common.rescan")}</Button>}
      />
      {isLoading ? (
        <Skeleton className="h-28 rounded-xl" />
      ) : !data ? (
        connected ? <Button onClick={refresh} className="self-start">{t("common.scan")}</Button> : <ConnectPrompt />
      ) : monitors.length === 0 ? (
        <EmptyState icon={CircleDashed} title={t("ready.none")} />
      ) : (
        <>
          <div className={cn("flex flex-col gap-4 rounded-2xl border p-6 sm:flex-row sm:items-center",
            ok ? "border-ok/30 bg-gradient-to-r from-ok/10 to-transparent" : "border-warn/30 bg-gradient-to-r from-warn/10 to-transparent")}>
            <div className={cn("grid size-14 shrink-0 place-items-center rounded-2xl", ok ? "bg-ok/15 text-ok" : "bg-warn/15 text-warn")}>
              {ok ? <ShieldCheck className="size-7" /> : <ShieldAlert className="size-7" />}
            </div>
            <div className="flex-1">
              <div className="text-lg font-semibold">{ok ? t("ready.verdict_ok") : t("ready.verdict_bad")}</div>
              <p className="mt-0.5 text-sm text-muted-foreground">
                {done} / {monitors.length} {t("ready.complete").toLowerCase()}
                {!ok && ` · ${t("ready.hint")}`}
              </p>
            </div>
            {ts && <span className="text-xs text-muted-foreground">{timeAgo(ts, lang)}</span>}
          </div>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {monitors.map((m) => (
              <div key={m.monitor} className="flex gap-3 rounded-xl border bg-card p-4">
                {m.complete
                  ? <CircleCheck className="mt-0.5 size-5 shrink-0 text-ok" />
                  : <CircleDashed className="mt-0.5 size-5 shrink-0 animate-[spin_6s_linear_infinite] text-warn" />}
                <div>
                  <div className="flex items-center gap-2 font-medium">
                    {m.monitor}
                    <span className={cn("text-xs font-normal", m.complete ? "text-ok" : "text-warn")}>
                      {m.complete ? t("ready.complete") : t("ready.incomplete")}
                    </span>
                  </div>
                  {ABOUT[m.monitor] && <p className="mt-1 text-sm text-muted-foreground">{ABOUT[m.monitor][lang]}</p>}
                </div>
              </div>
            ))}
          </div>
        </>
      )}
    </Page>
  );
}
