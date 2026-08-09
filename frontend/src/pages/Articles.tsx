import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { CheckSquare, Square, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  articlesApi,
  rubricsApi,
  sourcesApi,
  type PipelineStage,
  type Rubric,
} from "@/lib/api";
import { cn, formatDate } from "@/lib/utils";

type StatusGroup = "all" | "review" | "reviewed" | "processing" | "rejected";

const STATUS_GROUPS: { value: StatusGroup; label: string; statuses: string[] }[] = [
  { value: "all", label: "Все", statuses: [] },
  { value: "review", label: "На проверку", statuses: ["labeled"] },
  { value: "reviewed", label: "Проверенные", statuses: ["labeled"] },
  {
    value: "processing",
    label: "В обработке",
    statuses: ["extracted", "filtered", "deduped", "labeling"],
  },
  {
    value: "rejected",
    label: "Не прошли",
    statuses: ["new", "rejected_lang", "rejected_filter", "rejected_human", "duplicate", "failed"],
  },
];

const LIMIT_PRESETS = [50, 100, 200, 500];

const STATUS_LABELS: Record<string, string> = {
  new: "новая",
  extracted: "извлечено",
  filtered: "отфильтровано",
  deduped: "уникальная",
  labeling: "разметка",
  labeled: "размечено",
  failed: "ошибка",
  duplicate: "дубликат",
  rejected_lang: "не рус.",
  rejected_filter: "стоп-слово",
  rejected_human: "отклонено",
};

const REJECTED_STATUS_FILTERS: { key: string | null; label: string }[] = [
  { key: null, label: "все" },
  { key: "rejected_lang", label: STATUS_LABELS.rejected_lang },
  { key: "rejected_filter", label: STATUS_LABELS.rejected_filter },
  { key: "duplicate", label: STATUS_LABELS.duplicate },
  { key: "failed", label: STATUS_LABELS.failed },
  { key: "rejected_human", label: STATUS_LABELS.rejected_human },
];

const REPROCESS_STAGE_LABELS: Record<PipelineStage, string> = {
  extract: "Извлечение",
  filter: "Фильтр",
  embed: "Эмбеддинг",
  dedupe: "Дедуп",
  label: "Разметка",
};

const STATUS_COLORS: Record<string, "default" | "secondary" | "destructive" | "outline"> = {
  labeled: "default",
  new: "secondary",
  extracted: "secondary",
  filtered: "secondary",
  deduped: "secondary",
  labeling: "secondary",
  failed: "destructive",
  duplicate: "outline",
  rejected_lang: "outline",
  rejected_filter: "outline",
  rejected_human: "outline",
};

export function Articles() {
  const qc = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const backTo = useMemo(() => {
    const s = searchParams.toString();
    return s ? `/articles?${s}` : "/articles";
  }, [searchParams]);

  const allowedGroups = useMemo(() => new Set(STATUS_GROUPS.map((g) => g.value)), []);
  const parseIntOrNull = (v: string | null) => {
    if (!v) return null;
    const n = Number(v);
    return Number.isFinite(n) ? n : null;
  };
  const parseIntOr = (v: string | null, fallback: number) => {
    const n = Number(v);
    return Number.isFinite(n) ? n : fallback;
  };
  const parseBool = (v: string | null) => v === "1" || v === "true";

  const [group, setGroup] = useState<StatusGroup>(() => {
    const g = searchParams.get("group");
    return g && allowedGroups.has(g as StatusGroup) ? (g as StatusGroup) : "all";
  });
  const [rubricId, setRubricId] = useState<number | null>(() => parseIntOrNull(searchParams.get("rubricId")));
  const [sourceId, setSourceId] = useState<number | null>(() => parseIntOrNull(searchParams.get("sourceId")));
  const [rejectedStatus, setRejectedStatus] = useState<string | null>(() => searchParams.get("rejected") || null);
  const [query, setQuery] = useState(() => searchParams.get("q") || "");
  const [limit, setLimit] = useState<number>(() => {
    const n = parseIntOr(searchParams.get("limit"), 100);
    return LIMIT_PRESETS.includes(n) ? n : 100;
  });
  const [pageOffset, setPageOffset] = useState<number>(() => Math.max(0, parseIntOr(searchParams.get("offset"), 0)));
  const [unreviewedOnly, setUnreviewedOnly] = useState<boolean>(() => parseBool(searchParams.get("unreviewed")));
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [reprocessStage, setReprocessStage] = useState<PipelineStage>("label");

  useEffect(() => {
    const q = query.trim();
    const t = window.setTimeout(() => {
      const next = new URLSearchParams(searchParams);
      const setOrDelete = (k: string, v: string | null) => {
        if (v == null || v === "") next.delete(k);
        else next.set(k, v);
      };

      setOrDelete("group", group !== "all" ? group : null);
      setOrDelete("rubricId", rubricId != null ? String(rubricId) : null);
      setOrDelete("sourceId", sourceId != null ? String(sourceId) : null);
      setOrDelete("rejected", rejectedStatus);
      setOrDelete("unreviewed", unreviewedOnly ? "1" : null);
      setOrDelete("limit", limit !== 100 ? String(limit) : null);
      setOrDelete("offset", pageOffset > 0 ? String(pageOffset) : null);
      setOrDelete("q", q ? q : null);

      setSearchParams(next, { replace: true });
    }, 200);

    return () => window.clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [group, rubricId, sourceId, rejectedStatus, unreviewedOnly, limit, pageOffset, query]);

  const rubrics = useQuery({ queryKey: ["rubrics"], queryFn: rubricsApi.list });
  const sources = useQuery({ queryKey: ["sources"], queryFn: sourcesApi.list });
  const stats = useQuery({
    queryKey: ["articles", "stats"],
    queryFn: () => articlesApi.stats(),
    refetchInterval: 10000,
  });

  const apiParams = useMemo(() => {
    const p: {
      source_id?: number;
      status_in?: string;
      rubric_id?: number;
      reviewed?: boolean;
      sort?: "published_desc" | "confidence_asc";
      limit: number;
      offset: number;
    } = { limit, offset: pageOffset };
    const sg = STATUS_GROUPS.find((g) => g.value === group);
    if (sg && sg.statuses.length > 0) {
      p.status_in = sg.statuses.join(",");
    }
    if (rubricId != null) {
      p.rubric_id = rubricId;
      p.status_in = "labeled";
    }
    if (group === "rejected" && rejectedStatus) {
      p.status_in = rejectedStatus;
    }
    if (sourceId != null) {
      p.source_id = sourceId;
    }
    if (group === "review") {
      p.reviewed = false;
      p.sort = "confidence_asc";
    } else if (group === "reviewed") {
      p.reviewed = true;
    } else if (unreviewedOnly) {
      p.reviewed = false;
    }
    return p;
  }, [group, rubricId, rejectedStatus, sourceId, limit, pageOffset, unreviewedOnly]);

  const articles = useQuery({
    queryKey: ["articles", apiParams],
    queryFn: () => articlesApi.list(apiParams),
  });

  const invalidateAll = () => {
    qc.invalidateQueries({ queryKey: ["articles"] });
    qc.invalidateQueries({ queryKey: ["articles", "stats"] });
    qc.invalidateQueries({ queryKey: ["articles", "metrics"] });
    qc.invalidateQueries({ queryKey: ["review-queue"] });
  };

  const removeOne = useMutation({
    mutationFn: (id: number) => articlesApi.remove(id),
    onSuccess: () => {
      toast.success("Статья удалена");
      invalidateAll();
    },
    onError: (e: any) => toast.error(e.response?.data?.detail || e.message || "Ошибка"),
  });

  const removeSelected = useMutation({
    mutationFn: () => Promise.all([...selected].map((id) => articlesApi.remove(id))),
    onSuccess: () => {
      toast.success(`Удалено: ${selected.size}`);
      setSelected(new Set());
      invalidateAll();
    },
    onError: (e: any) => toast.error(e.response?.data?.detail || e.message || "Ошибка"),
  });

  const approveBulk = useMutation({
    mutationFn: () =>
      articlesApi.reviewBulk([...selected], { action: "approve", rubric_id: null }),
    onSuccess: (r) => {
      toast.success(`Одобрено: ${r.updated}`);
      setSelected(new Set());
      invalidateAll();
    },
    onError: (e: any) => toast.error(e.response?.data?.detail || e.message || "Ошибка"),
  });

  const rejectBulk = useMutation({
    mutationFn: () => articlesApi.reviewBulk([...selected], { action: "reject" }),
    onSuccess: (r) => {
      toast.success(`Отклонено: ${r.updated}`);
      setSelected(new Set());
      invalidateAll();
    },
    onError: (e: any) => toast.error(e.response?.data?.detail || e.message || "Ошибка"),
  });

  const reprocessBulk = useMutation({
    mutationFn: () => articlesApi.reprocessBulk([...selected], reprocessStage),
    onSuccess: (r) => {
      const skip = r.skipped.length;
      toast.success(
        skip
          ? `В очереди: ${r.dispatched}, пропущено: ${skip} (нет текста / не найдены)`
          : `В очереди: ${r.dispatched}`
      );
      setSelected(new Set());
      invalidateAll();
    },
    onError: (e: any) => {
      const d = e.response?.data?.detail;
      toast.error(typeof d === "string" ? d : e.message || "Ошибка");
    },
  });

  const filtered =
    articles.data?.filter((a) =>
      query ? a.title.toLowerCase().includes(query.toLowerCase()) : true
    ) ?? [];

  const approvePage = useMutation({
    mutationFn: () =>
      articlesApi.reviewBulk(
        filtered.map((a) => a.id),
        { action: "approve", rubric_id: null }
      ),
    onSuccess: (r) => {
      toast.success(`Одобрено: ${r.updated}`);
      setSelected(new Set());
      invalidateAll();
    },
    onError: (e: any) => toast.error(e.response?.data?.detail || e.message || "Ошибка"),
  });

  const allIds = filtered.map((a) => a.id);
  const allSelected = allIds.length > 0 && allIds.every((id) => selected.has(id));
  const someSelected = selected.size > 0;

  function toggleAll() {
    if (allSelected) {
      setSelected(new Set());
    } else {
      setSelected(new Set(allIds));
    }
  }

  function toggleOne(id: number) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  const rubricById = useMemo(() => {
    const m = new Map<number, Rubric>();
    (rubrics.data ?? []).forEach((r) => m.set(r.id, r));
    return m;
  }, [rubrics.data]);

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Документы</h1>
          <p className="text-muted-foreground">RSS, web, API и ручной импорт</p>
        </div>
        <div className="rounded-md border bg-muted/30 px-4 py-2 text-sm">
          <div className="text-xs text-muted-foreground">Осталось проверить</div>
          <div className="text-2xl font-semibold">
            {stats.data?.unreviewed_labeled_count ?? "—"}
          </div>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        {STATUS_GROUPS.map((sg) => (
          <Button
            key={sg.value}
            variant={group === sg.value ? "default" : "outline"}
            size="sm"
            onClick={() => {
              setGroup(sg.value);
              setRubricId(null);
              setRejectedStatus(null);
              setPageOffset(0);
              setSelected(new Set());
            }}
          >
            {sg.label}
            {sg.value === "review" && stats.data?.unreviewed_labeled_count
              ? ` · ${stats.data.unreviewed_labeled_count}`
              : ""}
            {sg.value === "reviewed" && stats.data?.reviewed_labeled_count
              ? ` · ${stats.data.reviewed_labeled_count}`
              : ""}
          </Button>
        ))}
        <label
          className={cn(
            "ml-2 flex items-center gap-2 rounded-md border px-3 py-1.5 text-xs",
            (group === "review" || group === "reviewed") && "opacity-50"
          )}
          title={
            group === "review"
              ? "На вкладке «На проверку» фильтр всегда включён"
              : group === "reviewed"
              ? "На вкладке «Проверенные» показываются только проверенные"
              : "Скрыть уже одобренные/отклонённые"
          }
        >
          <input
            type="checkbox"
            className="h-3.5 w-3.5 accent-primary"
            checked={group === "review" ? true : group === "reviewed" ? false : unreviewedOnly}
            disabled={group === "review" || group === "reviewed"}
            onChange={(e) => {
              setUnreviewedOnly(e.target.checked);
              setPageOffset(0);
              setSelected(new Set());
            }}
          />
          Только непроверенные
        </label>
        <div className="ml-auto flex items-center gap-2 rounded-md border px-3">
          <span className="text-xs text-muted-foreground">на странице</span>
          <select
            className="h-8 bg-transparent text-sm outline-none"
            value={limit}
            onChange={(e) => {
              setLimit(Number(e.target.value));
              setPageOffset(0);
              setSelected(new Set());
            }}
          >
            {LIMIT_PRESETS.map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </select>
        </div>
        <div className="w-64">
          <Input
            placeholder="Поиск по заголовку…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
      </div>

      {/* Source + rubric filters */}
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs text-muted-foreground">Источник:</span>
        <select
          className="h-8 rounded-md border bg-background px-2 text-sm"
          value={sourceId ?? ""}
          onChange={(e) => {
            setSourceId(e.target.value ? Number(e.target.value) : null);
            setPageOffset(0);
            setSelected(new Set());
          }}
        >
          <option value="">все</option>
          {(sources.data ?? []).map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </select>
        {group !== "rejected" ? (
          <>
            <span className="ml-4 text-xs text-muted-foreground">Рубрика:</span>
            <button
              type="button"
              className={cn(
                "rounded-full border px-3 py-1 text-xs transition-colors",
                rubricId === null
                  ? "border-primary bg-primary text-primary-foreground"
                  : "border-border bg-background hover:bg-accent"
              )}
              onClick={() => {
                setRubricId(null);
                setPageOffset(0);
              }}
            >
              все
            </button>
            {(rubrics.data ?? [])
              .filter((r) => r.enabled)
              .map((r) => {
                const active = rubricId === r.id;
                return (
                  <button
                    key={r.id}
                    type="button"
                    className={cn(
                      "flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs transition-colors",
                      active
                        ? "border-primary bg-primary text-primary-foreground"
                        : "border-border bg-background hover:bg-accent"
                    )}
                    onClick={() => {
                      setRubricId(active ? null : r.id);
                      setPageOffset(0);
                    }}
                  >
                    <span
                      className="inline-block h-2 w-2 rounded-full"
                      style={{ background: r.color ?? "#94a3b8" }}
                    />
                    {r.name}
                  </button>
                );
              })}
          </>
        ) : (
          <>
            <span className="ml-4 text-xs text-muted-foreground">Статус:</span>
            {REJECTED_STATUS_FILTERS.map((s) => {
              const active = rejectedStatus === s.key;
              return (
                <button
                  key={String(s.key)}
                  type="button"
                  className={cn(
                    "rounded-full border px-3 py-1 text-xs transition-colors",
                    active || (s.key === null && rejectedStatus === null)
                      ? "border-primary bg-primary text-primary-foreground"
                      : "border-border bg-background hover:bg-accent"
                  )}
                  onClick={() => {
                    setRejectedStatus(s.key);
                    setPageOffset(0);
                    setSelected(new Set());
                  }}
                >
                  {s.label}
                </button>
              );
            })}
          </>
        )}
      </div>

      {/* Page-wide approve (visible when there's anything to approve) */}
      {group === "review" && filtered.length > 0 && !someSelected && (
        <div className="flex items-center justify-between rounded-md border bg-emerald-50 px-4 py-2 text-sm">
          <span>
            На странице <b>{filtered.length}</b> непроверенных статей. Можно одобрить все разом —
            рубрика останется такой, как поставила LLM.
          </span>
          <Button
            size="sm"
            onClick={() => {
              if (
                confirm(
                  `Одобрить все ${filtered.length} статей на этой странице? LLM-рубрики будут зафиксированы.`
                )
              )
                approvePage.mutate();
            }}
            disabled={approvePage.isPending}
          >
            Одобрить страницу
          </Button>
        </div>
      )}

      {/* Bulk action bar */}
      {someSelected && (
        <div className="flex flex-wrap items-center gap-2 rounded-md border bg-muted/40 px-4 py-2 text-sm">
          <span className="font-medium">Выбрано: {selected.size}</span>
          <Button
            size="sm"
            onClick={() => {
              if (confirm(`Одобрить ${selected.size} статей?`)) approveBulk.mutate();
            }}
            disabled={approveBulk.isPending}
          >
            Одобрить
          </Button>
          <Button
            size="sm"
            variant="outline"
            onClick={() => {
              if (confirm(`Отклонить ${selected.size} статей?`)) rejectBulk.mutate();
            }}
            disabled={rejectBulk.isPending}
          >
            Отклонить
          </Button>
          <Button
            size="sm"
            variant="destructive"
            onClick={() => {
              if (confirm(`Удалить ${selected.size} статей?`)) removeSelected.mutate();
            }}
            disabled={removeSelected.isPending}
          >
            <Trash2 className="mr-1.5 h-3.5 w-3.5" />
            Удалить
          </Button>
          <span className="text-muted-foreground">|</span>
          <span className="text-xs text-muted-foreground">Переобработка с</span>
          <select
            className="h-8 rounded-md border bg-background px-2 text-xs"
            value={reprocessStage}
            onChange={(e) => setReprocessStage(e.target.value as PipelineStage)}
          >
            {(Object.keys(REPROCESS_STAGE_LABELS) as PipelineStage[]).map((s) => (
              <option key={s} value={s}>
                {REPROCESS_STAGE_LABELS[s]}
              </option>
            ))}
          </select>
          <Button
            size="sm"
            variant="outline"
            disabled={reprocessBulk.isPending}
            onClick={() => {
              if (
                confirm(
                  `Поставить в очередь ${selected.size} статей с этапа «${REPROCESS_STAGE_LABELS[reprocessStage]}»?`
                )
              ) {
                reprocessBulk.mutate();
              }
            }}
          >
            В очередь
          </Button>
        </div>
      )}

      {/* Table */}
      <div className="rounded-lg border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-10">
                <button type="button" onClick={toggleAll} className="flex items-center">
                  {allSelected ? (
                    <CheckSquare className="h-4 w-4 text-primary" />
                  ) : (
                    <Square className="h-4 w-4 text-muted-foreground" />
                  )}
                </button>
              </TableHead>
              <TableHead>Заголовок</TableHead>
              <TableHead>Статус</TableHead>
              <TableHead>Рубрика</TableHead>
              <TableHead>Проверено</TableHead>
              <TableHead>Опубликовано</TableHead>
              <TableHead className="text-right">Удалить</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {filtered.map((a) => {
              const rid = a.human_rubric_id ?? a.llm_rubric_id ?? null;
              const r = rid != null ? rubricById.get(rid) : undefined;
              const isSelected = selected.has(a.id);
              return (
                <TableRow key={a.id} className={isSelected ? "bg-muted/30" : undefined}>
                  <TableCell>
                    <button type="button" onClick={() => toggleOne(a.id)}>
                      {isSelected ? (
                        <CheckSquare className="h-4 w-4 text-primary" />
                      ) : (
                        <Square className="h-4 w-4 text-muted-foreground" />
                      )}
                    </button>
                  </TableCell>
                  <TableCell className="font-medium">
                    <Link to={`/articles/${a.id}`} state={{ from: backTo }} className="hover:underline">
                      {a.title}
                    </Link>
                  </TableCell>
                  <TableCell>
                    <Badge variant={STATUS_COLORS[a.status] ?? "outline"}>
                      {STATUS_LABELS[a.status] ?? a.status}
                    </Badge>
                  </TableCell>
                  <TableCell>
                    {r ? (
                      <span className="inline-flex items-center gap-1.5 text-xs">
                        <span
                          className="inline-block h-2 w-2 rounded-full"
                          style={{ background: r.color ?? "#94a3b8" }}
                        />
                        {r.name}
                      </span>
                    ) : (
                      <span className="text-xs text-muted-foreground">—</span>
                    )}
                  </TableCell>
                  <TableCell>
                    {a.reviewed_by_human ? (
                      <Badge variant="secondary">да</Badge>
                    ) : (
                      <span className="text-xs text-muted-foreground">—</span>
                    )}
                  </TableCell>
                  <TableCell className="text-xs">{formatDate(a.published_at)}</TableCell>
                  <TableCell className="text-right">
                    <Button
                      size="icon"
                      variant="ghost"
                      onClick={() => {
                        if (confirm(`Удалить статью #${a.id}?`)) removeOne.mutate(a.id);
                      }}
                      disabled={removeOne.isPending}
                      title="Удалить"
                    >
                      <Trash2 className="h-4 w-4 text-destructive" />
                    </Button>
                  </TableCell>
                </TableRow>
              );
            })}
            {filtered.length === 0 && (
              <TableRow>
                <TableCell colSpan={7} className="text-center text-muted-foreground">
                  {articles.isLoading ? "Загрузка…" : "Статей пока нет"}
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </div>

      {/* Pagination */}
      <div className="flex items-center justify-between text-sm">
        <div className="text-muted-foreground">
          {articles.data && articles.data.length > 0
            ? `Показано ${pageOffset + 1}–${pageOffset + articles.data.length}`
            : "—"}
        </div>
        <div className="flex items-center gap-2">
          <Button
            size="sm"
            variant="outline"
            onClick={() => {
              setPageOffset(Math.max(0, pageOffset - limit));
              setSelected(new Set());
            }}
            disabled={pageOffset === 0 || articles.isFetching}
          >
            ← Назад
          </Button>
          <Button
            size="sm"
            variant="outline"
            onClick={() => {
              setPageOffset(pageOffset + limit);
              setSelected(new Set());
            }}
            disabled={!articles.data || articles.data.length < limit || articles.isFetching}
          >
            Вперёд →
          </Button>
        </div>
      </div>
    </div>
  );
}
