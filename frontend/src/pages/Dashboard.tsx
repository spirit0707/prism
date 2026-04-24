import { useQuery } from "@tanstack/react-query";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { articlesApi, sourcesApi } from "@/lib/api";

export function Dashboard() {
  const sources = useQuery({ queryKey: ["sources"], queryFn: sourcesApi.list });
  const articles = useQuery({
    queryKey: ["articles", "all"],
    queryFn: () => articlesApi.list({ limit: 200 }),
  });

  const totalArticles = articles.data?.length ?? 0;
  const extracted = articles.data?.filter((a) => a.status === "extracted").length ?? 0;
  const newCount = articles.data?.filter((a) => a.status === "new").length ?? 0;
  const failed = articles.data?.filter((a) => a.status === "failed").length ?? 0;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Dashboard</h1>
        <p className="text-muted-foreground">Обзор сбора и разметки</p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat title="Источники" value={sources.data?.length ?? "—"} />
        <Stat title="Статей всего" value={totalArticles} />
        <Stat title="Извлечено" value={extracted} />
        <Stat title="Ошибки" value={failed} variant={failed > 0 ? "destructive" : "default"} />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Phase 1 — сбор и хранение</CardTitle>
          <CardDescription>
            Доступно: добавление RSS-источников, ручной/периодический сбор,
            извлечение полного текста статей через trafilatura.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-2 text-sm text-muted-foreground">
          <p>Новых: {newCount} · Извлечено: {extracted} · Ошибок: {failed}</p>
          <p>В ближайших фазах: фильтрация и дедуп → LLM-разметка → HITL → экспорт.</p>
        </CardContent>
      </Card>
    </div>
  );
}

function Stat({
  title,
  value,
  variant = "default",
}: {
  title: string;
  value: string | number;
  variant?: "default" | "destructive";
}) {
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardDescription>{title}</CardDescription>
      </CardHeader>
      <CardContent>
        <div
          className={
            variant === "destructive"
              ? "text-3xl font-bold text-destructive"
              : "text-3xl font-bold"
          }
        >
          {value}
        </div>
      </CardContent>
    </Card>
  );
}
