"use client";

import * as React from "react";
import { useTheme } from "next-themes";
import { Bluetooth, Cable, Loader2, Monitor, Moon, PlugZap, Sun, Wifi } from "lucide-react";
import { toast } from "sonner";

import { Page, PageHeader } from "@/components/app-shell";
import { useObd } from "@/components/obd-provider";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Separator } from "@/components/ui/separator";
import { Switch } from "@/components/ui/switch";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";

const PRESETS = [
  { icon: Wifi, label: "Wi-Fi adapter", port: "socket://192.168.0.10:35000" },
  { icon: Bluetooth, label: "Bluetooth (rfcomm)", port: "/dev/rfcomm0" },
  { icon: Cable, label: "USB", port: "/dev/ttyUSB0" },
  { icon: PlugZap, label: "Local bridge", port: "socket://127.0.0.1:35000" },
];

function Row({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-3 py-4 sm:flex-row sm:items-center sm:justify-between">
      <div className="max-w-md">
        <Label className="text-sm font-medium">{label}</Label>
        {hint && <p className="mt-1 text-xs text-muted-foreground">{hint}</p>}
      </div>
      <div className="shrink-0">{children}</div>
    </div>
  );
}

export default function SettingsPage() {
  const { state } = useObd();
  const s = state?.settings;
  if (!s) return <Page><Loader2 className="animate-spin" /></Page>;
  return <SettingsForm key={`${s.port}|${s.timeout}`} />;
}

function SettingsForm() {
  const { state, t, updateSettings, connect } = useObd();
  const { theme, setTheme } = useTheme();
  const s = state!.settings;
  const [port, setPort] = React.useState(s.port);
  const [timeout, setTimeoutVal] = React.useState(String(s.timeout));
  const connecting = state?.connection === "connecting";

  return (
    <Page className="max-w-3xl">
      <PageHeader title={t("set.title")} />

      <Card>
        <CardHeader>
          <CardTitle>{t("set.adapter")}</CardTitle>
          <CardDescription>{t("set.port_hint")}</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {PRESETS.map(({ icon: Icon, label, port: p }) => (
              <button key={p} onClick={() => setPort(p)}
                className={`flex flex-col items-start gap-1.5 rounded-lg border p-3 text-left text-xs transition-colors hover:bg-accent ${port === p ? "border-primary/50 bg-primary/10" : ""}`}>
                <Icon className="size-4 text-primary" />
                <span className="font-medium">{label}</span>
                <span className="truncate font-mono text-[10px] text-muted-foreground">{p}</span>
              </button>
            ))}
          </div>
          <div className="flex flex-col gap-2 sm:flex-row">
            <Input value={port} onChange={(e) => setPort(e.target.value)} className="font-mono" aria-label={t("set.port")} />
            <Button disabled={connecting || !port} onClick={async () => {
              await updateSettings({ port });
              await connect(port);
            }}>
              {connecting ? <Loader2 className="animate-spin" /> : <PlugZap />}
              {t("common.save")} & {t("conn.connect").toLowerCase()}
            </Button>
          </div>
          <Separator />
          <Row label={t("set.timeout")}>
            <Input type="number" min={1} max={30} step={0.5} value={timeout} className="w-24"
              onChange={(e) => setTimeoutVal(e.target.value)}
              onBlur={() => { const v = Number(timeout); if (v >= 1 && v <= 30 && v !== s.timeout) updateSettings({ timeout: v }); }} />
          </Row>
          <Row label={t("set.auto")}>
            <Switch checked={s.auto_connect} onCheckedChange={(v) => updateSettings({ auto_connect: v })} />
          </Row>
          <Row label={t("set.auto_record")} hint={t("set.auto_record_hint")}>
            <Switch checked={s.auto_record ?? true} onCheckedChange={(v) => updateSettings({ auto_record: v })} />
          </Row>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>{t("set.display")}</CardTitle></CardHeader>
        <CardContent className="divide-y">
          <Row label={t("set.lang")} hint={t("set.lang_hint")}>
            <ToggleGroup type="single" variant="outline" value={s.lang} onValueChange={(v) => v && updateSettings({ lang: v as "en" | "de" })}>
              <ToggleGroupItem value="en" className="px-3">English</ToggleGroupItem>
              <ToggleGroupItem value="de" className="px-3">Deutsch</ToggleGroupItem>
            </ToggleGroup>
          </Row>
          <Row label={t("set.units")}>
            <ToggleGroup type="single" variant="outline" value={s.units} onValueChange={(v) => v && updateSettings({ units: v as "metric" | "imperial" })}>
              <ToggleGroupItem value="metric" className="px-3">{t("set.metric")}</ToggleGroupItem>
              <ToggleGroupItem value="imperial" className="px-3">{t("set.imperial")}</ToggleGroupItem>
            </ToggleGroup>
          </Row>
          <Row label={t("set.theme")}>
            <ToggleGroup type="single" variant="outline" value={theme} onValueChange={(v) => v && setTheme(v)}>
              <ToggleGroupItem value="light" aria-label="Light"><Sun /></ToggleGroupItem>
              <ToggleGroupItem value="dark" aria-label="Dark"><Moon /></ToggleGroupItem>
              <ToggleGroupItem value="system" aria-label="System"><Monitor /></ToggleGroupItem>
            </ToggleGroup>
          </Row>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>{t("set.privacy")}</CardTitle></CardHeader>
        <CardContent>
          <Row label={t("set.mask")} hint={t("set.mask_hint")}>
            <Switch checked={s.mask_vin} onCheckedChange={(v) => { updateSettings({ mask_vin: v }); toast.success(t("common.saved")); }} />
          </Row>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>{t("set.about")}</CardTitle></CardHeader>
        <CardContent className="space-y-1.5 text-sm text-muted-foreground">
          <p>Dashlight {state?.version}: open-source OBD-II diagnostics for ELM327 adapters.</p>
          <p>Car communication: <a className="underline" href="https://github.com/brendan-w/python-OBD" target="_blank" rel="noreferrer">python-OBD</a> (GPL-2.0).</p>
          <p>Code explanations: {state?.dtc_source ?? "OBDex"}.</p>
          <p className="text-xs">Data stays on this computer. Explanations of generic codes may differ from a manufacturer&apos;s own definitions.</p>
        </CardContent>
      </Card>
    </Page>
  );
}
