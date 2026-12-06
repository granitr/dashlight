"use client";

import * as React from "react";
import { toast } from "sonner";

import { api, ApiError, wsUrl } from "@/lib/api";
import { translate, type Key } from "@/lib/i18n";
import type { HubState, Lang, Sample, Settings, Units } from "@/lib/types";

const HISTORY_SECONDS = 120;

/** Live readings live outside React state: dozens of updates per second would
 *  otherwise re-render the whole tree. Components subscribe per sensor. */
class LiveStore {
  latest = new Map<string, Sample>();
  history = new Map<string, Sample[]>();
  private listeners = new Map<string, Set<() => void>>();
  private version = new Map<string, number>();

  push(name: string, s: Sample) {
    this.latest.set(name, s);
    const h = this.history.get(name) ?? [];
    h.push(s);
    const cutoff = s.t - HISTORY_SECONDS;
    while (h.length && h[0].t < cutoff) h.shift();
    this.history.set(name, h);
    this.version.set(name, (this.version.get(name) ?? 0) + 1);
    this.listeners.get(name)?.forEach((l) => l());
  }

  subscribe(name: string, l: () => void) {
    const set = this.listeners.get(name) ?? new Set();
    set.add(l);
    this.listeners.set(name, set);
    return () => set.delete(l);
  }

  getVersion(name: string) {
    return this.version.get(name) ?? 0;
  }
}

type ServerStatus = "connecting" | "online" | "offline";

interface ObdContext {
  state: HubState | null;
  server: ServerStatus;
  lang: Lang;
  units: Units;
  t: (key: Key, vars?: Record<string, string | number>) => string;
  store: LiveStore;
  /** Ask the server to poll these sensors while the caller is mounted. */
  watch: (names: string[]) => () => void;
  connect: (port?: string) => Promise<void>;
  disconnect: () => Promise<void>;
  updateSettings: (s: Partial<Settings>) => Promise<void>;
}

const Ctx = React.createContext<ObdContext | null>(null);

export function useObd(): ObdContext {
  const c = React.useContext(Ctx);
  if (!c) throw new Error("useObd outside ObdProvider");
  return c;
}

/** Re-renders only when one of the named sensors gets a new reading. */
export function useLiveVersion(names: string[]): number {
  const { store } = useObd();
  const key = names.join(",");
  const subscribe = React.useCallback(
    (cb: () => void) => {
      const offs = key.split(",").filter(Boolean).map((n) => store.subscribe(n, cb));
      return () => offs.forEach((o) => o());
    },
    [store, key],
  );
  const snap = React.useCallback(
    () => key.split(",").filter(Boolean).reduce((a, n) => a + store.getVersion(n), 0),
    [store, key],
  );
  return React.useSyncExternalStore(subscribe, snap, () => 0);
}

export function errorMessage(e: unknown): string {
  return e instanceof ApiError || e instanceof Error ? e.message : String(e);
}

export function ObdProvider({ children }: { children: React.ReactNode }) {
  const [state, setState] = React.useState<HubState | null>(null);
  const [server, setServer] = React.useState<ServerStatus>("connecting");
  const [store] = React.useState(() => new LiveStore());
  const wsRef = React.useRef<WebSocket | null>(null);
  const watchers = React.useRef(new Map<number, string[]>());
  const nextId = React.useRef(1);

  const sendSubscription = React.useCallback(() => {
    const ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    const names = [...new Set([...watchers.current.values()].flat())];
    ws.send(JSON.stringify({ type: "subscribe", sensors: names }));
  }, []);

  React.useEffect(() => {
    let stopped = false;
    let retry: ReturnType<typeof setTimeout> | undefined;
    let attempt = 0;

    const open = () => {
      const ws = new WebSocket(wsUrl());
      wsRef.current = ws;
      ws.onopen = () => {
        attempt = 0;
        setServer("online");
        sendSubscription();
      };
      ws.onmessage = (ev) => {
        const msg = JSON.parse(ev.data);
        if (msg.type === "state") setState(msg.state);
        else if (msg.type === "sample") {
          store.push(msg.name, { t: msg.t, value: msg.value, unit: msg.unit, text: msg.text });
        }
      };
      ws.onclose = () => {
        if (stopped) return;
        setServer("offline");
        attempt += 1;
        retry = setTimeout(open, Math.min(1000 * attempt, 5000));
      };
    };
    open();
    return () => {
      stopped = true;
      clearTimeout(retry);
      wsRef.current?.close();
    };
  }, [sendSubscription, store]);

  const watch = React.useCallback(
    (names: string[]) => {
      const id = nextId.current++;
      watchers.current.set(id, names);
      sendSubscription();
      return () => {
        watchers.current.delete(id);
        sendSubscription();
      };
    },
    [sendSubscription],
  );

  const lang: Lang = state?.settings.lang ?? "en";
  const units: Units = state?.settings.units ?? "metric";
  const t = React.useCallback(
    (key: Key, vars?: Record<string, string | number>) => translate(lang, key, vars),
    [lang],
  );

  const connect = React.useCallback(async (port?: string) => {
    try {
      await api.post("/api/connect", port ? { port } : {});
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }, []);

  const disconnect = React.useCallback(async () => {
    await api.post("/api/disconnect");
  }, []);

  const updateSettings = React.useCallback(async (s: Partial<Settings>) => {
    try {
      await api.put("/api/settings", s);
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }, []);

  React.useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const value = React.useMemo<ObdContext>(
    () => ({ state, server, lang, units, t, store, watch, connect, disconnect, updateSettings }),
    [state, server, lang, units, t, store, watch, connect, disconnect, updateSettings],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

/** Subscribe to live sensors for the lifetime of the calling component. */
export function useWatch(names: string[]): void {
  const { watch } = useObd();
  const key = names.join(",");
  React.useEffect(() => {
    if (!key) return;
    return watch(key.split(","));
  }, [watch, key]);
}
