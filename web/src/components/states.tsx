"use client";

import * as React from "react";
import { Loader2, PlugZap } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useObd } from "@/components/obd-provider";
import { cn } from "@/lib/utils";

export function EmptyState({
  icon: Icon,
  title,
  body,
  action,
  className,
}: {
  icon: React.ComponentType<{ className?: string }>;
  title: string;
  body?: React.ReactNode;
  action?: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-col items-center justify-center rounded-xl border border-dashed px-6 py-14 text-center", className)}>
      <div className="mb-4 grid size-11 place-items-center rounded-full bg-muted text-muted-foreground">
        <Icon className="size-5" />
      </div>
      <h3 className="font-medium">{title}</h3>
      {body && <div className="mt-1.5 max-w-md text-sm text-muted-foreground">{body}</div>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

/** Shown in place of car-dependent content while not connected. */
export function ConnectPrompt({ className }: { className?: string }) {
  const { state, t, connect } = useObd();
  const connecting = state?.connection === "connecting";
  return (
    <EmptyState
      className={className}
      icon={PlugZap}
      title={state?.connection === "error" ? t("conn.error") : t("conn.disconnected")}
      body={
        <>
          <p>{t("conn.need")}</p>
          {state?.connection === "error" && state.message && (
            <p className="mt-2 font-mono text-xs text-bad/90">{state.message}</p>
          )}
        </>
      }
      action={
        <Button onClick={() => connect()} disabled={connecting}>
          {connecting ? <Loader2 className="animate-spin" /> : <PlugZap />}
          {connecting ? t("conn.connecting") : t("conn.connect")}
        </Button>
      }
    />
  );
}
