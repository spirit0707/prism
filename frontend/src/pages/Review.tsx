import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, X } from "lucide-react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { articlesApi, rubricsApi, type Rubric } from "@/lib/api";
import { cn, formatDate } from "@/lib/utils";
import { useMemo } from "react";

function confidenceTone(c: number | null | undefined) {
  if (c == null) return { bar: "bg-muted-foreground/40", text: "text-muted-foreground" };
  if (c < 0.5) return { bar: "bg-red-500", text: "text-red-600" };
  if (c < 0.75) return { bar: "bg-amber-500", text: "text-amber-600" };
  return { bar: "bg-emerald-500", text: "text-emerald-600" };
}

export function Review() {
  const qc = useQueryClient();
  const queue = useQuery({
    queryKey: ["review-queue"],
    queryFn: () =>
      articlesApi.list({
        status: "labeled",
        reviewed: false,
        sort: "confidence_asc",
        limit: 200,
      }),
    refetchInterval: 15_000,
  });
  const rubrics = useQuery({ queryKey: ["rubrics"], queryFn: rubricsApi.list });

  const items = queue.data ?? [];
  const rubricById = useMemo(() => {
    const m = new Map<number, Rubric>();
    (rubrics.data ?? []).forEach((r) => m.set(r.id, r));
    return m;
  }, [rubrics.data]);

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ["review-queue"] });
    qc.invalidateQueries({ queryKey: ["articles"] });
    qc.invalidateQueries({ queryKey: ["articles", "stats"] });
    qc.invalidateQueries({ queryKey: ["articles", "metrics"] });
  };

  const review = useMutation({
    mutationFn: ({ id, action }: { id: number; action: "approve" | "reject" }) =>
      articlesApi.review(id, { action, rubric_id: null }),
    onSuccess: (_d, v) => {
      toast.success(v.action === "approve" ? "Одобрено" : "Отклонено");
      invalidate();
    },
    onError: (e: any) => toast.error(e.response?.data?.detail || e.message || "Ошибка"),
  });

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Очередь ревью</h1>
          <p className="text-muted-foreground">
            Размечено LLM, не проверено человеком — сначала статьи с низкой уверенностью
          </p>
        </div>
        <div className="rounded-md border bg-muted/30 px-4 py-2 text-sm">
          <div className="text-xs text-muted-foreground">В очереди</div>
          <div className="text-2xl font-semibold tabular-nums">{items.length}</div>
        </div>
      </div>

      <div className="rounded-lg border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Название</TableHead>
              <TableHead className="w-28">Тип</TableHead>
              <TableHead className="w-48">Рубрика (LLM)</TableHead>
              <TableHead className="w-44">Уверенность</TableHead>
              <TableHead className="w-32">Дата</TableHead>
              <TableHead className="w-28 text-right">Действие</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {items.map((a) => {
              const r = a.llm_rubric_id != null ? rubricById.get(a.llm_rubric_id) : undefined;
              const c = a.llm_confidence ?? null;
              const tone = confidenceTone(c);
              return (
                <TableRow key={a.id}>
                  <TableCell className="max-w-md">
                    <Link
                      to={`/articles/${a.id}`}
                      state={{ from: "/review" }}
                      className="font-medium hover:text-primary hover:underline"
                    >
                      {a.title}
                    </Link>
                  </TableCell>
                  <TableCell>
                    <Badge variant="outline">{a.content_type}</Badge>
                  </TableCell>
                  <TableCell>
                    {r ? (
                      <span className="inline-flex items-center gap-1.5 text-sm">
                        <span
                          className="inline-block h-2 w-2 shrink-0 rounded-full"
                          style={{ background: r.color ?? "#94a3b8" }}
                        />
                        {r.name}
                      </span>
                    ) : (
                      <span className="text-sm text-muted-foreground">—</span>
                    )}
                  </TableCell>
                  <TableCell>
                    {c != null ? (
                      <div className="flex items-center gap-2">
                        <div className="h-1.5 w-20 overflow-hidden rounded-full bg-muted">
                          <div
                            className={cn("h-full rounded-full", tone.bar)}
                            style={{ width: `${Math.round(c * 100)}%` }}
                          />
                        </div>
                        <span className={cn("text-xs font-medium tabular-nums", tone.text)}>
                          {c.toFixed(2)}
                        </span>
                      </div>
                    ) : (
                      <span className="text-sm text-muted-foreground">—</span>
                    )}
                  </TableCell>
                  <TableCell className="text-xs text-muted-foreground">
                    {formatDate(a.published_at ?? a.fetched_at)}
                  </TableCell>
                  <TableCell className="text-right">
                    <div className="flex justify-end gap-1">
                      <Button
                        size="icon"
                        variant="ghost"
                        className="h-8 w-8 text-emerald-600 hover:bg-emerald-50 hover:text-emerald-700"
                        title="Одобрить (рубрика от LLM)"
                        disabled={review.isPending}
                        onClick={() => review.mutate({ id: a.id, action: "approve" })}
                      >
                        <Check className="h-4 w-4" />
                      </Button>
                      <Button
                        size="icon"
                        variant="ghost"
                        className="h-8 w-8 text-destructive hover:bg-red-50 hover:text-destructive"
                        title="Отклонить"
                        disabled={review.isPending}
                        onClick={() => review.mutate({ id: a.id, action: "reject" })}
                      >
                        <X className="h-4 w-4" />
                      </Button>
                    </div>
                  </TableCell>
                </TableRow>
              );
            })}
            {items.length === 0 && (
              <TableRow>
                <TableCell colSpan={6} className="py-10 text-center text-muted-foreground">
                  {queue.isLoading ? "Загрузка…" : "Очередь пуста — всё проверено"}
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}
