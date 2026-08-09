import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { articlesApi, rubricsApi, type Rubric } from "@/lib/api";
import { formatDate } from "@/lib/utils";

const DEBOUNCE_MS = 550;

export function Search() {
  const [input, setInput] = useState("");
  const [debouncedQ, setDebouncedQ] = useState("");

  useEffect(() => {
    const t = window.setTimeout(() => setDebouncedQ(input.trim()), DEBOUNCE_MS);
    return () => window.clearTimeout(t);
  }, [input]);

  const rubrics = useQuery({ queryKey: ["rubrics"], queryFn: rubricsApi.list });
  const search = useQuery({
    queryKey: ["articles", "search", debouncedQ],
    queryFn: () => articlesApi.search(debouncedQ, { limit: 30 }),
    enabled: debouncedQ.length >= 2,
    staleTime: 60_000,
    refetchOnWindowFocus: false,
  });

  const rubricById = new Map<number, Rubric>();
  (rubrics.data ?? []).forEach((r) => rubricById.set(r.id, r));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Поиск</h1>
        <p className="text-muted-foreground">
          Семантический поиск по сохранённым эмбеддингам статей (pgvector).
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Запрос</CardTitle>
        </CardHeader>
        <CardContent>
          <Input
            placeholder="Например: инфляция, технологии, выборы…"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            className="max-w-xl"
          />
        </CardContent>
      </Card>

      {debouncedQ.length > 0 && debouncedQ.length < 2 && (
        <p className="text-sm text-muted-foreground">Введите ещё символы для поиска.</p>
      )}

      {search.isFetching && debouncedQ.length >= 2 && (
        <p className="text-sm text-muted-foreground">Поиск…</p>
      )}

      {search.isError && (
        <p className="text-sm text-destructive">Ошибка загрузки. Проверьте API и worker.</p>
      )}

      {search.isSuccess && debouncedQ.length >= 2 && !search.isFetching && (
        <>
          {search.data.length === 0 ? (
            <p className="text-sm text-muted-foreground">Ничего не найдено (порог сходства по умолчанию 0.4).</p>
          ) : (
            <ul className="space-y-3">
              {search.data.map((hit) => {
                const rid = hit.human_rubric_id ?? hit.llm_rubric_id ?? null;
                const r = rid != null ? rubricById.get(rid) : undefined;
                const pct = Math.round(hit.similarity * 100);
                return (
                  <li key={hit.id}>
                    <Card className="transition-colors hover:bg-muted/40">
                      <CardContent className="flex flex-wrap items-start justify-between gap-3 py-4">
                        <div className="min-w-0 flex-1 space-y-1">
                          <Link
                            to={`/articles/${hit.id}`}
                            className="font-medium leading-snug text-primary hover:underline"
                          >
                            {hit.title}
                          </Link>
                          <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                            <Badge variant="secondary">{pct}% сходства</Badge>
                            <Badge variant="outline">{hit.status}</Badge>
                            {r && (
                              <span className="inline-flex items-center gap-1">
                                <span
                                  className="inline-block h-2 w-2 rounded-full"
                                  style={{ background: r.color ?? "#94a3b8" }}
                                />
                                {r.name}
                              </span>
                            )}
                            <span>{formatDate(hit.published_at)}</span>
                          </div>
                        </div>
                      </CardContent>
                    </Card>
                  </li>
                );
              })}
            </ul>
          )}
        </>
      )}
    </div>
  );
}
