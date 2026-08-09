import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Pause } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { articlesApi, type ClassMetricRow, sourcesApi, systemApi } from "@/lib/api";

const STATUS_LABELS: Record<string, string> = {
  extracted: "Извлечено",
  filtered: "Отфильтровано",
  deduped: "Уникальные",
  labeling: "На разметке",
  labeled: "Размечено",
  rejected_lang: "Не русский",
  rejected_filter: "Стоп-слова",
  duplicate: "Дубликаты",
  failed: "Ошибки",
};

const REJECTED_STATUSES = new Set(["rejected_lang", "rejected_filter", "duplicate", "failed"]);

export function Dashboard() {
  const sources = useQuery({ queryKey: ["sources"], queryFn: sourcesApi.list });
  const stats = useQuery({
    queryKey: ["articles", "stats"],
    queryFn: () => articlesApi.stats(),
    refetchInterval: 10_000,
    refetchOnWindowFocus: true,
  });
  const labelingStatus = useQuery({
    queryKey: ["system", "labeling-status"],
    queryFn: systemApi.labelingStatus,
    refetchInterval: 5000,
  });
  const metrics = useQuery({
    queryKey: ["articles", "metrics"],
    queryFn: () => articlesApi.metrics(),
    refetchInterval: 30_000,
    refetchOnWindowFocus: true,
  });
  const isPaused = labelingStatus.data?.paused ?? false;

  const counts: Record<string, number> = stats.data?.by_status ?? {};
  const total = stats.data?.total ?? 0;
  const labeled = counts.labeled ?? 0;
  const reviewedCount = stats.data?.reviewed_count ?? 0;
  const inWork =
    (counts.extracted ?? 0) +
    (counts.filtered ?? 0) +
    (counts.deduped ?? 0) +
    (counts.labeling ?? 0);
  const rejectedTotal = Object.entries(counts)
    .filter(([k]) => REJECTED_STATUSES.has(k))
    .reduce((s, [, v]) => s + v, 0);
  const pipelineProgress = total > 0 ? Math.round((labeled / total) * 100) : 0;

  const pipelineChartData = (["extracted", "filtered", "deduped", "labeling", "labeled"] as const).map(
    (key) => ({ label: STATUS_LABELS[key], value: counts[key] ?? 0 })
  );
  const rejectedChartData = (["rejected_lang", "rejected_filter", "duplicate", "failed"] as const).map(
    (key) => ({ label: STATUS_LABELS[key], value: counts[key] ?? 0 })
  );

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Дашборд</h1>
          <p className="text-muted-foreground">Обзор сбора, фильтрации и разметки</p>
        </div>
      </div>

      {isPaused && (
        <div className="flex items-center gap-3 rounded-md border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          <Pause className="h-4 w-4" />
          <span>
            LLM-разметка на паузе. Новые документы накапливаются со статусом «Уникальные» и будут
            размечены после возобновления.
          </span>
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat title="Источников" value={sources.data?.length ?? "—"} />
        <Stat title="Загружено документов" value={total} />
        <Stat title="Размечено (LLM)" value={labeled} tone="success" />
        <Stat title="Проверено вручную" value={reviewedCount} tone="success" />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Прогресс пайплайна</CardTitle>
            <CardDescription>Документы, прошедшие весь путь до «Размечено»</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="space-y-3">
              <div className="flex items-center justify-between text-sm">
                <span className="text-muted-foreground">Размечено</span>
                <span className="font-semibold">{labeled} / {total}</span>
              </div>
              <div className="h-3 w-full rounded-full bg-muted">
                <div
                  className="h-3 rounded-full bg-emerald-600 transition-all"
                  style={{ width: `${pipelineProgress}%` }}
                />
              </div>
              <div className="grid grid-cols-2 gap-2 text-sm">
                <div className="flex justify-between rounded-md border px-3 py-2">
                  <span className="text-muted-foreground">В обработке</span>
                  <span className="font-semibold">{inWork}</span>
                </div>
                <div className="flex justify-between rounded-md border px-3 py-2">
                  <span className="text-muted-foreground">Не прошли</span>
                  <span className="font-semibold text-muted-foreground">{rejectedTotal}</span>
                </div>
              </div>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Не прошли проверку</CardTitle>
            <CardDescription>Причины отсева</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="space-y-2">
              {rejectedChartData.map(({ label, value }) => (
                <div key={label} className="flex items-center justify-between rounded-md border px-3 py-2 text-sm">
                  <span className="text-muted-foreground">{label}</span>
                  <span className="font-semibold">{value}</span>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Статусы пайплайна</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="h-[260px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={pipelineChartData} margin={{ top: 8, right: 8, left: 8, bottom: 40 }}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="label" angle={-20} textAnchor="end" height={60} interval={0} />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="value" fill="hsl(var(--primary))" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </CardContent>
      </Card>

      <LabelingMetricsPanel
        metrics={metrics.data}
        isLoading={metrics.isLoading}
        isError={metrics.isError}
        unreviewedCount={stats.data?.unreviewed_labeled_count ?? 0}
      />

    </div>
  );
}

function Stat({
  title,
  value,
  tone = "default",
}: {
  title: string;
  value: string | number;
  tone?: "default" | "success" | "muted";
}) {
  const color =
    tone === "success"
      ? "text-emerald-600"
      : tone === "muted"
      ? "text-muted-foreground"
      : "";
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardDescription>{title}</CardDescription>
      </CardHeader>
      <CardContent>
        <div className={`text-3xl font-bold ${color}`}>{value}</div>
      </CardContent>
    </Card>
  );
}

function pct(n: number) {
  return `${(n * 100).toFixed(1)}%`;
}

function LabelingMetricsPanel({
  metrics,
  isLoading,
  isError,
  unreviewedCount,
}: {
  metrics: Awaited<ReturnType<typeof articlesApi.metrics>> | undefined;
  isLoading: boolean;
  isError: boolean;
  unreviewedCount: number;
}) {
  const rubric = metrics?.rubric;
  const ner = metrics?.ner;
  const n = rubric?.reviewed_total ?? 0;
  const sampleSmall = n > 0 && n < 30;

  return (
    <Card>
      <CardHeader>
        <CardTitle>Качество LLM-разметки</CardTitle>
        <CardDescription>
          Сравнение предсказаний модели с правкой человека
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-6">
        {isLoading && (
          <p className="text-sm text-muted-foreground">Загрузка метрик…</p>
        )}
        {isError && (
          <p className="text-sm text-destructive">Не удалось загрузить метрики. Проверьте backend.</p>
        )}
        {!isLoading && !isError && n === 0 && (
          <div className="space-y-2 text-sm text-muted-foreground">
            <p>
              Пока нет проверенных вручную статей — метрики появятся после approve в ревью.
            </p>
            {unreviewedCount > 0 && (
              <p>
                В очереди:{" "}
                <Link to="/review" className="font-medium text-primary underline-offset-4 hover:underline">
                  {unreviewedCount} на проверку
                </Link>
              </p>
            )}
          </div>
        )}
        {!isLoading && !isError && n > 0 && rubric && ner && (
          <>
            {sampleSmall && (
              <div className="rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900">
                Выборка {n} статей — метрики шумные. Для защиты ВКР целевой объём — от 150 проверенных.
              </div>
            )}
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
              <MetricStat label="Эталон (N)" value={String(n)} />
              <MetricStat label="Accuracy · рубрики" value={pct(rubric.accuracy)} />
              <MetricStat label="Macro-F1 · рубрики" value={pct(rubric.macro_f1)} highlight />
              <MetricStat label="Micro-F1 · NER" value={pct(ner.micro_f1)} highlight />
              <MetricStat label="Док. с NER" value={String(ner.documents)} />
            </div>
            <div className="grid gap-4 text-xs text-muted-foreground sm:grid-cols-2">
              <span>
                NER: P {pct(ner.micro_precision)} · R {pct(ner.micro_recall)} (совпадение type+text)
              </span>
              {unreviewedCount > 0 && (
                <span className="sm:text-right">
                  <Link to="/review" className="text-primary hover:underline">
                    +{unreviewedCount} в очереди ревью
                  </Link>
                </span>
              )}
            </div>
            <div className="grid gap-6 lg:grid-cols-2">
              <ClassMetricsTable title="Рубрики" rows={rubric.per_class} />
              <ClassMetricsTable title="NER по типам" rows={ner.per_type} />
            </div>
            {Object.keys(rubric.confusion).length > 0 && (
              <ConfusionMatrix confusion={rubric.confusion} />
            )}
          </>
        )}
      </CardContent>
    </Card>
  );
}

function MetricStat({
  label,
  value,
  highlight,
}: {
  label: string;
  value: string;
  highlight?: boolean;
}) {
  return (
    <div className="rounded-md border px-3 py-2">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className={`text-xl font-bold ${highlight ? "text-emerald-600" : ""}`}>{value}</div>
    </div>
  );
}

function ClassMetricsTable({ title, rows }: { title: string; rows: ClassMetricRow[] }) {
  if (rows.length === 0) {
    return (
      <div>
        <h3 className="mb-2 text-sm font-semibold">{title}</h3>
        <p className="text-sm text-muted-foreground">Нет данных</p>
      </div>
    );
  }
  return (
    <div>
      <h3 className="mb-2 text-sm font-semibold">{title}</h3>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Класс</TableHead>
            <TableHead className="text-right">N</TableHead>
            <TableHead className="text-right">P</TableHead>
            <TableHead className="text-right">R</TableHead>
            <TableHead className="text-right">F1</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((r) => (
            <TableRow key={String(r.label)}>
              <TableCell className="max-w-[140px] truncate font-medium" title={r.name}>
                {r.name}
              </TableCell>
              <TableCell className="text-right tabular-nums">{r.support}</TableCell>
              <TableCell className="text-right tabular-nums">{pct(r.precision)}</TableCell>
              <TableCell className="text-right tabular-nums">{pct(r.recall)}</TableCell>
              <TableCell className="text-right tabular-nums font-medium">{pct(r.f1)}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}

function ConfusionMatrix({ confusion }: { confusion: Record<string, Record<string, number>> }) {
  const trueLabels = Object.keys(confusion).sort();
  const predLabels = [
    ...new Set(trueLabels.flatMap((t) => Object.keys(confusion[t] ?? {}))),
  ].sort();
  const allLabels = [...new Set([...trueLabels, ...predLabels])].sort();

  return (
    <details className="group">
      <summary className="cursor-pointer text-sm font-semibold hover:text-primary">
        Матрица ошибок рубрик (true → predicted)
      </summary>
      <div className="mt-3 max-w-full overflow-x-auto">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="sticky left-0 bg-background">Истина ↓ / Pred →</TableHead>
              {allLabels.map((l) => (
                <TableHead key={l} className="min-w-[72px] text-right text-xs">
                  {l}
                </TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {trueLabels.map((trueName) => (
              <TableRow key={trueName}>
                <TableCell className="sticky left-0 max-w-[120px] truncate bg-background text-xs font-medium">
                  {trueName}
                </TableCell>
                {allLabels.map((predName) => {
                  const v = confusion[trueName]?.[predName] ?? 0;
                  return (
                    <TableCell
                      key={predName}
                      className={`text-right text-xs tabular-nums ${
                        trueName === predName && v > 0 ? "bg-emerald-50 font-semibold" : ""
                      } ${v > 0 && trueName !== predName ? "bg-amber-50" : ""}`}
                    >
                      {v || "·"}
                    </TableCell>
                  );
                })}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </details>
  );
}
