"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { Check, CircleDot, Gauge as GaugeIcon, LineChart, Plus, Search, Square, Table2 } from "lucide-react";
import { toast } from "sonner";

import { Page, PageHeader } from "@/components/app-shell";
import { LiveChart, LiveGauge, LiveTile, useSensor } from "@/components/live";
import { errorMessage, useObd, useWatch } from "@/components/obd-provider";
import { ConnectPrompt, EmptyState } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { useLocalStorage, useNow } from "@/hooks/use-client";
import { useSensors } from "@/hooks/use-data";
import { api } from "@/lib/api";
import type { Key } from "@/lib/i18n";
import type { SensorMeta } from "@/lib/types";
import { duration, fmt } from "@/lib/units";
import { cn } from "@/lib/utils";

const DEFAULTS = ["RPM", "SPEED", "COOLANT_TEMP", "OIL_TEMP", "ENGINE_LOAD", "MAF", "INTAKE_PRESSURE", "CONTROL_MODULE_VOLTAGE"];
const STORAGE_KEY = "obd-diag.live.sensors";
const VIEW_KEY = "obd-diag.live.view";
const GROUPS = ["engine", "temps", "air", "fuel", "electrical", "diagnostics", "other"];

type View = "gauges" | "charts" | "table";

function SensorPicker({ sensors, selected, onChange }: { sensors: SensorMeta[]; selected: string[]; onChange: (s: string[]) => void }) {
  const { t } = useObd();
  const [q, setQ] = React.useState("");
  const [draft, setDraft] = React.useState(selected);
  const [open, setOpen] = React.useState(false);
  const onOpenChange = (o: boolean) => {
    if (o) setDraft(selected);
    setOpen(o);
  };
  const filtered = sensors.filter((s) => `${s.label} ${s.description} ${s.name}`.toLowerCase().includes(q.toLowerCase()));
  const groups = Object.entries(
    filtered.reduce<Record<string, SensorMeta[]>>((acc, s) => ((acc[s.group] ??= []).push(s), acc), {}),
  ).sort(([a], [b]) => GROUPS.indexOf(a) - GROUPS.indexOf(b));
  const toggle = (n: string) => setDraft((d) => (d.includes(n) ? d.filter((x) => x !== n) : [...d, n]));

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        <Button variant="outline"><Plus />{t("live.add")}</Button>
      </DialogTrigger>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>{t("live.sensors")}</DialogTitle>
          <DialogDescription>{t("live.subtitle")}</DialogDescription>
        </DialogHeader>
        <div className="relative">
          <Search className="absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("common.search")} className="pl-9" />
        </div>
        <ScrollArea className="h-[55vh] pr-3">
          <div className="space-y-5">
            {groups.map(([g, items]) => (
              <div key={g}>
                <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">{GROUPS.includes(g) ? t(`grp.${g}` as Key) : g}</h4>
                <div className="grid gap-1.5 sm:grid-cols-2">
                  {items.map((s) => {
                    const on = draft.includes(s.name);
                    return (
                      <button key={s.name} onClick={() => toggle(s.name)}
                        className={cn("flex items-center gap-3 rounded-lg border px-3 py-2 text-left text-sm transition-colors",
                          on ? "border-primary/50 bg-primary/10" : "hover:bg-accent")}>
                        <span className={cn("grid size-4 shrink-0 place-items-center rounded border", on && "border-primary bg-primary text-primary-foreground")}>
                          {on && <Check className="size-3" />}
                        </span>
                        <span className="min-w-0">
                          <span className="block truncate">{s.label}</span>
                          <span className="block truncate font-mono text-[10px] text-muted-foreground">{s.name}</span>
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        </ScrollArea>
        <DialogFooter className="items-center sm:justify-between">
          <span className="text-xs text-muted-foreground">{t("common.selected", { n: draft.length })}</span>
          <Button onClick={() => { onChange(draft); setOpen(false); }}>{t("common.save")}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function RecordButton({ selected }: { selected: string[] }) {
  const { state, t } = useObd();
  const rec = state?.recording;
  const router = useRouter();
  const now = useNow(1000);
  if (rec) {
    return (
      <Button variant="destructive" onClick={async () => {
        const r = await api.post<{ id: number }>("/api/recordings/stop");
        toast.success(t("live.saved"), { action: { label: t("common.view"), onClick: () => router.push(`/history/?rec=${r.id}`) } });
      }}>
        <Square className="fill-current" />{t("live.stop")}
        <span className="font-mono tabular">{duration(Math.max(0, now - rec.started))}</span>
      </Button>
    );
  }
  return (
    <Button variant="outline" disabled={!selected.length} onClick={async () => {
      try {
        await api.post("/api/recordings/start", { name: "", sensors: selected });
      } catch (e) {
        toast.error(errorMessage(e));
      }
    }}>
      <CircleDot className="text-bad" />{t("live.record")}
    </Button>
  );
}

function TableRowLive({ meta }: { meta: SensorMeta }) {
  const s = useSensor(meta.name);
  return (
    <TableRow className={cn(s.has && s.stale && "opacity-60")}>
      <TableCell className="font-medium">{meta.label}</TableCell>
      <TableCell className="text-right font-mono tabular">
        {typeof s.value === "number" ? fmt(s.value, meta.decimals) : s.text ?? "—"}
      </TableCell>
      <TableCell className="text-muted-foreground">{typeof s.value === "number" ? s.unit : ""}</TableCell>
      <TableCell className="hidden font-mono text-xs text-muted-foreground sm:table-cell">{meta.name}</TableCell>
    </TableRow>
  );
}

export default function LivePage() {
  const { state, t } = useObd();
  const { sensors, byName, connected, isLoading } = useSensors();
  const [saved, setSaved] = React.useState<string[] | null>(null);
  const [stored, setStored] = useLocalStorage<string[] | null>(STORAGE_KEY, null);
  const [view, setView] = useLocalStorage<View>(VIEW_KEY, "gauges");

  const picked = (saved ?? stored ?? DEFAULTS).filter((n) => byName.has(n));
  const active = picked.length || saved || stored ? picked : sensors.slice(0, 6).map((s) => s.name);
  const selected = sensors.length ? active : null;
  useWatch(active);

  const update = (s: string[]) => {
    setSaved(s);
    setStored(s);
  };
  const changeView = (v: string) => {
    if (v) setView(v as View);
  };

  return (
    <Page>
      <PageHeader
        title={t("live.title")}
        subtitle={t("live.subtitle")}
        actions={connected && (
          <>
            <Badge variant="outline" className="h-9 gap-1.5 px-3 font-mono tabular">
              <span className="size-1.5 animate-pulse rounded-full bg-ok" />{fmt(state?.rate_hz ?? 0, 1)} {t("live.rate")}
            </Badge>
            <ToggleGroup type="single" variant="outline" value={view} onValueChange={changeView}>
              <ToggleGroupItem value="gauges" aria-label={t("live.view_gauges")}><GaugeIcon /></ToggleGroupItem>
              <ToggleGroupItem value="charts" aria-label={t("live.view_charts")}><LineChart /></ToggleGroupItem>
              <ToggleGroupItem value="table" aria-label={t("live.view_table")}><Table2 /></ToggleGroupItem>
            </ToggleGroup>
            <SensorPicker sensors={sensors} selected={active} onChange={update} />
            <RecordButton selected={active} />
          </>
        )}
      />

      {!connected ? (
        <ConnectPrompt />
      ) : isLoading || selected === null ? (
        <div className="grid grid-cols-2 gap-4 md:grid-cols-4">{Array.from({ length: 8 }, (_, i) => <Skeleton key={i} className="h-40 rounded-xl" />)}</div>
      ) : !active.length ? (
        <EmptyState icon={GaugeIcon} title={t("live.no_sensors")} action={<SensorPicker sensors={sensors} selected={active} onChange={update} />} />
      ) : view === "gauges" ? (
        <>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-4">
            {active.slice(0, 4).map((n) => (
              <Card key={n} className="bg-grid py-4">
                <CardContent className="px-4"><LiveGauge meta={byName.get(n)!} /></CardContent>
              </Card>
            ))}
          </div>
          {active.length > 4 && (
            <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-4">
              {active.slice(4).map((n) => (
                <LiveTile key={n} meta={byName.get(n)!} onRemove={() => update(active.filter((x) => x !== n))} />
              ))}
            </div>
          )}
        </>
      ) : view === "charts" ? (
        <div className="grid gap-4 lg:grid-cols-2">
          {active.map((n, i) => (
            <Card key={n} className="gap-2">
              <CardHeader className="flex-row items-center justify-between">
                <CardTitle className="text-sm">{byName.get(n)!.label}</CardTitle>
                <span className="text-xs text-muted-foreground">{t("live.chart")}</span>
              </CardHeader>
              <CardContent className="px-3"><LiveChart meta={byName.get(n)!} colorIndex={i} /></CardContent>
            </Card>
          ))}
        </div>
      ) : (
        <Card className="py-2">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>{t("live.sensors")}</TableHead>
                <TableHead className="text-right">{t("common.value")}</TableHead>
                <TableHead>{t("common.unit")}</TableHead>
                <TableHead className="hidden sm:table-cell">PID</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>{active.map((n) => <TableRowLive key={n} meta={byName.get(n)!} />)}</TableBody>
          </Table>
        </Card>
      )}
    </Page>
  );
}
