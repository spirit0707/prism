import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { promptsApi } from "@/lib/api";

const PROMPT_KEYS = [
  { key: "article_labeling", label: "article_labeling — рубрики" },
  { key: "article_ner", label: "article_ner — NER (сущности)" },
] as const;

type PromptKey = (typeof PROMPT_KEYS)[number]["key"];

export function Prompts() {
  const qc = useQueryClient();
  const [promptKey, setPromptKey] = useState<PromptKey>("article_labeling");
  const prompts = useQuery({
    queryKey: ["prompts"],
    queryFn: promptsApi.list,
  });

  const [systemPrompt, setSystemPrompt] = useState("");
  const [userTemplate, setUserTemplate] = useState("");
  const [selectedVersion, setSelectedVersion] = useState<number | null>(null);

  const versions = (prompts.data ?? [])
    .filter((p) => p.key === promptKey)
    .sort((a, b) => b.version - a.version);
  const active = versions.find((p) => p.is_active) ?? versions[0];
  const selected = versions.find((v) => v.version === selectedVersion) ?? active;

  useEffect(() => {
    if (!selected) return;
    setSelectedVersion(selected.version);
    setSystemPrompt(selected.system_prompt);
    setUserTemplate(selected.user_template);
  }, [selected?.version, promptKey]);

  const save = useMutation({
    mutationFn: () =>
      promptsApi.update(promptKey, selectedVersion as number, {
        system_prompt: systemPrompt,
        user_template: userTemplate,
      }),
    onSuccess: () => {
      toast.success("Промпт обновлён");
      qc.invalidateQueries({ queryKey: ["prompts"] });
    },
    onError: (e: any) => toast.error(e.response?.data?.detail || e.message || "Ошибка"),
  });

  const activate = useMutation({
    mutationFn: (version: number) => promptsApi.activate(promptKey, version),
    onSuccess: () => {
      toast.success("Версия активирована");
      qc.invalidateQueries({ queryKey: ["prompts"] });
    },
    onError: (e: any) => toast.error(e.response?.data?.detail || e.message || "Ошибка"),
  });

  const createVersion = useMutation({
    mutationFn: () =>
      promptsApi.createVersion(promptKey, {
        system_prompt: systemPrompt,
        user_template: userTemplate,
        activate: true,
      }),
    onSuccess: (newVersion) => {
      toast.success(`Создана версия v${newVersion.version} и активирована`);
      setSelectedVersion(newVersion.version);
      qc.invalidateQueries({ queryKey: ["prompts"] });
    },
    onError: (e: any) => toast.error(e.response?.data?.detail || e.message || "Ошибка"),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Промпты</h1>
        <p className="text-muted-foreground">
          Рубрики и NER размечаются отдельными промптами (два вызова LLM на статью).
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Промпт</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            <Label>Ключ</Label>
            <select
              className="h-9 rounded-md border bg-background px-3 text-sm"
              value={promptKey}
              onChange={(e) => {
                setPromptKey(e.target.value as PromptKey);
                setSelectedVersion(null);
              }}
            >
              {PROMPT_KEYS.map((p) => (
                <option key={p.key} value={p.key}>
                  {p.label}
                </option>
              ))}
            </select>
          </div>
          {versions.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              Нет версий для {promptKey}. Примените миграции Alembic (015, 016) или создайте версию ниже.
            </p>
          ) : null}
          <div className="flex items-center gap-2">
            <Label>Версия</Label>
            <select
              className="h-9 rounded-md border bg-background px-3 text-sm"
              value={selectedVersion ?? ""}
              onChange={(e) => setSelectedVersion(Number(e.target.value))}
            >
              {versions.map((v) => (
                <option key={v.id} value={v.version}>
                  v{v.version} {v.is_active ? "(активна)" : ""}
                </option>
              ))}
            </select>
            <Button
              variant="outline"
              disabled={!selectedVersion || selected?.is_active || activate.isPending}
              onClick={() => selectedVersion && activate.mutate(selectedVersion)}
            >
              Активировать версию
            </Button>
          </div>
          <div className="space-y-2">
            <Label>Системный промпт</Label>
            <Textarea
              value={systemPrompt}
              onChange={(e) => setSystemPrompt(e.target.value)}
              rows={10}
            />
          </div>
          <div className="space-y-2">
            <Label>Шаблон пользователя</Label>
            <Textarea
              value={userTemplate}
              onChange={(e) => setUserTemplate(e.target.value)}
              rows={20}
            />
          </div>
          <div className="flex gap-2">
            <Button onClick={() => save.mutate()} disabled={save.isPending || !selectedVersion}>
              Сохранить
            </Button>
            <Button variant="secondary" onClick={() => createVersion.mutate()} disabled={createVersion.isPending}>
              Сохранить как новую версию
            </Button>
            <Button
              variant="outline"
              onClick={() => {
                if (!selected) return;
                setSystemPrompt(selected.system_prompt);
                setUserTemplate(selected.user_template);
              }}
            >
              Сбросить изменения
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
