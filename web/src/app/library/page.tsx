"use client";

import * as React from "react";
import { useRouter, useSearchParams } from "next/navigation";
import useSWR from "swr";
import { BookOpen, Search } from "lucide-react";

import { Page, PageHeader } from "@/components/app-shell";
import { CodeCard } from "@/components/code-card";
import { useObd } from "@/components/obd-provider";
import { EmptyState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { fetcher } from "@/lib/api";
import type { CodeInfo, LibraryItem } from "@/lib/types";
import { cn } from "@/lib/utils";

const SYSTEMS = [
  { v: "all", label: "All" },
  { v: "P", label: "P · Powertrain" },
  { v: "C", label: "C · Chassis" },
  { v: "B", label: "B · Body" },
  { v: "U", label: "U · Network" },
];
const PAGE = 60;

function useDebounced<T>(value: T, ms = 250): T {
  const [v, setV] = React.useState(value);
  React.useEffect(() => {
    const id = setTimeout(() => setV(value), ms);
    return () => clearTimeout(id);
  }, [value, ms]);
  return v;
}

function Library() {
  const { t, lang } = useObd();
  const router = useRouter();
  const params = useSearchParams();
  const selected = params.get("code")?.toUpperCase() ?? null;
  const [q, setQ] = React.useState(params.get("q") ?? "");
  const [system, setSystem] = React.useState("all");
  const dq = useDebounced(q);
  const queryKey = `${dq}|${system}`;
  const [paging, setPaging] = React.useState({ key: queryKey, limit: PAGE });
  const limit = paging.key === queryKey ? paging.limit : PAGE;

  const { data: total } = useSWR<{ total: number }>(`/api/library?limit=1&lang=${lang}`, fetcher);
  const { data, isLoading } = useSWR<{ total: number; items: LibraryItem[] }>(
    `/api/library?q=${encodeURIComponent(dq)}&system=${system === "all" ? "" : system}&limit=${limit}&lang=${lang}`, fetcher, { keepPreviousData: true });
  const { data: detail } = useSWR<CodeInfo>(selected ? `/api/codes/${selected}?lang=${lang}` : null, fetcher);

  const select = (code: string) => router.replace(`/library/?code=${code}${q ? `&q=${encodeURIComponent(q)}` : ""}`, { scroll: false });

  return (
    <Page>
      <PageHeader title={t("lib.title")} subtitle={t("lib.subtitle", { n: (total?.total ?? 9533).toLocaleString() })} />
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <Search className="absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("lib.search")} className="h-10 pl-9" />
        </div>
        <ToggleGroup type="single" variant="outline" value={system} onValueChange={(v) => v && setSystem(v)} className="flex-wrap">
          {SYSTEMS.map((s) => (
            <ToggleGroupItem key={s.v} value={s.v} className="px-3 text-xs">{s.v === "all" ? t("lib.all") : s.label}</ToggleGroupItem>
          ))}
        </ToggleGroup>
      </div>

      <div className="grid gap-6 lg:grid-cols-[380px_1fr]">
        <div className="flex flex-col gap-2">
          <div className="text-xs text-muted-foreground">{data ? t("lib.results", { n: data.total.toLocaleString() }) : " "}</div>
          <div className="flex max-h-[70vh] flex-col gap-1 overflow-y-auto pr-1">
            {isLoading && !data
              ? Array.from({ length: 8 }, (_, i) => <Skeleton key={i} className="h-11 rounded-lg" />)
              : data?.items.map((it) => (
                <button key={it.code} onClick={() => select(it.code)}
                  className={cn("flex items-center gap-3 rounded-lg border border-transparent px-3 py-2 text-left transition-colors hover:bg-accent/60",
                    selected === it.code && "border-primary/40 bg-accent")}>
                  <span className="w-14 shrink-0 font-mono text-sm font-semibold">{it.code}</span>
                  <span className="line-clamp-2 text-sm text-muted-foreground">{it.title}</span>
                  {it.limp_mode && <span className="ml-auto size-1.5 shrink-0 rounded-full bg-bad" title="Can trigger limp mode" />}
                </button>
              ))}
            {data && data.items.length < data.total && (
              <Button variant="ghost" size="sm" onClick={() => setPaging({ key: queryKey, limit: limit + PAGE })}>{t("common.show_more")}</Button>
            )}
          </div>
        </div>
        <div className="min-w-0">
          {selected && detail ? (
            <CodeCard key={detail.code + lang} info={detail} defaultOpen onRelated={select} />
          ) : selected ? (
            <Skeleton className="h-64 rounded-xl" />
          ) : (
            <EmptyState icon={BookOpen} title={t("lib.pick")} className="h-full" />
          )}
        </div>
      </div>
    </Page>
  );
}

export default function LibraryPage() {
  return (
    <React.Suspense>
      <Library />
    </React.Suspense>
  );
}
