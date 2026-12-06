"use client";

import * as React from "react";

// Browser-only values (time, URL hash, localStorage) read via useSyncExternalStore,
// so the statically pre-rendered HTML and the first client render agree.

type Clock = { now: number; listeners: Set<() => void>; timer?: ReturnType<typeof setInterval> };
const clocks = new Map<number, Clock>();

function clock(ms: number): Clock {
  let c = clocks.get(ms);
  if (!c) {
    c = { now: Date.now() / 1000, listeners: new Set() };
    clocks.set(ms, c);
  }
  return c;
}

function subscribeClock(ms: number, cb: () => void): () => void {
  const c = clock(ms);
  c.listeners.add(cb);
  if (!c.timer) {
    c.timer = setInterval(() => {
      c.now = Date.now() / 1000;
      c.listeners.forEach((l) => l());
    }, ms);
  }
  return () => {
    c.listeners.delete(cb);
    if (!c.listeners.size && c.timer) {
      clearInterval(c.timer);
      c.timer = undefined;
    }
  };
}

/** Current time in seconds, re-rendering every `ms` milliseconds (0 before hydration). */
export function useNow(ms = 1000): number {
  const subscribe = React.useCallback((cb: () => void) => subscribeClock(ms, cb), [ms]);
  const get = React.useCallback(() => clock(ms).now, [ms]);
  return React.useSyncExternalStore(subscribe, get, () => 0);
}

const noopSubscribe = () => () => {};

/** False during pre-rendering and hydration, true afterwards. */
export function useMounted(): boolean {
  return React.useSyncExternalStore(noopSubscribe, () => true, () => false);
}

function subscribeHash(cb: () => void) {
  window.addEventListener("hashchange", cb);
  return () => window.removeEventListener("hashchange", cb);
}

export function useHash(): string {
  return React.useSyncExternalStore(
    subscribeHash,
    () => decodeURIComponent(window.location.hash.slice(1)),
    () => "",
  );
}

const storageListeners = new Set<() => void>();

function subscribeStorage(cb: () => void) {
  storageListeners.add(cb);
  window.addEventListener("storage", cb);
  return () => {
    storageListeners.delete(cb);
    window.removeEventListener("storage", cb);
  };
}

/** JSON value in localStorage; returns `fallback` until hydrated or when unset. */
export function useLocalStorage<T>(key: string, fallback: T): [T, (v: T) => void] {
  const raw = React.useSyncExternalStore(subscribeStorage, () => localStorage.getItem(key), () => null);
  const value = React.useMemo<T>(() => {
    if (raw === null) return fallback;
    try {
      return JSON.parse(raw) as T;
    } catch {
      return fallback;
    }
  }, [raw]); // eslint-disable-line react-hooks/exhaustive-deps
  const set = React.useCallback((v: T) => {
    localStorage.setItem(key, JSON.stringify(v));
    storageListeners.forEach((l) => l());
  }, [key]);
  return [value, set];
}
