import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pause, Play } from "lucide-react";
import { toast } from "sonner";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { systemApi } from "@/lib/api";

export function Settings() {
  const qc = useQueryClient();

  const labelingStatus = useQuery({
    queryKey: ["system", "labeling-status"],
    queryFn: systemApi.labelingStatus,
    refetchInterval: 5000,
  });
  const isPaused = labelingStatus.data?.paused ?? false;
  const togglePause = useMutation({
    mutationFn: () => (isPaused ? systemApi.labelingResume() : systemApi.labelingPause()),
    onSuccess: (data) => {
      qc.setQueryData(["system", "labeling-status"], { paused: data.paused });
      if (data.paused) {
        toast.success("LLM-разметка на паузе");
      } else {
        const n = data.requeued ?? 0;
        toast.success(
          n > 0
            ? `LLM-разметка возобновлена · в очередь поставлено ${n} статей`
            : "LLM-разметка возобновлена"
        );
      }
    },
    onError: (e: any) => toast.error(`Ошибка: ${e.message}`),
  });

  // Auto-collector config
  const [collectorEnabled, setCollectorEnabled] = useState(false);
  const [collectorInterval, setCollectorInterval] = useState(60);
  const [collectorLimit, setCollectorLimit] = useState<string>("");
  const collector = useQuery({
    queryKey: ["system", "collector-config"],
    queryFn: systemApi.collectorConfig,
    refetchInterval: 10_000,
  });

  useEffect(() => {
    const c = collector.data;
    if (!c) return;
    setCollectorEnabled(Boolean(c.enabled));
    setCollectorInterval(Number(c.interval_minutes ?? 60));
    setCollectorLimit(c.max_entries_per_source != null ? String(c.max_entries_per_source) : "");
  }, [collector.data?.enabled, collector.data?.interval_minutes, collector.data?.max_entries_per_source]);

  const saveCollector = useMutation({
    mutationFn: async () => {
      const interval = Number(collectorInterval);
      if (!Number.isFinite(interval) || interval < 1) throw new Error("Интервал должен быть >= 1 минут");
      const limit = collectorLimit.trim() ? Number(collectorLimit) : undefined;
      if (limit !== undefined && (!Number.isFinite(limit) || limit < 1 || limit > 200)) {
        throw new Error("Лимит статей должен быть 1–200 или пусто");
      }
      return systemApi.collectorUpdate({
        enabled: collectorEnabled,
        interval_minutes: interval,
        ...(limit !== undefined ? { max_entries_per_source: limit } : {}),
      });
    },
    onSuccess: (data) => {
      qc.setQueryData(["system", "collector-config"], data);
      toast.success("Автосбор обновлён");
    },
    onError: (e: any) => toast.error(e.message || "Ошибка"),
  });

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Настройки</h1>
          <p className="text-muted-foreground">Управление нагрузкой и автоматическим сбором</p>
        </div>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>LLM-разметка</CardTitle>
          <CardDescription>Отключает обращения к LLM</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap items-center gap-3">
          <Button
            variant={isPaused ? "default" : "outline"}
            onClick={() => togglePause.mutate()}
            disabled={togglePause.isPending || labelingStatus.isLoading}
            title={isPaused ? "Возобновить LLM-разметку статей" : "Поставить LLM-разметку на паузу"}
          >
            {isPaused ? (
              <>
                <Play className="mr-2 h-4 w-4" />
                Возобновить разметку
              </>
            ) : (
              <>
                <Pause className="mr-2 h-4 w-4" />
                Пауза разметки
              </>
            )}
          </Button>
          <span className="text-sm text-muted-foreground">
            Статус: {isPaused ? "на паузе" : "работает"}
          </span>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Автосбор (Celery Beat)</CardTitle>
          <CardDescription>Включить/выключить периодический сбор RSS и настроить параметры</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              className="h-4 w-4 accent-primary"
              checked={collectorEnabled}
              onChange={(e) => setCollectorEnabled(e.target.checked)}
            />
            Включён
          </label>
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="grid gap-1.5">
              <Label htmlFor="collector-interval">Интервал (мин)</Label>
              <Input
                id="collector-interval"
                type="number"
                min={1}
                max={24 * 60}
                value={collectorInterval}
                onChange={(e) => setCollectorInterval(Number(e.target.value))}
              />
            </div>
            <div className="grid gap-1.5">
              <Label htmlFor="collector-limit">Лимит статей на источник (1–200, пусто = без лимита)</Label>
              <Input
                id="collector-limit"
                inputMode="numeric"
                placeholder="например 50"
                value={collectorLimit}
                onChange={(e) => setCollectorLimit(e.target.value)}
              />
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button onClick={() => saveCollector.mutate()} disabled={saveCollector.isPending}>
              Сохранить
            </Button>
            <span className="text-xs text-muted-foreground">
              Последний запуск:{" "}
              {collector.data?.last_run_at ? new Date(collector.data.last_run_at).toLocaleString() : "—"}
            </span>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
