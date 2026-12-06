"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { CircleCheck, Eraser, Loader2, ScanLine, Snowflake, TriangleAlert } from "lucide-react";
import { toast } from "sonner";

import { Page, PageHeader } from "@/components/app-shell";
import { CodeCard } from "@/components/code-card";
import { ReportDialog } from "@/components/report-dialog";
import { errorMessage, useObd } from "@/components/obd-provider";
import { ConnectPrompt, EmptyState } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useHash } from "@/hooks/use-client";
import { useScan } from "@/hooks/use-data";
import { api } from "@/lib/api";
import { RepairCheckCard } from "@/components/repair-check";
import type { Key } from "@/lib/i18n";
import type { CodeKind, Scan } from "@/lib/types";
import { convert, fmt, timeAgo } from "@/lib/units";
import { cn } from "@/lib/utils";

const KINDS: CodeKind[] = ["stored", "pending", "permanent"];

interface Merged {
  code: string;
  kinds: CodeKind[];
  ecus: string[];
}

function merge(scan: Scan): Merged[] {
  const map = new Map<string, Merged>();
  for (const kind of KINDS) {
    for (const e of scan.codes[kind]) {
      for (const code of e.codes) {
        const m = map.get(code) ?? { code, kinds: [], ecus: [] };
        if (!m.kinds.includes(kind)) m.kinds.push(kind);
        if (!m.ecus.includes(e.ecu)) m.ecus.push(e.ecu);
        map.set(code, m);
      }
    }
  }
  // most serious first: stored before pending-only, limp-mode codes first
  return [...map.values()].sort((a, b) => {
    const rank = (m: Merged) =>
      (m.kinds.includes("permanent") ? 0 : 4) + (m.kinds.includes("stored") ? 0 : 2) +
      (scan.explanations[m.code]?.flags.limp_mode_possible ? 0 : 1);
    return rank(a) - rank(b) || a.code.localeCompare(b.code);
  });
}

function ClearDialog({ onCleared, disabled }: { onCleared: () => void; disabled: boolean }) {
  const { t } = useObd();
  const [typed, setTyped] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [open, setOpen] = React.useState(false);
  return (
    <Dialog open={open} onOpenChange={(o) => { setOpen(o); setTyped(""); }}>
      <DialogTrigger asChild>
        <Button variant="outline" disabled={disabled}><Eraser />{t("codes.clear")}</Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2"><TriangleAlert className="size-5 text-warn" />{t("codes.clear_title")}</DialogTitle>
          <DialogDescription className="leading-relaxed">{t("codes.clear_body")}</DialogDescription>
        </DialogHeader>
        <div className="space-y-2">
          <label className="text-sm font-medium" htmlFor="confirm-clear">{t("codes.clear_type")}</label>
          <Input id="confirm-clear" value={typed} onChange={(e) => setTyped(e.target.value)} placeholder="CLEAR" autoComplete="off" className="font-mono" />
        </div>
        <DialogFooter>
          <DialogClose asChild><Button variant="ghost">{t("common.cancel")}</Button></DialogClose>
          <Button variant="destructive" disabled={typed !== "CLEAR" || busy} onClick={async () => {
            setBusy(true);
            try {
              const r = await api.post<{ ok: boolean; codes_after: string[] }>("/api/clear", { confirm: "CLEAR" });
              if (r.ok) toast.success(t("codes.cleared"), { description: r.codes_after.length ? t("codes.still_present", { codes: r.codes_after.join(", ") }) : undefined });
              else toast.error(t("codes.no_ack"));
              setOpen(false);
              onCleared();
            } catch (e) {
              toast.error(errorMessage(e));
            } finally {
              setBusy(false);
            }
          }}>
            {busy && <Loader2 className="animate-spin" />}{t("codes.clear")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function FreezeFrameCard({ scan }: { scan: Scan }) {
  const { t, units } = useObd();
  const f = scan.freeze_frame;
  if (!f?.trigger_code || !f.values.length) return null;
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><Snowflake className="size-4 text-primary" />{t("codes.freeze")}
          <Badge variant="secondary" className="font-mono">{f.trigger_code}</Badge></CardTitle>
        <CardDescription>{t("codes.freeze_hint")}</CardDescription>
      </CardHeader>
      <CardContent>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
          {f.values.map((v) => {
            const c = convert(typeof v.value === "number" ? v.value : null, v.unit, units);
            return (
              <div key={v.name} className="rounded-lg border bg-muted/30 p-3">
                <div className="truncate text-xs text-muted-foreground">{v.description}</div>
                <div className="mt-1 font-mono text-lg font-semibold tabular">
                  {typeof v.value === "number" ? `${fmt(c.value, 1)} ` : v.text}
                  <span className="text-xs font-normal text-muted-foreground">{typeof v.value === "number" ? c.unit : ""}</span>
                </div>
              </div>
            );
          })}
        </div>
      </CardContent>
    </Card>
  );
}

export default function CodesPage() {
  const { t, lang } = useObd();
  const { scan, isLoading, scanning, run, connected } = useScan();
  const hash = useHash();
  const router = useRouter();
  const merged = scan ? merge(scan) : [];

  return (
    <Page>
      <PageHeader
        title={t("codes.title")}
        subtitle={scan ? `${t("codes.subtitle")} ${t("common.last_scan")}: ${timeAgo(scan.ts, lang)}.` : t("codes.subtitle")}
        actions={
          <>
            {scan && <ReportDialog scanId={scan.id} vin={scan.vin?.vin} />}
            <ClearDialog disabled={!connected || !scan} onCleared={() => run()} />
            <Button onClick={run} disabled={!connected || scanning}>
              {scanning ? <Loader2 className="animate-spin" /> : <ScanLine />}
              {scanning ? t("common.scanning") : t("common.rescan")}
            </Button>
          </>
        }
      />

      <RepairCheckCard compact />

      {isLoading ? (
        <div className="space-y-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-20 rounded-xl" />)}</div>
      ) : !scan ? (
        connected
          ? <EmptyState icon={ScanLine} title={t("dash.no_scan")} action={<Button onClick={run} disabled={scanning}>{scanning ? <Loader2 className="animate-spin" /> : <ScanLine />}{t("common.scan")}</Button>} />
          : <ConnectPrompt />
      ) : (
        <>
          <div className="grid gap-3 md:grid-cols-3">
            {KINDS.map((k) => {
              const n = new Set(scan.codes[k].flatMap((e) => e.codes)).size;
              const answered = scan.codes[k].length > 0;
              return (
                <Tooltip key={k}>
                  <TooltipTrigger asChild>
                    <div className={cn("flex items-center justify-between rounded-xl border bg-card px-4 py-3",
                      n > 0 && { stored: "border-bad/30", pending: "border-warn/30", permanent: "border-chart-2/30" }[k])}>
                      <div>
                        <div className="text-sm font-medium">{t(`codes.${k}` as Key)}</div>
                        <div className="text-xs text-muted-foreground">
                          {answered ? scan.codes[k].map((e) => e.ecu.replace(/ \(.*\)/, "")).join(" · ") : t("common.no_reply")}
                        </div>
                      </div>
                      <span className={cn("font-mono text-2xl font-semibold tabular",
                        n > 0 ? { stored: "text-bad", pending: "text-warn", permanent: "text-chart-2" }[k] : "text-muted-foreground")}>{n}</span>
                    </div>
                  </TooltipTrigger>
                  <TooltipContent className="max-w-xs">{t(`codes.${k}_hint` as Key)}</TooltipContent>
                </Tooltip>
              );
            })}
          </div>

          {merged.length === 0 ? (
            <EmptyState icon={CircleCheck} title={t("dash.healthy")} className="border-ok/30" />
          ) : (
            <div className="space-y-3">
              {merged.map((m) => scan.explanations[m.code] && (
                <div key={m.code} id={m.code} className="scroll-mt-20">
                  <CodeCard
                    info={scan.explanations[m.code]}
                    kinds={m.kinds}
                    ecu={m.ecus.join(", ")}
                    defaultOpen={hash ? hash === m.code : merged.length <= 3}
                    onRelated={(c) => router.push(`/library/?code=${c}`)}
                  />
                </div>
              ))}
            </div>
          )}
          <FreezeFrameCard scan={scan} />
        </>
      )}
    </Page>
  );
}
