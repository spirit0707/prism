import { useMemo, useState } from "react";
import { Download } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { toast } from "sonner";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { articlesApi, rubricsApi } from "@/lib/api";
import { cn } from "@/lib/utils";

const EXPORT_FIELD_DEFS: { key: string; label: string }[] = [
  { key: "id", label: "ID" },
  { key: "url", label: "URL" },
  { key: "title", label: "Заголовок" },
  { key: "published_at", label: "Дата публикации" },
  { key: "fetched_at", label: "Дата сбора" },
  { key: "language", label: "Язык" },
  { key: "text", label: "Текст" },
  { key: "rubric_id", label: "Рубрика" },
  { key: "llm_confidence", label: "Уверенность LLM" },
  { key: "entities", label: "Сущности" },
  { key: "reviewed_by_human", label: "Проверено человеком" },
  { key: "status", label: "Статус" },
  { key: "source_id", label: "Источник" },
];

export function Export() {
  const [exportFmt, setExportFmt] = useState<"jsonl" | "csv">("jsonl");
  const [exportReviewedOnly, setExportReviewedOnly] = useState(true);
  const [exportDateFrom, setExportDateFrom] = useState("");
  const [exportDateTo, setExportDateTo] = useState("");
  const [exportRubrics, setExportRubrics] = useState<Set<number>>(new Set());
  const [exportFieldKeys, setExportFieldKeys] = useState<Set<string>>(
    () => new Set(EXPORT_FIELD_DEFS.map((d) => d.key))
  );

  const rubrics = useQuery({ queryKey: ["rubrics"], queryFn: rubricsApi.list });

  const allKeys = useMemo(() => EXPORT_FIELD_DEFS.map((d) => d.key), []);
  const fieldsParam = useMemo(() => {
    const isAll = allKeys.length === exportFieldKeys.size && allKeys.every((k) => exportFieldKeys.has(k));
    if (isAll) return undefined;
    const selected = allKeys.filter((k) => exportFieldKeys.has(k));
    return selected;
  }, [allKeys, exportFieldKeys]);

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Экспорт</h1>
          <p className="text-muted-foreground">Скачать датасет (JSONL/CSV) с фильтрами</p>
        </div>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Экспорт датасета</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <label className="flex cursor-pointer items-center gap-2 text-sm">
            <input
              type="checkbox"
              className="h-4 w-4 accent-primary"
              checked={exportReviewedOnly}
              onChange={(e) => setExportReviewedOnly(e.target.checked)}
            />
            Только проверенные человеком
          </label>

          <div className="grid gap-3 sm:grid-cols-2">
            <div className="grid gap-1.5">
              <Label htmlFor="export-from">Опубликовано с</Label>
              <Input
                id="export-from"
                type="date"
                value={exportDateFrom}
                onChange={(e) => setExportDateFrom(e.target.value)}
              />
            </div>
            <div className="grid gap-1.5">
              <Label htmlFor="export-to">Опубликовано по</Label>
              <Input
                id="export-to"
                type="date"
                value={exportDateTo}
                onChange={(e) => setExportDateTo(e.target.value)}
              />
            </div>
          </div>

          <div>
            <div className="mb-2 text-sm font-medium">Рубрики (если ничего не выбрано — все)</div>
            <div className="flex flex-wrap gap-1.5">
              {(rubrics.data ?? [])
                .filter((r) => r.enabled)
                .map((r) => {
                  const on = exportRubrics.has(r.id);
                  return (
                    <button
                      key={r.id}
                      type="button"
                      className={cn(
                        "rounded-full border px-2.5 py-0.5 text-xs transition-colors",
                        on
                          ? "border-primary bg-primary text-primary-foreground"
                          : "border-border bg-background hover:bg-accent"
                      )}
                      onClick={() => {
                        setExportRubrics((prev) => {
                          const next = new Set(prev);
                          if (next.has(r.id)) next.delete(r.id);
                          else next.add(r.id);
                          return next;
                        });
                      }}
                    >
                      {r.name}
                    </button>
                  );
                })}
            </div>
          </div>

          <div>
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <span className="text-sm font-medium">Колонки в файле</span>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="h-7 text-xs"
                onClick={() => setExportFieldKeys(new Set(EXPORT_FIELD_DEFS.map((d) => d.key)))}
              >
                Выбрать все
              </Button>
            </div>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
              {EXPORT_FIELD_DEFS.map(({ key, label }) => (
                <label key={key} className="flex cursor-pointer items-center gap-2 text-xs">
                  <input
                    type="checkbox"
                    className="h-3.5 w-3.5 accent-primary"
                    checked={exportFieldKeys.has(key)}
                    onChange={() => {
                      setExportFieldKeys((prev) => {
                        const next = new Set(prev);
                        if (next.has(key)) next.delete(key);
                        else next.add(key);
                        return next;
                      });
                    }}
                  />
                  {label}
                </label>
              ))}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 border-t pt-4">
            <select
              className="h-9 rounded-md border bg-background px-3 text-sm"
              value={exportFmt}
              onChange={(e) => setExportFmt(e.target.value as "jsonl" | "csv")}
            >
              <option value="jsonl">JSONL</option>
              <option value="csv">CSV</option>
            </select>
            <Button
              onClick={() => {
                if (fieldsParam?.length === 0) {
                  toast.error("Выберите хотя бы одну колонку");
                  return;
                }
                window.location.href = articlesApi.exportUrl({
                  reviewed_only: exportReviewedOnly,
                  published_from: exportDateFrom ? `${exportDateFrom}T00:00:00.000Z` : undefined,
                  published_to: exportDateTo ? `${exportDateTo}T23:59:59.999Z` : undefined,
                  rubric_ids: exportRubrics.size > 0 ? [...exportRubrics] : undefined,
                  fields: fieldsParam,
                  fmt: exportFmt,
                });
              }}
            >
              <Download className="mr-2 h-4 w-4" />
              Скачать
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
