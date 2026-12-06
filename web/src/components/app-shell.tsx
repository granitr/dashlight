"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useTheme } from "next-themes";
import {
  Activity,
  BookOpen,
  CarFront,
  History,
  LayoutDashboard,
  Loader2,
  Menu,
  Moon,
  Plug,
  PlugZap,
  Settings as SettingsIcon,
  ShieldCheck,
  Sun,
  TriangleAlert,
  Unplug,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useObd } from "@/components/obd-provider";
import type { Key } from "@/lib/i18n";
import { fmt, maskVin } from "@/lib/units";
import { useMounted } from "@/hooks/use-client";
import { Logo } from "@/components/logo";
import { cn } from "@/lib/utils";

const NAV: { href: string; key: Key; icon: React.ComponentType<{ className?: string }> }[] = [
  { href: "/", key: "nav.dashboard", icon: LayoutDashboard },
  { href: "/live/", key: "nav.live", icon: Activity },
  { href: "/codes/", key: "nav.codes", icon: TriangleAlert },
  { href: "/readiness/", key: "nav.readiness", icon: ShieldCheck },
  { href: "/used-car/", key: "nav.used_car", icon: CarFront },
  { href: "/library/", key: "nav.library", icon: BookOpen },
  { href: "/history/", key: "nav.history", icon: History },
  { href: "/settings/", key: "nav.settings", icon: SettingsIcon },
];

function Brand() {
  const { t } = useObd();
  return (
    <Link href="/" className="flex items-center gap-2.5 px-2">
      <Logo size={32} className="shrink-0 drop-shadow-[0_0_10px_rgba(34,211,238,0.25)]" />
      <span className="leading-tight">
        <span className="block text-sm font-semibold tracking-tight">Dashlight</span>
        <span className="block text-[11px] text-muted-foreground">{t("brand.tagline")}</span>
      </span>
    </Link>
  );
}

function NavLinks({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();
  const { t } = useObd();
  return (
    <nav className="flex flex-col gap-0.5">
      {NAV.map(({ href, key, icon: Icon }) => {
        const active = href === "/" ? pathname === "/" : pathname.startsWith(href.replace(/\/$/, ""));
        return (
          <Link
            key={href}
            href={href}
            onClick={onNavigate}
            className={cn(
              "group flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors",
              active
                ? "bg-sidebar-accent text-sidebar-accent-foreground font-medium"
                : "text-sidebar-foreground/70 hover:bg-sidebar-accent/60 hover:text-sidebar-foreground",
            )}
          >
            <Icon className={cn("size-4", active ? "text-primary" : "opacity-70 group-hover:opacity-100")} />
            {t(key)}
          </Link>
        );
      })}
    </nav>
  );
}

export function ConnectionPill({ compact = false }: { compact?: boolean }) {
  const { state, server, t } = useObd();
  const c = server !== "online" ? "error" : state?.connection ?? "disconnected";
  const label =
    server === "offline" ? t("conn.server_down") : t(`conn.${c}` as Key);
  const color = {
    connected: "bg-ok",
    connecting: "bg-warn animate-pulse",
    disconnected: "bg-muted-foreground",
    error: "bg-bad",
  }[c];
  return (
    <span className="inline-flex items-center gap-2 text-xs text-muted-foreground">
      <span className="relative flex size-2">
        {c === "connected" && <span className="absolute inline-flex size-full animate-ping rounded-full bg-ok opacity-50" />}
        <span className={cn("relative inline-flex size-2 rounded-full", color)} />
      </span>
      {!compact && <span className="truncate">{label}</span>}
    </span>
  );
}

function ConnectButton() {
  const { state, server, t, connect, disconnect } = useObd();
  if (server !== "online" || !state) return null;
  if (state.connection === "connecting")
    return (
      <Button size="sm" variant="outline" disabled>
        <Loader2 className="animate-spin" /> {t("conn.connecting")}
      </Button>
    );
  if (state.connection === "connected")
    return (
      <Button size="sm" variant="ghost" onClick={() => disconnect()}>
        <Unplug /> <span className="hidden sm:inline">{t("conn.disconnect")}</span>
      </Button>
    );
  return (
    <Button size="sm" onClick={() => connect()}>
      <PlugZap /> {state.connection === "error" ? t("conn.retry") : t("conn.connect")}
    </Button>
  );
}

function ThemeToggle() {
  const { resolvedTheme, setTheme } = useTheme();
  const mounted = useMounted();
  return (
    <Button
      size="icon"
      variant="ghost"
      aria-label="Toggle theme"
      onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}
    >
      {mounted && resolvedTheme === "dark" ? <Sun /> : <Moon />}
    </Button>
  );
}

function VehicleBadge() {
  const { state } = useObd();
  const vin = state?.vin;
  const volt = state?.info?.battery_voltage;
  if (!state || state.connection !== "connected") return null;
  return (
    <div className="hidden min-w-0 items-center gap-3 md:flex">
      <CarFront className="size-4 shrink-0 text-muted-foreground" />
      <div className="min-w-0 leading-tight">
        <div className="truncate text-sm font-medium">{vin?.manufacturer ?? state.info?.protocol ?? "Vehicle"}</div>
        <div className="truncate font-mono text-[11px] text-muted-foreground">
          {vin ? maskVin(vin.vin, state.settings.mask_vin) : state.info?.adapter}
        </div>
      </div>
      {volt != null && (
        <Tooltip>
          <TooltipTrigger asChild>
            <span
              className={cn(
                "rounded-md border px-2 py-0.5 font-mono text-xs tabular",
                volt < 11.8 ? "border-bad/40 text-bad" : "text-muted-foreground",
              )}
            >
              {fmt(volt, 1)} V
            </span>
          </TooltipTrigger>
          <TooltipContent>Battery voltage at the OBD port</TooltipContent>
        </Tooltip>
      )}
    </div>
  );
}

function ServerDown() {
  const { t } = useObd();
  return (
    <div className="grid flex-1 place-items-center p-8">
      <div className="max-w-md text-center">
        <div className="mx-auto mb-4 grid size-12 place-items-center rounded-full bg-bad/15 text-bad">
          <Plug className="size-5" />
        </div>
        <h2 className="text-lg font-semibold">{t("conn.server_down")}</h2>
        <p className="mt-2 text-sm text-muted-foreground">{t("conn.server_down_hint")}</p>
      </div>
    </div>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const { server, state, t } = useObd();
  const [open, setOpen] = React.useState(false);
  return (
    <div className="flex min-h-svh">
      <aside className="sticky top-0 hidden h-svh w-60 shrink-0 flex-col gap-6 border-r border-sidebar-border bg-sidebar p-3 lg:flex">
        <div className="pt-2"><Brand /></div>
        <NavLinks />
        <div className="mt-auto rounded-lg border border-sidebar-border p-3">
          <ConnectionPill />
          {state?.info && (
            <div className="mt-2 space-y-0.5 text-[11px] text-muted-foreground">
              <div className="truncate">{state.info.adapter}</div>
              <div className="truncate">{state.info.protocol}</div>
            </div>
          )}
          {state?.connection === "error" && state.message && (
            <p className="mt-2 line-clamp-3 text-[11px] text-bad/90">{state.message}</p>
          )}
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b bg-background/80 px-4 backdrop-blur-md sm:px-6">
          <Sheet open={open} onOpenChange={setOpen}>
            <SheetTrigger asChild>
              <Button size="icon" variant="ghost" className="lg:hidden" aria-label="Menu">
                <Menu />
              </Button>
            </SheetTrigger>
            <SheetContent side="left" className="w-64 bg-sidebar p-3">
              <SheetTitle className="sr-only">Navigation</SheetTitle>
              <div className="flex h-full flex-col gap-6 pt-2">
                <Brand />
                <NavLinks onNavigate={() => setOpen(false)} />
                <div className="mt-auto p-2"><ConnectionPill /></div>
              </div>
            </SheetContent>
          </Sheet>
          <VehicleBadge />
          <div className="ml-auto flex items-center gap-2">
            {state?.busy && (
              <span className="hidden items-center gap-1.5 text-xs text-muted-foreground sm:flex">
                <Loader2 className="size-3.5 animate-spin" /> {state.busy}
              </span>
            )}
            {state?.recording && (
              <Link href="/live/" className="flex items-center gap-1.5 rounded-full bg-bad/15 px-2.5 py-1 text-xs font-medium text-bad">
                <span className="size-1.5 animate-pulse rounded-full bg-bad" /> {t("live.recording")}
              </Link>
            )}
            <span className="lg:hidden"><ConnectionPill compact /></span>
            <ConnectButton />
            <ThemeToggle />
          </div>
        </header>
        <main className="flex flex-1 flex-col">
          {server === "offline" ? <ServerDown /> : children}
        </main>
      </div>
    </div>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: React.ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-muted-foreground">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Page({ children, className }: { children: React.ReactNode; className?: string }) {
  return <div className={cn("mx-auto flex w-full max-w-7xl flex-col gap-6 p-4 sm:p-6 lg:p-8", className)}>{children}</div>;
}
