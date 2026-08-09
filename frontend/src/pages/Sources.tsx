import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, RefreshCw, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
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
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { sourcesApi, type Source, type SourceCreate, type SourceType } from "@/lib/api";
import { formatDate } from "@/lib/utils";

const TYPE_LABELS: Record<string, string> = {
  rss: "RSS",
  web: "Web",
  api: "API",
  manual: "Ручной",
};

export function Sources() {
  const qc = useQueryClient();
  const sources = useQuery({ queryKey: ["sources"], queryFn: sourcesApi.list });
  const [open, setOpen] = useState(false);
  const [limit, setLimit] = useState<number>(30);

  const fetchAll = useMutation({
    mutationFn: () => sourcesApi.fetchAll({ limit }),
    onSuccess: () => toast.success("Сбор по всем источникам запущен"),
    onError: (e: any) => toast.error(`Ошибка: ${e.message}`),
  });

  const fetchOne = useMutation({
    mutationFn: (id: number) => sourcesApi.fetch(id, { limit }),
    onSuccess: () => toast.success("Сбор запущен"),
    onError: (e: any) => toast.error(e.response?.data?.detail || e.message),
  });

  const remove = useMutation({
    mutationFn: (id: number) => sourcesApi.remove(id),
    onSuccess: () => {
      toast.success("Источник удалён");
      qc.invalidateQueries({ queryKey: ["sources"] });
    },
    onError: (e: any) => toast.error(e.response?.data?.detail || e.message),
  });

  const toggle = useMutation({
    mutationFn: ({ id, enabled }: { id: number; enabled: boolean }) =>
      sourcesApi.update(id, { enabled }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["sources"] }),
  });

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Источники</h1>
          <p className="text-muted-foreground">RSS, web-скрейпинг и внешние API</p>
        </div>
        <div className="flex gap-2">
          <div className="flex items-center gap-2 rounded-md border px-3">
            <span className="text-xs text-muted-foreground">limit</span>
            <Input
              className="h-8 w-20 border-0 bg-transparent px-1 text-sm shadow-none focus-visible:ring-0"
              type="number"
              min={1}
              max={200}
              value={limit}
              onChange={(e) => setLimit(Math.max(1, Math.min(200, Number(e.target.value) || 1)))}
            />
          </div>
          <Button variant="outline" onClick={() => fetchAll.mutate()} disabled={fetchAll.isPending}>
            <RefreshCw className="mr-2 h-4 w-4" />
            Собрать сейчас
          </Button>
          <Dialog open={open} onOpenChange={setOpen}>
            <DialogTrigger asChild>
              <Button>
                <Plus className="mr-2 h-4 w-4" />
                Добавить
              </Button>
            </DialogTrigger>
            <DialogContent className="max-h-[90vh] max-w-lg overflow-y-auto">
              <SourceForm onClose={() => setOpen(false)} />
            </DialogContent>
          </Dialog>
        </div>
      </div>

      <div className="rounded-lg border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Название</TableHead>
              <TableHead>Тип</TableHead>
              <TableHead>URL / config</TableHead>
              <TableHead>Активен</TableHead>
              <TableHead>Последний сбор</TableHead>
              <TableHead>Ошибка</TableHead>
              <TableHead className="text-right">Действия</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {sources.data?.map((s: Source) => (
              <TableRow key={s.id}>
                <TableCell className="font-medium">{s.name}</TableCell>
                <TableCell>
                  <Badge variant="outline">{TYPE_LABELS[s.type] ?? s.type}</Badge>
                </TableCell>
                <TableCell className="max-w-[240px] truncate text-xs text-muted-foreground">
                  {s.url ?? (s.type === "web" ? (s.config as any)?.sitemap_url : null) ?? "—"}
                </TableCell>
                <TableCell>
                  <Switch
                    checked={s.enabled}
                    disabled={s.type === "manual"}
                    onCheckedChange={(checked) => toggle.mutate({ id: s.id, enabled: checked })}
                  />
                </TableCell>
                <TableCell className="text-xs">{formatDate(s.last_fetched_at)}</TableCell>
                <TableCell>
                  {s.last_error ? (
                    <Badge variant="destructive" className="max-w-[200px] truncate">
                      {s.last_error}
                    </Badge>
                  ) : (
                    <span className="text-xs text-muted-foreground">—</span>
                  )}
                </TableCell>
                <TableCell className="text-right">
                  {s.type !== "manual" && (
                    <Button
                      size="icon"
                      variant="ghost"
                      onClick={() => fetchOne.mutate(s.id)}
                      title="Собрать сейчас"
                    >
                      <RefreshCw className="h-4 w-4" />
                    </Button>
                  )}
                  {s.type !== "manual" && (
                    <Button
                      size="icon"
                      variant="ghost"
                      onClick={() => {
                        if (confirm(`Удалить источник "${s.name}"?`)) remove.mutate(s.id);
                      }}
                      title="Удалить"
                    >
                      <Trash2 className="h-4 w-4 text-destructive" />
                    </Button>
                  )}
                </TableCell>
              </TableRow>
            ))}
            {sources.data?.length === 0 && (
              <TableRow>
                <TableCell colSpan={7} className="text-center text-muted-foreground">
                  Нет источников. Добавь первый.
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}

function SourceForm({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [type, setType] = useState<SourceType>("rss");
  const [url, setUrl] = useState("");
  const [seedUrls, setSeedUrls] = useState("");
  const [sitemapUrl, setSitemapUrl] = useState("");
  const [webMode, setWebMode] = useState<"urls" | "sitemap">("urls");
  const [apiEndpoint, setApiEndpoint] = useState("");
  const [apiPreset, setApiPreset] = useState("generic");
  const [apiParams, setApiParams] = useState('{"search_query": "all:machine learning", "max_results": 10}');

  const create = useMutation({
    mutationFn: () => {
      const payload: SourceCreate = { name, type, enabled: true, config: {} };
      if (type === "rss") {
        payload.url = url;
      } else if (type === "web") {
        if (url) payload.url = url;
        payload.config = {
          mode: webMode,
          seed_urls: seedUrls
            .split("\n")
            .map((u) => u.trim())
            .filter(Boolean),
          sitemap_url: sitemapUrl || undefined,
        };
      } else if (type === "api") {
        if (url) payload.url = url;
        let params: Record<string, unknown> = {};
        try {
          params = JSON.parse(apiParams);
        } catch {
          throw new Error("Невалидный JSON в параметрах API");
        }
        payload.config = {
          preset: apiPreset === "generic" ? undefined : apiPreset,
          endpoint: apiEndpoint || url,
          params,
        };
      }
      return sourcesApi.create(payload);
    },
    onSuccess: () => {
      toast.success("Источник добавлен");
      qc.invalidateQueries({ queryKey: ["sources"] });
      onClose();
    },
    onError: (e: any) =>
      toast.error(e.response?.data?.detail || e.message || "Не удалось добавить"),
  });

  return (
    <>
      <DialogHeader>
        <DialogTitle>Новый источник</DialogTitle>
        <DialogDescription>Выберите тип и заполните параметры сбора</DialogDescription>
      </DialogHeader>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          create.mutate();
        }}
      >
        <div className="space-y-2">
          <Label>Тип</Label>
          <select
            className="flex h-9 w-full rounded-md border border-input bg-transparent px-3 text-sm"
            value={type}
            onChange={(e) => setType(e.target.value as SourceType)}
          >
            <option value="rss">RSS</option>
            <option value="web">Web (URL / sitemap)</option>
            <option value="api">Внешний API</option>
          </select>
        </div>
        <div className="space-y-2">
          <Label htmlFor="name">Название</Label>
          <Input id="name" value={name} onChange={(e) => setName(e.target.value)} required />
        </div>

        {type === "rss" && (
          <div className="space-y-2">
            <Label htmlFor="url">URL feed</Label>
            <Input id="url" type="url" value={url} onChange={(e) => setUrl(e.target.value)} required />
          </div>
        )}

        {type === "web" && (
          <>
            <div className="space-y-2">
              <Label>Режим</Label>
              <select
                className="flex h-9 w-full rounded-md border border-input px-3 text-sm"
                value={webMode}
                onChange={(e) => setWebMode(e.target.value as "urls" | "sitemap")}
              >
                <option value="urls">Список URL</option>
                <option value="sitemap">Sitemap</option>
              </select>
            </div>
            {webMode === "urls" ? (
              <div className="space-y-2">
                <Label>Seed URLs (по одному на строку)</Label>
                <Textarea value={seedUrls} onChange={(e) => setSeedUrls(e.target.value)} rows={4} />
              </div>
            ) : (
              <div className="space-y-2">
                <Label>Sitemap URL</Label>
                <Input type="url" value={sitemapUrl} onChange={(e) => setSitemapUrl(e.target.value)} />
              </div>
            )}
            <div className="space-y-2">
              <Label>Базовый URL (опционально)</Label>
              <Input type="url" value={url} onChange={(e) => setUrl(e.target.value)} />
            </div>
          </>
        )}

        {type === "api" && (
          <>
            <div className="space-y-2">
              <Label>Пресет</Label>
              <select
                className="flex h-9 w-full rounded-md border border-input px-3 text-sm"
                value={apiPreset}
                onChange={(e) => setApiPreset(e.target.value)}
              >
                <option value="generic">Generic JSON</option>
                <option value="arxiv">arXiv</option>
                <option value="github_releases">GitHub Releases</option>
              </select>
            </div>
            <div className="space-y-2">
              <Label>Endpoint</Label>
              <Input
                value={apiEndpoint}
                onChange={(e) => setApiEndpoint(e.target.value)}
                placeholder="https://api.github.com/repos/owner/repo/releases"
              />
            </div>
            <div className="space-y-2">
              <Label>Параметры (JSON)</Label>
              <Textarea value={apiParams} onChange={(e) => setApiParams(e.target.value)} rows={3} />
            </div>
          </>
        )}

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
