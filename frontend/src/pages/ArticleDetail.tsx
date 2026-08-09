import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, ExternalLink, Keyboard, Trash2, Wand2 } from "lucide-react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { ArticleRubricList, RubricMultiSelect } from "@/components/RubricChips";
import { articlesApi, type Article, type ArticleDetail, type ArticleRubric, rubricsApi } from "@/lib/api";
import { cn, formatDate } from "@/lib/utils";

const ENTITY_TYPES = [
  "PER",
  "ORG",
  "LOC",
  "EVENT",
  "PRODUCT",
  "DATE",
  "MONEY",
  "QUANTITY",
  "OTHER",
] as const;

const STATUS_LABELS: Record<string, string> = {
  new: "новая",
  extracted: "извлечено",
  filtered: "отфильтровано",
  deduped: "уникальная",
  labeling: "разметка…",
  labeled: "размечено",
  failed: "ошибка",
  duplicate: "дубликат",
  rejected_lang: "не рус.",
  rejected_filter: "стоп-слово",
  rejected_human: "отклонено",
};

const PIPELINE_POLL_STATUSES = new Set([
  "new",
  "extracted",
  "filtered",
  "deduped",
  "labeling",
]);

type EntitySpan = {
  text: string;
  type: string;
  start: number;
  end: number;
};
type ResolvedEntitySpan = EntitySpan & { resolvedStart: number; resolvedEnd: number };

function pickEntitiesPayload(
  a: { human_entities?: any; llm_entities?: any; reviewed_by_human?: boolean } | undefined
): any {
  if (!a) return { entities: [] };
  const h = a.human_entities;
  const l = a.llm_entities;
  const getList = (x: unknown): unknown[] | null =>
    x && typeof x === "object" && Array.isArray((x as { entities?: unknown }).entities)
      ? ((x as { entities: unknown[] }).entities as unknown[])
      : null;

  if (
    a.reviewed_by_human &&
    h != null &&
    typeof h === "object" &&
    Array.isArray((h as { entities?: unknown }).entities)
  ) {
    return h;
  }

  const hList = getList(h);
  const lList = getList(l);
  if (hList && hList.length > 0) return h;
  if (lList && lList.length > 0) return l;
  if (hList) return h;
  return l ?? h ?? { entities: [] };
}

function normalizeEntities(input: any): EntitySpan[] {
  const list = input?.entities;
  if (!Array.isArray(list)) return [];
  return list
    .map((item: any) => ({
      text: String(item?.text ?? ""),
      type: String(item?.type ?? "").toUpperCase(),
      start: item?.start != null ? Number(item.start) : NaN,
      end: item?.end != null ? Number(item.end) : NaN,
    }))
    .filter((e) => e.text.length > 0)
    .sort((a, b) => {
      const aOk = Number.isInteger(a.start);
      const bOk = Number.isInteger(b.start);
      if (aOk && bOk) return a.start - b.start;
      return 0;
    });
}

function resolveEntitiesForText(text: string, entities: EntitySpan[]): ResolvedEntitySpan[] {
  const candidates: ResolvedEntitySpan[] = [];

  for (const entity of entities) {
    if (!entity.text) continue;

    let resolvedStart = -1;
    let resolvedEnd = -1;

    if (Number.isInteger(entity.start) && Number.isInteger(entity.end) && entity.end > entity.start) {
      const s = Math.max(0, entity.start);
      const e = Math.min(text.length, entity.end);
      if (text.slice(s, e) === entity.text) {
        resolvedStart = s;
        resolvedEnd = e;
      }
    }

    if (resolvedStart < 0) {
      const needles = [entity.text, entity.text.trim()].filter((s, i, arr) => s.length > 0 && arr.indexOf(s) === i);
      for (const needle of needles) {
        const hit = text.indexOf(needle);
        if (hit >= 0) {
          resolvedStart = hit;
          resolvedEnd = hit + needle.length;
          break;
        }
      }
    }

    if (resolvedStart < 0 || resolvedEnd <= resolvedStart) continue;
    candidates.push({ ...entity, resolvedStart, resolvedEnd });
  }

  candidates.sort((a, b) => a.resolvedStart - b.resolvedStart);
  const resolved: ResolvedEntitySpan[] = [];
  let cursor = 0;
  for (const c of candidates) {
    if (c.resolvedStart >= cursor) {
      resolved.push(c);
      cursor = c.resolvedEnd;
    }
  }
  return resolved;
}

function renderHighlightedText(text: string, entities: ResolvedEntitySpan[]) {
  const chunks: JSX.Element[] = [];
  let cursor = 0;
  let idx = 0;

  for (const entity of entities) {
    const start = entity.resolvedStart;
    const end = entity.resolvedEnd;
    if (start > cursor) {
      chunks.push(<span key={`text-${idx++}`}>{text.slice(cursor, start)}</span>);
    }
    chunks.push(
      <mark
        key={`ent-${idx++}`}
        className="rounded bg-amber-200/60 px-0.5 text-foreground"
        title={`${entity.type}: ${entity.text}`}
      >
        {text.slice(start, end)}
      </mark>
    );
    cursor = end;
  }
  if (cursor < text.length) {
    chunks.push(<span key={`tail-${idx++}`}>{text.slice(cursor)}</span>);
  }
  return chunks;
}

export function ArticleDetail() {
  const { id } = useParams<{ id: string }>();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();
  const articleId = id ? Number(id) : null;

  const backTo = (location.state as any)?.from as string | undefined;

  const [selectedRubricIds, setSelectedRubricIds] = useState<Set<number>>(new Set());
  const [entitiesText, setEntitiesText] = useState('{"entities":[]}');
  const [newEntityType, setNewEntityType] = useState<string>("ORG");
  const [showHelp, setShowHelp] = useState(false);
  const [popover, setPopover] = useState<{ x: number; y: number; placement: "top" | "bottom"; start: number; end: number; text: string } | null>(null);
  const [showSimilar, setShowSimilar] = useState<boolean>(false);
  const articleTextRef = useRef<HTMLElement | null>(null);
  const advanceAfterReviewRef = useRef<number | null | undefined>(undefined);

  const article = useQuery({
    queryKey: ["article", id],
    queryFn: () => articlesApi.get(articleId as number),
    enabled: articleId != null && Number.isFinite(articleId),
    refetchInterval: (query) => {
      const s = query.state.data?.status;
      return s && PIPELINE_POLL_STATUSES.has(s) ? 2500 : false;
    },
  });
  const rubrics = useQuery({ queryKey: ["rubrics"], queryFn: rubricsApi.list });

  const similar = useQuery({
    queryKey: ["article", id, "similar"],
    queryFn: () => articlesApi.similar(articleId as number, { limit: 10, min_similarity: 0.4 }),
    enabled: showSimilar && articleId != null && Number.isFinite(articleId) && Boolean(article.data),
  });

  // Review queue — used for J/K navigation
  const queue = useQuery({
    queryKey: ["review-queue"],
    queryFn: () =>
      articlesApi.list({
        status: "labeled",
        reviewed: false,
        sort: "confidence_asc",
        limit: 200,
      }),
    staleTime: 30_000,
  });
  const queueIds = useMemo(() => (queue.data ?? []).map((a) => a.id), [queue.data]);
  const queueIndex = useMemo(
    () => (articleId != null ? queueIds.indexOf(articleId) : -1),
    [queueIds, articleId]
  );
  const nextId = queueIndex >= 0 && queueIndex < queueIds.length - 1 ? queueIds[queueIndex + 1] : null;
  const prevId = queueIndex > 0 ? queueIds[queueIndex - 1] : null;

  const firstInQueueId = queueIds[0] ?? null;

  const invalidateReviewCaches = useCallback(() => {
    qc.invalidateQueries({ queryKey: ["article", id] });
    qc.invalidateQueries({ queryKey: ["articles"] });
    qc.invalidateQueries({ queryKey: ["articles", "stats"] });
    qc.invalidateQueries({ queryKey: ["articles", "metrics"] });
    qc.invalidateQueries({ queryKey: ["review-queue"] });
  }, [qc, id]);

  const afterReviewSuccess = useCallback(() => {
    toast.success("Сохранено");
    if (articleId != null) {
      qc.setQueryData<Article[]>(["review-queue"], (old) =>
        old ? old.filter((a) => a.id !== articleId) : old
      );
    }
    invalidateReviewCaches();

    const target = advanceAfterReviewRef.current;
    advanceAfterReviewRef.current = undefined;
    if (target != null) {
      navigate(`/articles/${target}`, { state: location.state, replace: true });
    } else if (backTo) {
      navigate(backTo);
    } else if (queueIndex >= 0) {
      navigate("/review");
    }
  }, [articleId, backTo, invalidateReviewCaches, location.state, navigate, qc, queueIndex]);

  const llmRubrics: ArticleRubric[] = useMemo(
    () => (article.data?.rubrics ?? []).filter((r) => r.source === "llm"),
    [article.data?.rubrics],
  );

  const retrievalCandidates: ArticleRubric[] = useMemo(
    () => (article.data?.rubrics ?? []).filter((r) => r.source === "retrieval_candidate"),
    [article.data?.rubrics],
  );

  const review = useMutation({
    mutationFn: async (payload: {
      action: "approve" | "reject";
      rubric_ids?: number[];
      rubric_id?: number | null;
      entities?: any;
    }) => {
      if (articleId == null || !Number.isFinite(articleId)) throw new Error("Invalid article id");
      if (payload.action === "approve" && payload.rubric_ids !== undefined) {
        await articlesApi.setRubrics(articleId, payload.rubric_ids);
      }
      return articlesApi.review(articleId, {
        action: payload.action,
        rubric_id: payload.rubric_id ?? null,
        entities: payload.entities,
      });
    },
    onSuccess: afterReviewSuccess,
    onError: (e: any) => {
      advanceAfterReviewRef.current = undefined;
      toast.error(e.response?.data?.detail || e.message || "Ошибка");
    },
  });

  const relabel = useMutation({
    mutationFn: async () => {
      if (articleId == null || !Number.isFinite(articleId)) throw new Error("Invalid article id");
      return articlesApi.reprocessOne(articleId, "label");
    },
    onSuccess: (data) => {
      toast.success("Переразметка поставлена в очередь");
      qc.setQueryData(["article", id], (prev: ArticleDetail | undefined) =>
        prev
          ? {
              ...prev,
              status: data.status ?? "labeling",
              llm_rubric_id: null,
              llm_entities: null,
              rubrics: (prev.rubrics ?? []).filter((r: ArticleRubric) => r.source === "human"),
            }
          : prev
      );
      qc.invalidateQueries({ queryKey: ["article", id] });
      qc.invalidateQueries({ queryKey: ["articles"] });
    },
    onError: (e: any) => {
      const d = e.response?.data?.detail;
      toast.error(typeof d === "string" ? d : e.message || "Ошибка");
    },
  });

  const removeArticle = useMutation({
    mutationFn: async () => {
      if (articleId == null || !Number.isFinite(articleId)) throw new Error("Invalid article id");
      return articlesApi.remove(articleId);
    },
    onSuccess: () => {
      toast.success("Статья удалена");
      qc.invalidateQueries({ queryKey: ["articles"] });
      qc.invalidateQueries({ queryKey: ["articles", "stats"] });
      qc.invalidateQueries({ queryKey: ["articles", "metrics"] });
      qc.invalidateQueries({ queryKey: ["review-queue"] });
      const target = nextId ?? prevId;
      if (target != null) {
        navigate(`/articles/${target}`, { state: location.state });
      } else if (backTo) {
        navigate(backTo);
      } else {
        navigate("/articles");
      }
    },
    onError: (e: any) => toast.error(e.response?.data?.detail || e.message || "Ошибка"),
  });

  // Only reset form state when navigating to a different article, not on every re-render.
  useEffect(() => {
    const a = article.data;
    if (!a) return;
    const rubricList = a.rubrics ?? [];
    const humanIds = rubricList.filter((r) => r.source === "human").map((r) => r.rubric_id);
    const llmIds = rubricList.filter((r) => r.source === "llm").map((r) => r.rubric_id);
    const initialSet = new Set(humanIds.length > 0 ? humanIds : llmIds);
    // Fallback на single-label поле, если массив rubrics ещё не пришёл (старые статьи).
    if (initialSet.size === 0) {
      const fallback = a.human_rubric_id ?? a.llm_rubric_id ?? null;
      if (fallback != null) initialSet.add(fallback);
    }
    setSelectedRubricIds(initialSet);
    setEntitiesText(JSON.stringify(pickEntitiesPayload(a), null, 2));
  }, [article.data?.id]);

  const addEntityFromSelection = useCallback(
    (type: string) => {
      const container = articleTextRef.current;
      const sel = window.getSelection();
      if (!container || !sel || sel.rangeCount === 0) {
        toast.error("Сначала выдели фрагмент текста");
        return;
      }
      const range = sel.getRangeAt(0);
      if (!container.contains(range.commonAncestorContainer)) {
        toast.error("Выделение должно быть внутри текста статьи");
        return;
      }

      const preStart = range.cloneRange();
      preStart.selectNodeContents(container);
      preStart.setEnd(range.startContainer, range.startOffset);
      const start = preStart.toString().length;

      const preEnd = range.cloneRange();
      preEnd.selectNodeContents(container);
      preEnd.setEnd(range.endContainer, range.endOffset);
      const end = preEnd.toString().length;

      const text = sel.toString().trim();
      if (!text || end <= start) {
        toast.error("Некорректное выделение");
        return;
      }

      let parsed: { entities: EntitySpan[] } = { entities: [] };
      try {
        parsed = entitiesText.trim() ? JSON.parse(entitiesText) : { entities: [] };
      } catch {
        toast.error("Сначала исправь JSON в Сущностях");
        return;
      }

      const next = {
        entities: [
          ...(Array.isArray(parsed.entities) ? parsed.entities : []),
          { text, type, start, end },
        ],
      };
      setEntitiesText(JSON.stringify(next, null, 2));
      sel.removeAllRanges();
      setPopover(null);
      toast.success(`+ ${type}: ${text.length > 30 ? text.slice(0, 30) + "…" : text}`);
    },
    [entitiesText]
  );

  useEffect(() => {
    const handler = () => {
      const container = articleTextRef.current;
      const sel = window.getSelection();
      if (!container || !sel || sel.rangeCount === 0 || sel.isCollapsed) {
        setPopover(null);
        return;
      }
      const range = sel.getRangeAt(0);
      if (!container.contains(range.commonAncestorContainer)) {
        setPopover(null);
        return;
      }
      const text = sel.toString().trim();
      if (!text) {
        setPopover(null);
        return;
      }
      const rect = range.getBoundingClientRect();
      const preStart = range.cloneRange();
      preStart.selectNodeContents(container);
      preStart.setEnd(range.startContainer, range.startOffset);
      const start = preStart.toString().length;
      const preEnd = range.cloneRange();
      preEnd.selectNodeContents(container);
      preEnd.setEnd(range.endContainer, range.endOffset);
      const end = preEnd.toString().length;
      if (end <= start) {
        setPopover(null);
        return;
      }

      const POPOVER_H = 44;
      const MARGIN = 8;
      const placeAbove = rect.top >= POPOVER_H + MARGIN;
      const y = placeAbove ? rect.top - MARGIN : rect.bottom + MARGIN;
      // Clamp x so the popover doesn't slip off-screen on either side.
      const cx = rect.left + rect.width / 2;
      const x = Math.min(window.innerWidth - 16, Math.max(16, cx));

      setPopover({
        x,
        y,
        placement: placeAbove ? "top" : "bottom",
        start,
        end,
        text,
      });
    };
    document.addEventListener("mouseup", handler);
    document.addEventListener("keyup", handler);
    return () => {
      document.removeEventListener("mouseup", handler);
      document.removeEventListener("keyup", handler);
    };
  }, []);

  const a = article.data;
  const activeText = a?.content_clean ?? a?.content_raw ?? "";
  const selectedEntities = useMemo(() => {
    try {
      return normalizeEntities(entitiesText.trim() ? JSON.parse(entitiesText) : { entities: [] });
    } catch {
      return normalizeEntities(pickEntitiesPayload(a));
    }
  }, [entitiesText, a?.human_entities, a?.llm_entities, a?.reviewed_by_human]);
  const resolvedEntities = useMemo(
    () => resolveEntitiesForText(activeText, selectedEntities),
    [activeText, selectedEntities]
  );
  const highlighted = useMemo(
    () => renderHighlightedText(activeText || "Содержимое не извлечено", resolvedEntities),
    [activeText, resolvedEntities]
  );

  const submitApprove = useCallback(() => {
    let entities: any = null;
    try {
      entities = entitiesText.trim() ? JSON.parse(entitiesText) : null;
      const allowed = new Set(ENTITY_TYPES as readonly string[]);
      const list = entities?.entities;
      if (Array.isArray(list)) {
        for (const e of list) {
          const t = String(e?.type ?? "").toUpperCase();
          if (!allowed.has(t)) {
            toast.error(`Тип сущности "${t}" не поддерживается`);
            return;
          }
          const start = Number(e?.start);
          const end = Number(e?.end);
          if (!Number.isInteger(start) || !Number.isInteger(end) || end <= start) {
            toast.error(`У сущности "${e?.text ?? "entity"}" некорректные позиции`);
            return;
          }
          e.type = t;
          e.start = start;
          e.end = end;
        }
      }
    } catch {
      toast.error("Сущности: некорректный JSON");
      return;
    }
    advanceAfterReviewRef.current =
      queueIndex >= 0 && queueIndex < queueIds.length - 1 ? queueIds[queueIndex + 1] : null;
    const rubricIdsArray = Array.from(selectedRubricIds);
    const primary = rubricIdsArray[0] ?? null;
    review.mutate({
      action: "approve",
      rubric_ids: rubricIdsArray,
      rubric_id: primary,
      entities,
    });
  }, [entitiesText, queueIds, queueIndex, selectedRubricIds, review]);

  const submitReject = useCallback(() => {
    advanceAfterReviewRef.current =
      queueIndex >= 0 && queueIndex < queueIds.length - 1 ? queueIds[queueIndex + 1] : null;
    review.mutate({ action: "reject" });
  }, [queueIds, queueIndex, review]);

  const submitDelete = useCallback(() => {
    if (articleId == null || !Number.isFinite(articleId)) return;
    if (!confirm(`Удалить статью #${articleId}?`)) return;
    removeArticle.mutate();
  }, [articleId, removeArticle]);

  useEffect(() => {
    const isTypingTarget = (el: EventTarget | null) => {
      if (!(el instanceof HTMLElement)) return false;
      const tag = el.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return true;
      if (el.isContentEditable) return true;
      return false;
    };

    const onKey = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      if (isTypingTarget(e.target)) return;

      const sortedRubrics = (rubrics.data ?? [])
        .slice()
        .sort((x, y) => x.sort_order - y.sort_order || x.id - y.id);

      if (/^[1-9]$/.test(e.key)) {
        const idx = parseInt(e.key, 10) - 1;
        if (idx < sortedRubrics.length) {
          const target = sortedRubrics[idx];
          setSelectedRubricIds((prev) => {
            const next = new Set(prev);
            if (next.has(target.id)) {
              next.delete(target.id);
              toast.success(`− ${target.name}`);
            } else {
              next.add(target.id);
              toast.success(`+ ${target.name}`);
            }
            return next;
          });
          e.preventDefault();
        }
        return;
      }

      switch (e.key) {
        case "Enter":
          submitApprove();
          e.preventDefault();
          break;
        case "r":
        case "R":
        case "к":
        case "К":
          submitReject();
          e.preventDefault();
          break;
        case "d":
        case "D":
        case "в":
        case "В": {
          const target =
            nextId ??
            (queueIndex < 0 && firstInQueueId != null && firstInQueueId !== articleId
              ? firstInQueueId
              : null);
          if (target != null) {
            navigate(`/articles/${target}`, { state: location.state });
            e.preventDefault();
          } else {
            toast.info("В очереди ревью больше нет следующих статей");
          }
          break;
        }
        case "a":
        case "A":
        case "Ф":
        case "ф":
          if (prevId != null) {
            navigate(`/articles/${prevId}`);
            e.preventDefault();
          } else {
            toast.info("Это первая статья в очереди");
          }
          break;
        case "?":
          setShowHelp((v) => !v);
          e.preventDefault();
          break;
        case "Delete":
          submitDelete();
          e.preventDefault();
          break;
        default:
          break;
      }
    };

    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [
    articleId,
    firstInQueueId,
    location.state,
    nextId,
    prevId,
    queueIndex,
    rubrics.data,
    submitApprove,
    submitReject,
    submitDelete,
    navigate,
  ]);

  if (article.isLoading) return <div className="text-muted-foreground">Загрузка…</div>;
  if (article.error || !article.data)
    return <div className="text-destructive">Не найдено</div>;
  const aSafe = article.data;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-2">
        <Button
          variant="ghost"
          size="sm"
          onClick={() => {
            if (backTo) {
              navigate(backTo);
            } else if (window.history.length > 1) {
              navigate(-1);
            } else {
              navigate("/articles");
            }
          }}
        >
          <ArrowLeft className="mr-2 h-4 w-4" />
          Назад
        </Button>
        <div className="flex items-center gap-2">
          {queueIndex >= 0 && (
            <span className="text-xs text-muted-foreground">
              Очередь ревью: {queueIndex + 1}/{queueIds.length}
            </span>
          )}
          <Button
            variant="outline"
            size="sm"
            disabled={prevId == null}
            onClick={() => prevId != null && navigate(`/articles/${prevId}`)}
            title="A — предыдущая"
          >
            ← A
          </Button>
          <Button
            variant="outline"
            size="sm"
            disabled={
              nextId == null &&
              !(queueIndex < 0 && firstInQueueId != null && firstInQueueId !== articleId)
            }
            onClick={() => {
              const target =
                nextId ??
                (firstInQueueId != null && firstInQueueId !== articleId ? firstInQueueId : null);
              if (target != null) navigate(`/articles/${target}`, { state: location.state });
            }}
            title="D — следующая в очереди"
          >
            D →
          </Button>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => setShowHelp((v) => !v)}
            title="Помощь (?)"
          >
            <Keyboard className="h-4 w-4" />
          </Button>
          {aSafe.url && (
            <Button variant="outline" size="sm" asChild>
              <a href={aSafe.url} target="_blank" rel="noreferrer">
                Оригинал
                <ExternalLink className="ml-2 h-4 w-4" />
              </a>
            </Button>
          )}
          <Button
            variant="outline"
            size="sm"
            disabled={relabel.isPending}
            onClick={() => relabel.mutate()}
            title="Запустить заново только этап разметки (LLM)"
          >
            <Wand2 className="mr-2 h-4 w-4" />
            Переразметить
          </Button>
          <Button
            variant="destructive"
            size="sm"
            disabled={removeArticle.isPending}
            onClick={submitDelete}
            title="Delete — удалить статью"
          >
            <Trash2 className="mr-2 h-4 w-4" />
            Удалить
          </Button>
        </div>
      </div>

      {showHelp && (
        <div className="rounded-md border bg-muted/40 p-3 text-sm">
          <div className="mb-2 font-medium">Клавиши</div>
          <ul className="grid grid-cols-1 gap-1 sm:grid-cols-2">
            <li><kbd className="rounded border bg-background px-1.5">1</kbd>–<kbd className="rounded border bg-background px-1.5">9</kbd> — переключить рубрику (multi-label)</li>
            <li><kbd className="rounded border bg-background px-1.5">Enter</kbd> — одобрить и открыть следующую в очереди</li>
            <li><kbd className="rounded border bg-background px-1.5">R</kbd> — отклонить</li>
            <li><kbd className="rounded border bg-background px-1.5">D</kbd> / <kbd className="rounded border bg-background px-1.5">A</kbd> — следующая / предыдущая в очереди</li>
            <li><kbd className="rounded border bg-background px-1.5">Delete</kbd> — удалить статью (с подтверждением)</li>
            <li><kbd className="rounded border bg-background px-1.5">?</kbd> — показать/скрыть подсказку</li>
            <li>Выдели текст → выбери тип во всплывающей панели</li>
          </ul>
        </div>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="text-2xl">{aSafe.title}</CardTitle>
          <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
            <Badge variant="outline">{STATUS_LABELS[aSafe.status] ?? aSafe.status}</Badge>
            <span>·</span>
            <span>{formatDate(aSafe.published_at)}</span>
            {aSafe.language && (
              <>
                <span>·</span>
                <span>{aSafe.language}</span>
              </>
            )}
            {aSafe.reviewed_by_human && (
              <>
                <span>·</span>
                <Badge variant="secondary">проверено</Badge>
              </>
            )}
          </div>
        </CardHeader>
        <CardContent>
          <div className="mb-6 grid gap-4 rounded-md border p-4">
            <div className="text-sm font-medium">Разметка</div>

            <div className="grid gap-1.5">
              <Label className="text-xs text-muted-foreground">LLM предложила</Label>
              {llmRubrics.length > 0 ? (
                <ArticleRubricList rubrics={llmRubrics} showCandidates={false} />
              ) : (
                <div className="text-xs text-muted-foreground">
                  {aSafe.llm_rubric_id != null
                    ? `Старый формат: #${aSafe.llm_rubric_id} (${aSafe.llm_confidence?.toFixed(2) ?? "—"})`
                    : "—"}
                </div>
              )}
            </div>

            <div className="grid gap-2">
              <Label>Ваши метки (multi-label)</Label>
              <RubricMultiSelect
                allRubrics={rubrics.data ?? []}
                selectedIds={selectedRubricIds}
                onToggle={(rid) =>
                  setSelectedRubricIds((prev) => {
                    const next = new Set(prev);
                    if (next.has(rid)) next.delete(rid);
                    else next.add(rid);
                    return next;
                  })
                }
                onClear={() => setSelectedRubricIds(new Set())}
              />
            </div>

            {retrievalCandidates.length > 0 && (
              <details className="text-xs">
                <summary className="cursor-pointer text-muted-foreground hover:text-foreground">
                  Кандидаты retrieval ({retrievalCandidates.length}) — отвергнуты LLM
                </summary>
                <div className="mt-2">
                  <ArticleRubricList rubrics={retrievalCandidates} />
                </div>
              </details>
            )}
            <div className="grid gap-2">
              <Label>Сущности (JSON)</Label>
              <Textarea
                value={entitiesText}
                onChange={(e) => setEntitiesText(e.target.value)}
                rows={8}
              />
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Label className="mr-1">Тип по умолчанию</Label>
              <select
                className="h-9 rounded-md border bg-background px-3 text-sm"
                value={newEntityType}
                onChange={(e) => setNewEntityType(e.target.value)}
                title="Тип, который будет применён по Enter после выделения"
              >
                {ENTITY_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => {
                  try {
                    const parsed = entitiesText.trim() ? JSON.parse(entitiesText) : { entities: [] };
                    const list = Array.isArray(parsed.entities) ? parsed.entities : [];
                    if (list.length === 0) return;
                    list.pop();
                    setEntitiesText(JSON.stringify({ entities: list }, null, 2));
                  } catch {
                    toast.error("Сущности: некорректный JSON");
                  }
                }}
              >
                Удалить последнюю
              </Button>
              <span className="text-xs text-muted-foreground">
                Выдели текст → выбери тип во всплывающей панели
              </span>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button onClick={submitApprove} disabled={review.isPending} title="Enter — следующая в очереди">
                Одобрить (Enter)
              </Button>
              <Button
                variant="destructive"
                onClick={submitReject}
                disabled={review.isPending}
                title="R"
              >
                Отклонить (R)
              </Button>
              <Button
                variant="outline"
                className="text-destructive hover:bg-destructive/10"
                onClick={submitDelete}
                disabled={removeArticle.isPending}
                title="Delete"
              >
                <Trash2 className="mr-2 h-4 w-4" />
                Удалить (Delete)
              </Button>
            </div>
          </div>

          {aSafe.error_message && (
            <div className="mb-4 rounded-md border border-destructive/30 bg-destructive/10 p-3 text-sm text-destructive">
              {aSafe.error_message}
            </div>
          )}

          <div className="mb-6 rounded-md border border-dashed bg-muted/20 p-4">
            <div className="flex items-center justify-between gap-2">
              <div className="text-sm font-medium">Похожие статьи</div>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setShowSimilar((v) => !v)}
              >
                {showSimilar ? "Скрыть" : "Показать"}
              </Button>
            </div>
            <p className="mt-1 text-xs text-muted-foreground">
              По эмбеддингу полного текста — для быстрой проверки на дубликаты и соседей по теме.
            </p>

            {showSimilar && (
              <>
                {similar.isLoading && <div className="mt-2 text-xs text-muted-foreground">Загрузка…</div>}
                {similar.isError && (
                  <div className="mt-2 text-xs text-destructive">Не удалось загрузить похожие</div>
                )}
                {similar.isSuccess && similar.data.length === 0 && (
                  <div className="mt-2 text-xs text-muted-foreground">
                    Нет соседей выше порога схожести или у статьи ещё нет вектора (дождитесь этапа эмбеддинга).
                  </div>
                )}
                <ul className="mt-2 space-y-2">
                  {similar.data?.map((h) => (
                    <li key={h.id} className="flex flex-wrap items-baseline gap-x-2 text-sm">
                      <Link to={`/articles/${h.id}`} className="font-medium hover:underline">
                        {h.title}
                      </Link>
                      <span className="text-xs text-muted-foreground">
                        {(h.similarity * 100).toFixed(1)}% · {h.status}
                      </span>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </div>

          <div className="mb-3 text-sm font-medium">Полный текст</div>
          <article ref={articleTextRef} className="max-w-none whitespace-pre-wrap text-sm leading-relaxed">
            {highlighted}
          </article>
          <div className="mt-2 text-xs text-muted-foreground">
            Сущностей подсвечено: {resolvedEntities.length}
          </div>
        </CardContent>
      </Card>

      {popover && (
        <div
          className={cn(
            "pointer-events-auto fixed z-50 -translate-x-1/2 rounded-md border bg-popover p-1 shadow-lg",
            popover.placement === "top" ? "-translate-y-full" : ""
          )}
          style={{ left: popover.x, top: popover.y }}
          onMouseDown={(e) => e.preventDefault()}
        >
          <div className="flex flex-wrap items-center gap-1">
            {ENTITY_TYPES.map((t) => (
              <button
                key={t}
                type="button"
                className="rounded px-2 py-1 text-xs font-medium hover:bg-accent"
                onClick={() => addEntityFromSelection(t)}
              >
                {t}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
