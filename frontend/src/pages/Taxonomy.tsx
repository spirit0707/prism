import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import {
  keywordListsApi,
  rubricsApi,
  type KeywordList,
  type KeywordListKind,
  type Rubric,
} from "@/lib/api";

export function Taxonomy() {
  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Рубрики и фильтры</h1>
        <p className="text-muted-foreground">
          Рубрики для LLM-классификации и словари для префильтрации.
        </p>
      </div>

      <RubricsSection />
      <KeywordListsSection />
    </div>
  );
}

function RubricsSection() {
  const qc = useQueryClient();
  const rubrics = useQuery({ queryKey: ["rubrics"], queryFn: rubricsApi.list });
  const [open, setOpen] = useState(false);

  const toggle = useMutation({
    mutationFn: ({ id, enabled }: { id: number; enabled: boolean }) =>
      rubricsApi.update(id, { enabled }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["rubrics"] }),
  });

  const remove = useMutation({
    mutationFn: (id: number) => rubricsApi.remove(id),
    onSuccess: () => {
      toast.success("Рубрика удалена");
      qc.invalidateQueries({ queryKey: ["rubrics"] });
    },
  });

  return (
    <Card>
      <CardHeader className="flex-row items-center justify-between space-y-0">
        <div>
          <CardTitle>Рубрики</CardTitle>
          <CardDescription>
            LLM выбирает одну из включённых рубрик для каждой статьи.
          </CardDescription>
        </div>
        <Dialog open={open} onOpenChange={setOpen}>
          <DialogTrigger asChild>
            <Button size="sm">
              <Plus className="mr-2 h-4 w-4" />
              Новая рубрика
            </Button>
          </DialogTrigger>
          <DialogContent>
            <RubricForm onClose={() => setOpen(false)} />
          </DialogContent>
        </Dialog>
      </CardHeader>
      <CardContent>
        <div className="flex flex-wrap gap-2">
          {rubrics.data?.map((r: Rubric) => (
            <div
              key={r.id}
              className="flex items-center gap-2 rounded-md border px-3 py-2 text-sm"
            >
              <span
                className="h-3 w-3 rounded-full"
                style={{ background: r.color ?? "#94a3b8" }}
              />
              <span className={r.enabled ? "" : "text-muted-foreground line-through"}>
                {r.name}
              </span>
              <Switch
                checked={r.enabled}
                onCheckedChange={(checked) => toggle.mutate({ id: r.id, enabled: checked })}
              />
              <Button
                size="icon"
                variant="ghost"
                onClick={() => {
                  if (confirm(`Удалить рубрику "${r.name}"?`)) remove.mutate(r.id);
                }}
              >
                <Trash2 className="h-3.5 w-3.5 text-destructive" />
              </Button>
            </div>
          ))}
          {rubrics.data?.length === 0 && (
            <span className="text-sm text-muted-foreground">Пока нет рубрик.</span>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

function RubricForm({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [color, setColor] = useState("#3b82f6");

  const create = useMutation({
    mutationFn: () =>
      rubricsApi.create({
        name,
        color,
        description: null,
        enabled: true,
        sort_order: 100,
      }),
    onSuccess: () => {
      toast.success("Рубрика добавлена");
      qc.invalidateQueries({ queryKey: ["rubrics"] });
      onClose();
    },
    onError: (e: any) => toast.error(e.response?.data?.detail || e.message),
  });

  return (
    <>
      <DialogHeader>
        <DialogTitle>Новая рубрика</DialogTitle>
      </DialogHeader>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          create.mutate();
        }}
      >
        <div className="space-y-2">
          <Label htmlFor="r-name">Название</Label>
          <Input id="r-name" value={name} onChange={(e) => setName(e.target.value)} required />
        </div>
        <div className="space-y-2">
          <Label htmlFor="r-color">Цвет</Label>
          <Input
            id="r-color"
            type="color"
            className="h-10 w-20 cursor-pointer p-1"
            value={color}
            onChange={(e) => setColor(e.target.value)}
          />
        </div>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose}>
            Отмена
          </Button>
          <Button type="submit" disabled={create.isPending}>
            Добавить
          </Button>
        </DialogFooter>
      </form>
    </>
  );
}

function KeywordListsSection() {
  const qc = useQueryClient();
  const lists = useQuery({ queryKey: ["keyword-lists"], queryFn: keywordListsApi.list });
  const [open, setOpen] = useState(false);

  const toggle = useMutation({
    mutationFn: ({ id, enabled }: { id: number; enabled: boolean }) =>
      keywordListsApi.update(id, { enabled }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["keyword-lists"] }),
  });

  const remove = useMutation({
    mutationFn: (id: number) => keywordListsApi.remove(id),
    onSuccess: () => {
      toast.success("Список удалён");
      qc.invalidateQueries({ queryKey: ["keyword-lists"] });
    },
  });

  const stop = lists.data?.filter((l) => l.kind === "stopword") ?? [];
  const required = lists.data?.filter((l) => l.kind === "required") ?? [];

  return (
    <Card>
      <CardHeader className="flex-row items-center justify-between space-y-0">
        <div>
          <CardTitle>Списки слов</CardTitle>
          <CardDescription>
            Фильтры на этапе префильтрации — до подачи в LLM.{" "}
            <span className="font-medium">Стоп-слова</span>: попадание хотя бы одного → статья
            отсекается.{" "}
            <span className="font-medium">Required</span>: из каждого включённого списка
            должно совпасть минимум одно слово, иначе статья отсекается.
          </CardDescription>
        </div>
        <Dialog open={open} onOpenChange={setOpen}>
          <DialogTrigger asChild>
            <Button size="sm">
              <Plus className="mr-2 h-4 w-4" />
              Новый список
            </Button>
          </DialogTrigger>
          <DialogContent>
            <KeywordListForm onClose={() => setOpen(false)} />
          </DialogContent>
        </Dialog>
      </CardHeader>
      <CardContent className="space-y-6">
        <KwGroup
          title="Стоп-слова"
          lists={stop}
          onToggle={(id, enabled) => toggle.mutate({ id, enabled })}
          onRemove={(id) => remove.mutate(id)}
        />
        <KwGroup
          title="Required"
          lists={required}
          onToggle={(id, enabled) => toggle.mutate({ id, enabled })}
          onRemove={(id) => remove.mutate(id)}
        />
      </CardContent>
    </Card>
  );
}

function KwGroup({
  title,
  lists,
  onToggle,
  onRemove,
}: {
  title: string;
  lists: KeywordList[];
  onToggle: (id: number, enabled: boolean) => void;
  onRemove: (id: number) => void;
}) {
  return (
    <div>
      <h3 className="mb-3 text-sm font-semibold uppercase text-muted-foreground">{title}</h3>
      {lists.length === 0 ? (
        <p className="text-sm text-muted-foreground">Нет списков.</p>
      ) : (
        <div className="space-y-3">
          {lists.map((l) => (
            <div key={l.id} className="rounded-md border p-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <span className="font-medium">{l.name}</span>
                  <Badge variant="outline">{l.words.length} слов</Badge>
                </div>
                <div className="flex items-center gap-2">
                  <Switch
                    checked={l.enabled}
                    onCheckedChange={(checked) => onToggle(l.id, checked)}
                  />
                  <Button
                    size="icon"
                    variant="ghost"
                    onClick={() => {
                      if (confirm(`Удалить список "${l.name}"?`)) onRemove(l.id);
                    }}
                  >
                    <Trash2 className="h-3.5 w-3.5 text-destructive" />
                  </Button>
                </div>
              </div>
              {l.words.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1">
                  {l.words.slice(0, 20).map((w) => (
                    <Badge key={w} variant="secondary" className="font-normal">
                      {w}
                    </Badge>
                  ))}
                  {l.words.length > 20 && (
                    <span className="text-xs text-muted-foreground">
                      +{l.words.length - 20}
                    </span>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function KeywordListForm({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [kind, setKind] = useState<KeywordListKind>("stopword");
  const [wordsText, setWordsText] = useState("");

  const create = useMutation({
    mutationFn: () => {
      const words = wordsText
        .split(/[,\n]/)
        .map((w) => w.trim())
        .filter(Boolean);
      return keywordListsApi.create({ name, kind, words, enabled: true });
    },
    onSuccess: () => {
      toast.success("Список создан");
      qc.invalidateQueries({ queryKey: ["keyword-lists"] });
      onClose();
    },
    onError: (e: any) => toast.error(e.response?.data?.detail || e.message),
  });

  return (
    <>
      <DialogHeader>
        <DialogTitle>Новый список слов</DialogTitle>
        <DialogDescription>Слова через запятую или с новой строки</DialogDescription>
      </DialogHeader>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          create.mutate();
        }}
      >
        <div className="space-y-2">
          <Label htmlFor="kw-name">Название</Label>
          <Input id="kw-name" value={name} onChange={(e) => setName(e.target.value)} required />
        </div>
        <div className="space-y-2">
          <Label>Тип</Label>
          <div className="flex gap-2">
            <Button
              type="button"
              variant={kind === "stopword" ? "default" : "outline"}
              size="sm"
              onClick={() => setKind("stopword")}
            >
              Стоп-слова
            </Button>
            <Button
              type="button"
              variant={kind === "required" ? "default" : "outline"}
              size="sm"
              onClick={() => setKind("required")}
            >
              Required
            </Button>
          </div>
        </div>
        <div className="space-y-2">
          <Label htmlFor="kw-words">Слова</Label>
          <Textarea
            id="kw-words"
            value={wordsText}
            onChange={(e) => setWordsText(e.target.value)}
            placeholder="реклама, казино, ставки"
            rows={5}
          />
        </div>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose}>
            Отмена
          </Button>
          <Button type="submit" disabled={create.isPending}>
            Создать
          </Button>
        </DialogFooter>
      </form>
    </>
  );
}
