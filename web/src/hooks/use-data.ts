"use client";

import * as React from "react";
import useSWR from "swr";
import { toast } from "sonner";

import { errorMessage, useObd } from "@/components/obd-provider";
import { api, fetcher } from "@/lib/api";
import type { Scan, SensorMeta } from "@/lib/types";

/** The most recent scan (from the server's history) plus a function to run a new one. */
export function useScan() {
  const { lang, state } = useObd();
  const { data, error, isLoading, mutate } = useSWR<Scan | null>(`/api/scan/latest?lang=${lang}`, fetcher, {
    revalidateOnFocus: false,
  });
  const [scanning, setScanning] = React.useState(false);
  const run = React.useCallback(async () => {
    setScanning(true);
    try {
      const s = await api.post<Scan>(`/api/scan?lang=${lang}`);
      await mutate(s, { revalidate: false });
      return s;
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setScanning(false);
    }
  }, [lang, mutate]);
  const connected = state?.connection === "connected";
  return { scan: data ?? null, error, isLoading, scanning, run, connected, refresh: mutate };
}

/** Sensors this car supports (only once connected). */
export function useSensors() {
  const { state, lang } = useObd();
  const connected = state?.connection === "connected";
  const key = connected ? `/api/sensors?lang=${lang}&c=${state?.connected_at}` : null;
  const { data, error, isLoading } = useSWR<SensorMeta[]>(key, (k: string) => api.get<SensorMeta[]>(k), {
    revalidateOnFocus: false,
    keepPreviousData: true,
  });
  const byName = React.useMemo(() => new Map((data ?? []).map((s) => [s.name, s])), [data]);
  return { sensors: data ?? [], byName, error, isLoading, connected };
}
