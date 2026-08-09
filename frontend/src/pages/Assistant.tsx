import { useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowUp, Bot, ExternalLink, User } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  assistantApi,
  rubricsApi,
  sourcesApi,
  type AssistantAnswer,
  type AssistantSource,
} from "@/lib/api";
import { cn, formatDate } from "@/lib/utils";

type Turn = {
  question: string;
  answer?: AssistantAnswer;
  error?: string;
  pending: boolean;
};

function renderAnswer(text: string) {
  const parts = text.split(/(\[\d+\])/g);
  return parts.map((p, i) =>
    /^\[\d+\]$/.test(p) ? (
      <sup
        key={i}
        className="mx-0.5 rounded bg-primary/10 px-1 text-[0.7em] font-semibold text-primary"
      >
        {p}
      </sup>
    ) : (
      <span key={i}>{p}</span>
    )
  );
}

export function Assistant() {
  const [input, setInput] = useState("");
  const [rubricId, setRubricId] = useState<number | null>(null);
  const [reviewedOnly, setReviewedOnly] = useState(false);
  const [turns, setTurns] = useState<Turn[]>([]);
  const scrollRef = useRef<HTMLDivElement>(null);

  const rubrics = useQuery({ queryKey: ["rubrics"], queryFn: rubricsApi.list });
  const sources = useQuery({ queryKey: ["sources"], queryFn: sourcesApi.list });
  const sourceName = useMemo(() => {
    const m = new Map<number, string>();
    (sources.data ?? []).forEach((s) => m.set(s.id, s.name));
    return m;
  }, [sources.data]);

  const ask = useMutation({
    mutationFn: (question: string) =>
      assistantApi.ask({
        question,
        top_k: 5,
        rubric_id: rubricId,
        reviewed_only: reviewedOnly,
      }),
    onSuccess: (data, question) => {
      setTurns((prev) =>
        prev.map((t) =>
          t.question === question && t.pending ? { ...t, answer: data, pending: false } : t
        )
      );
    },
    onError: (e: any, question) => {
      const msg = e.response?.data?.detail || e.message || "Ошибка запроса";
      setTurns((prev) =>
        prev.map((t) =>
          t.question === question && t.pending
            ? { ...t, error: String(msg), pending: false }
            : t
        )
      );
    },
  });

  function submit() {
    const q = input.trim();
    if (!q || ask.isPending) return;
    setTurns((prev) => [...prev, { question: q, pending: true }]);
    setInput("");
    ask.mutate(q);
    requestAnimationFrame(() =>
      scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" })
    );
  }

  return (
    <div className="flex h-[calc(100vh-7rem)] flex-col space-y-4">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Ассистент</h1>
        <p className="text-muted-foreground">
          Ответы на основе собранных статей, со ссылками на источники (RAG по pgvector)
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-3 text-sm">
        <span className="text-xs text-muted-foreground">Рубрика:</span>
        <select
          className="h-8 rounded-md border bg-background px-2 text-sm"
          value={rubricId ?? ""}
          onChange={(e) => setRubricId(e.target.value ? Number(e.target.value) : null)}
        >
          <option value="">все</option>
          {(rubrics.data ?? [])
            .filter((r) => r.enabled)
            .map((r) => (
              <option key={r.id} value={r.id}>
                {r.name}
              </option>
            ))}
        </select>
        <label className="flex items-center gap-2 rounded-md border px-3 py-1.5 text-xs">
          <input
            type="checkbox"
            className="h-3.5 w-3.5 accent-primary"
            checked={reviewedOnly}
            onChange={(e) => setReviewedOnly(e.target.checked)}
          />
          Только проверенные человеком
        </label>
      </div>

      <div
        ref={scrollRef}
        className="flex-1 space-y-6 overflow-y-auto rounded-lg border bg-muted/20 p-4"
      >
        {turns.length === 0 && (
          <div className="flex h-full flex-col items-center justify-center gap-2 text-center text-muted-foreground">
            <Bot className="h-10 w-10 opacity-40" />
            <p className="max-w-md text-sm">
              Задайте вопрос по собранным новостям — например, «Какие основные экономические
              новости?» или «Что писали про венчурные инвестиции?». Ассистент отвечает только по
              данным из базы и приводит источники.
            </p>
          </div>
        )}

        {turns.map((turn, idx) => (
          <div key={idx} className="space-y-3">
            <div className="flex items-start justify-end gap-2">
              <div className="max-w-[80%] rounded-lg rounded-tr-sm bg-primary px-3 py-2 text-sm text-primary-foreground">
                {turn.question}
              </div>
              <div className="mt-0.5 rounded-full bg-primary/10 p-1.5">
                <User className="h-4 w-4 text-primary" />
              </div>
            </div>

            <div className="flex items-start gap-2">
              <div className="mt-0.5 rounded-full bg-muted p-1.5">
                <Bot className="h-4 w-4" />
              </div>
              <div className="max-w-[80%] space-y-3">
                {turn.pending && (
                  <div className="rounded-lg rounded-tl-sm border bg-card px-3 py-2 text-sm text-muted-foreground">
                    Ищу в собранных статьях и формирую ответ…
                  </div>
                )}
                {turn.error && (
                  <div className="rounded-lg rounded-tl-sm border border-destructive/30 bg-destructive/5 px-3 py-2 text-sm text-destructive">
                    {turn.error}
                  </div>
                )}
                {turn.answer && (
                  <>
                    <div
                      className={cn(
                        "rounded-lg rounded-tl-sm border bg-card px-3 py-2 text-sm leading-relaxed",
                        !turn.answer.has_answer && "text-muted-foreground"
                      )}
                    >
                      {renderAnswer(turn.answer.answer)}
                    </div>
                    {turn.answer.sources.length > 0 && (
                      <SourceList sources={turn.answer.sources} sourceName={sourceName} />
                    )}
                  </>
                )}
              </div>
            </div>
          </div>
        ))}
      </div>

      <div className="flex items-center gap-2">
        <Input
          placeholder="Спросите что-нибудь о собранных новостях…"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              submit();
            }
          }}
          disabled={ask.isPending}
        />
        <Button onClick={submit} disabled={ask.isPending || input.trim().length < 3} size="icon">
          <ArrowUp className="h-4 w-4" />
        </Button>
      </div>
    </div>
  );
}

function SourceList({
  sources,
  sourceName,
}: {
  sources: AssistantSource[];
  sourceName: Map<number, string>;
}) {
  return (
    <div className="space-y-1.5">
      <div className="text-xs font-medium text-muted-foreground">Источники</div>
      {sources.map((s) => (
        <div
          key={s.n}
          className={cn(
            "flex items-start gap-2 rounded-md border px-2.5 py-1.5 text-xs",
            s.used ? "border-primary/30 bg-primary/5" : "opacity-70"
          )}
        >
          <span
            className={cn(
              "mt-0.5 shrink-0 rounded px-1.5 font-semibold tabular-nums",
              s.used ? "bg-primary/15 text-primary" : "bg-muted text-muted-foreground"
            )}
          >
            {s.n}
          </span>
          <div className="min-w-0 flex-1">
            <Link to={`/articles/${s.article_id}`} className="font-medium hover:underline">
              {s.title}
            </Link>
            <div className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-muted-foreground">
              <span>{sourceName.get(s.source_id) ?? `источник #${s.source_id}`}</span>
              <span>·</span>
              <span>{formatDate(s.published_at)}</span>
              <span>·</span>
              <Badge variant="secondary" className="px-1 py-0 text-[0.7em]">
                {Math.round(s.similarity * 100)}%
              </Badge>
              {s.url && (
                <a
                  href={s.url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-0.5 hover:text-foreground"
                >
                  оригинал <ExternalLink className="h-3 w-3" />
                </a>
              )}
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}
