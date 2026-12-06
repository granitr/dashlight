"use client";

import * as React from "react";
import { ChevronDown, Clock, Euro, Gauge as GaugeIcon, Leaf, Wrench } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { useObd } from "@/components/obd-provider";
import type { Key } from "@/lib/i18n";
import type { CodeInfo, CodeKind } from "@/lib/types";
import { cn } from "@/lib/utils";

const LIKELIHOOD_W = { high: "w-full", medium: "w-2/3", low: "w-1/3" } as const;
const LIKELIHOOD_C = { high: "bg-bad", medium: "bg-warn", low: "bg-muted-foreground/60" } as const;

export function severity(info: CodeInfo | undefined, kind?: CodeKind): "high" | "medium" | "low" {
  if (!info) return "medium";
  if (info.flags.limp_mode_possible || kind === "permanent") return "high";
  if (info.flags.mil || info.flags.emissions_relevant) return "medium";
  return "low";
}

export function KindBadge({ kind }: { kind: CodeKind }) {
  const { t } = useObd();
  const cls = {
    stored: "bg-bad/15 text-bad border-bad/20",
    pending: "bg-warn/15 text-warn border-warn/20",
    permanent: "bg-chart-2/15 text-chart-2 border-chart-2/20",
  }[kind];
  return <Badge variant="outline" className={cn("font-medium", cls)}>{t(`codes.${kind}` as Key)}</Badge>;
}

export function CodeChip({ code, info, onClick, active }: { code: string; info?: CodeInfo; onClick?: () => void; active?: boolean }) {
  const sev = severity(info);
  return (
    <button
      onClick={onClick}
      className={cn(
        "flex w-full items-center gap-3 rounded-lg border px-3 py-2 text-left transition-colors hover:bg-accent/60",
        active && "border-primary/50 bg-accent",
      )}
    >
      <span className={cn("size-2 shrink-0 rounded-full", { high: "bg-bad", medium: "bg-warn", low: "bg-ok" }[sev])} />
      <span className="font-mono text-sm font-semibold">{code}</span>
      <span className="truncate text-sm text-muted-foreground">{info?.title}</span>
    </button>
  );
}

export function CodeCard({
  info,
  kinds = [],
  ecu,
  defaultOpen = false,
  onRelated,
}: {
  info: CodeInfo;
  kinds?: CodeKind[];
  ecu?: string;
  defaultOpen?: boolean;
  onRelated?: (code: string) => void;
}) {
  const { t } = useObd();
  const [open, setOpen] = React.useState(defaultOpen);
  const sev = severity(info, kinds.includes("permanent") ? "permanent" : undefined);
  const r = info.repair;

  return (
    <div className={cn("overflow-hidden rounded-xl border bg-card transition-shadow", open && "shadow-lg shadow-black/5")}>
      <button onClick={() => setOpen((o) => !o)} className="flex w-full items-start gap-4 p-4 text-left sm:p-5">
        <div className={cn(
          "grid h-11 w-16 shrink-0 place-items-center rounded-lg font-mono text-sm font-bold",
          { high: "bg-bad/15 text-bad", medium: "bg-warn/15 text-warn", low: "bg-ok/15 text-ok" }[sev],
        )}>
          {info.code}
        </div>
        <div className="min-w-0 flex-1">
          <div className="font-medium leading-snug">{info.title}</div>
          <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
            {kinds.map((k) => <KindBadge key={k} kind={k} />)}
            {ecu && <Badge variant="secondary" className="font-normal">{ecu}</Badge>}
            {info.flags.limp_mode_possible && (
              <Badge variant="outline" className="border-bad/30 font-normal text-bad"><GaugeIcon className="size-3" />{t("codes.limp")}</Badge>
            )}
            {info.flags.emissions_relevant && (
              <Badge variant="outline" className="font-normal"><Leaf className="size-3" />{t("codes.emissions")}</Badge>
            )}
          </div>
        </div>
        <ChevronDown className={cn("mt-1 size-4 shrink-0 text-muted-foreground transition-transform", open && "rotate-180")} />
      </button>

      {open && (
        <div className="grid gap-6 border-t px-4 py-5 sm:px-5 lg:grid-cols-[1fr_280px]">
          <div className="space-y-5">
            {info.description && <p className="text-sm leading-relaxed text-foreground/85">{info.description}</p>}
            {info.causes.length > 0 && (
              <section>
                <h4 className="mb-2.5 text-xs font-semibold uppercase tracking-wide text-muted-foreground">{t("codes.causes")}</h4>
                <ul className="space-y-2.5">
                  {info.causes.map((c, i) => (
                    <li key={i} className="grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1">
                      <span className="text-sm">{c.cause}</span>
                      <span className="text-[11px] text-muted-foreground">{c.likelihood && t(`codes.likelihood.${c.likelihood}` as Key)}</span>
                      <span className="col-span-2 h-1 overflow-hidden rounded-full bg-muted">
                        <span className={cn("block h-full rounded-full", c.likelihood ? `${LIKELIHOOD_W[c.likelihood]} ${LIKELIHOOD_C[c.likelihood]}` : "w-0")} />
                      </span>
                    </li>
                  ))}
                </ul>
              </section>
            )}
            {info.symptoms.length > 0 && (
              <section>
                <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">{t("codes.symptoms")}</h4>
                <div className="flex flex-wrap gap-1.5">
                  {info.symptoms.map((s) => <Badge key={s} variant="secondary" className="font-normal">{s}</Badge>)}
                </div>
              </section>
            )}
          </div>

          <aside className="space-y-4">
            {r && (
              <div className="rounded-lg border bg-muted/30 p-4">
                <h4 className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                  <Wrench className="size-3.5" /> {t("codes.repair")}
                </h4>
                <dl className="space-y-2.5 text-sm">
                  {r.difficulty && (
                    <div className="flex items-center justify-between">
                      <dt className="text-muted-foreground">{t("codes.difficulty_label")}</dt>
                      <dd className="flex items-center gap-1.5 font-medium">
                        <span className="flex gap-0.5">
                          {[0, 1, 2].map((i) => (
                            <span key={i} className={cn("h-3 w-1.5 rounded-sm",
                              i <= ({ easy: 0, medium: 1, hard: 2 } as Record<string, number>)[r.difficulty!] ? "bg-primary" : "bg-muted")} />
                          ))}
                        </span>
                        {t(`codes.difficulty.${r.difficulty}` as Key)}
                      </dd>
                    </div>
                  )}
                  {r.eur && (
                    <div className="flex items-center justify-between">
                      <dt className="flex items-center gap-1.5 text-muted-foreground"><Euro className="size-3.5" />{t("codes.cost")}</dt>
                      <dd className="font-mono font-medium tabular">€{r.eur[0]}–{r.eur[1]}</dd>
                    </div>
                  )}
                  {r.hours && (
                    <div className="flex items-center justify-between">
                      <dt className="flex items-center gap-1.5 text-muted-foreground"><Clock className="size-3.5" />{t("codes.labour")}</dt>
                      <dd className="font-mono font-medium tabular">{r.hours[0]}–{r.hours[1]} h</dd>
                    </div>
                  )}
                  {r.diy !== null && (
                    <div className={cn("rounded-md px-2.5 py-1.5 text-center text-xs font-medium",
                      r.diy ? "bg-ok/15 text-ok" : "bg-warn/15 text-warn")}>
                      {r.diy ? t("codes.diy") : t("codes.workshop")}
                    </div>
                  )}
                </dl>
              </div>
            )}
            {info.related.length > 0 && (
              <div>
                <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">{t("codes.related")}</h4>
                <div className="flex flex-wrap gap-1.5">
                  {info.related.map((c) => (
                    <button key={c} onClick={() => onRelated?.(c)} disabled={!onRelated}
                      className="rounded-md border px-2 py-0.5 font-mono text-xs hover:bg-accent disabled:pointer-events-none">
                      {c}
                    </button>
                  ))}
                </div>
              </div>
            )}
            <p className="text-[11px] text-muted-foreground">
              {info.system} · {info.scope === "generic" ? t("codes.generic") : t("codes.manufacturer")}
              {info.source && ` · ${info.source}`}
            </p>
          </aside>
        </div>
      )}
    </div>
  );
}
