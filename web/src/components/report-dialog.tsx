"use client";

import * as React from "react";
import useSWR from "swr";
import { Download, FileText } from "lucide-react";

import { useObd } from "@/components/obd-provider";
import { Button } from "@/components/ui/button";
import {
  Dialog, DialogClose, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { downloadUrl, fetcher } from "@/lib/api";
import type { RecordingSummary } from "@/lib/types";
import { dateTime, duration } from "@/lib/units";

/** "Generate report" button + options dialog. Downloads a PDF from /api/report. */
export function ReportDialog({ scanId, vin, variant = "outline" }: {
  scanId: number;
  vin?: string | null;
  variant?: "outline" | "default" | "ghost";
}) {
  const { t, lang, state } = useObd();
  const [open, setOpen] = React.useState(false);
  const [reportLang, setReportLang] = React.useState<"en" | "de">(lang);
  const [fullVin, setFullVin] = React.useState(!(state?.settings.mask_vin ?? true));
  const [recording, setRecording] = React.useState<string | null>(null);
  const { data: recordings } = useSWR<RecordingSummary[]>(open ? "/api/recordings" : null, fetcher);
  // only drives of this vehicle (or recordings made without a known VIN)
  const mine = (recordings ?? []).filter((r) => r.ended && r.sample_count > 0 && (!vin || !r.vin || r.vin === vin));
  const selected = recording ?? (mine[0] ? String(mine[0].id) : "none");

  const onOpenChange = (o: boolean) => {
    if (o) {
      setReportLang(lang);
      setFullVin(!(state?.settings.mask_vin ?? true));
      setRecording(null);
    }
    setOpen(o);
  };

  const params = new URLSearchParams({ scan: String(scanId), lang: reportLang, full_vin: String(fullVin) });
  if (selected !== "none") params.set("recording", selected);
  const href = downloadUrl(`/api/report?${params}`);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        <Button variant={variant}><FileText />{t("report.button")}</Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("report.title")}</DialogTitle>
          <DialogDescription>{t("report.desc")}</DialogDescription>
        </DialogHeader>
        <div className="divide-y">
          <div className="flex items-center justify-between gap-4 py-3">
            <Label>{t("set.lang")}</Label>
            <ToggleGroup type="single" variant="outline" value={reportLang}
              onValueChange={(v) => v && setReportLang(v as "en" | "de")}>
              <ToggleGroupItem value="en" className="px-3">English</ToggleGroupItem>
              <ToggleGroupItem value="de" className="px-3">Deutsch</ToggleGroupItem>
            </ToggleGroup>
          </div>
          <div className="flex flex-col gap-2 py-3">
            <div>
              <Label>{t("report.recording")}</Label>
              <p className="mt-1 text-xs text-muted-foreground">{t("report.recording_hint")}</p>
            </div>
            <Select value={selected} onValueChange={setRecording}>
              <SelectTrigger className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="none">{t("report.none")}</SelectItem>
                {mine.map((r) => (
                  <SelectItem key={r.id} value={String(r.id)}>
                    {r.name} · {dateTime(r.started, lang)} · {duration((r.ended ?? r.started) - r.started)}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="flex items-center justify-between gap-4 py-3">
            <div>
              <Label htmlFor="report-vin">{t("report.full_vin")}</Label>
              <p className="mt-1 text-xs text-muted-foreground">{t("report.full_vin_hint")}</p>
            </div>
            <Switch id="report-vin" checked={fullVin} onCheckedChange={setFullVin} />
          </div>
        </div>
        <DialogFooter>
          <DialogClose asChild><Button variant="ghost">{t("common.cancel")}</Button></DialogClose>
          <Button asChild onClick={() => setTimeout(() => setOpen(false), 300)}>
            <a href={href} download><Download />{t("report.download")}</a>
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
