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
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { sourcesApi, type Source } from "@/lib/api";
import { formatDate } from "@/lib/utils";

export function Sources() {
  const qc = useQueryClient();
  const sources = useQuery({ queryKey: ["sources"], queryFn: sourcesApi.list });
  const [open, setOpen] = useState(false);

  const fetchAll = useMutation({
    mutationFn: sourcesApi.fetchAll,
    onSuccess: () => toast.success("Сбор по всем источникам запущен"),
    onError: (e: any) => toast.error(`Ошибка: ${e.message}`),
  });

  const fetchOne = useMutation({
    mutationFn: (id: number) => sourcesApi.fetch(id),
    onSuccess: () => toast.success("Сбор запущен"),
    onError: (e: any) => toast.error(`Ошибка: ${e.message}`),
  });

  const remove = useMutation({
    mutationFn: (id: number) => sourcesApi.remove(id),
    onSuccess: () => {
      toast.success("Источник удалён");
      qc.invalidateQueries({ queryKey: ["sources"] });
    },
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
          <p className="text-muted-foreground">RSS-фиды для автоматического сбора</p>
        </div>
        <div className="flex gap-2">
          <Button
            variant="outline"
            onClick={() => fetchAll.mutate()}
            disabled={fetchAll.isPending}
          >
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
            <DialogContent>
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
              <TableHead>URL</TableHead>
              <TableHead>Активен</TableHead>
              <TableHead>Последний fetch</TableHead>
              <TableHead>Ошибка</TableHead>
              <TableHead className="text-right">Действия</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {sources.data?.map((s: Source) => (
              <TableRow key={s.id}>
                <TableCell className="font-medium">{s.name}</TableCell>
                <TableCell className="max-w-[280px] truncate text-xs text-muted-foreground">
                  {s.url}
                </TableCell>
                <TableCell>
                  <Switch
                    checked={s.enabled}
                    onCheckedChange={(checked) =>
                      toggle.mutate({ id: s.id, enabled: checked })
                    }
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
                  <Button
                    size="icon"
                    variant="ghost"
                    onClick={() => fetchOne.mutate(s.id)}
                    title="Собрать сейчас"
                  >
                    <RefreshCw className="h-4 w-4" />
                  </Button>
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
                </TableCell>
              </TableRow>
            ))}
            {sources.data?.length === 0 && (
              <TableRow>
                <TableCell colSpan={6} className="text-center text-muted-foreground">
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
  const [url, setUrl] = useState("");

  const create = useMutation({
    mutationFn: () => sourcesApi.create({ name, url }),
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
        <DialogTitle>Новый RSS-источник</DialogTitle>
        <DialogDescription>Введи название и URL feed'а</DialogDescription>
      </DialogHeader>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          create.mutate();
        }}
      >
        <div className="space-y-2">
          <Label htmlFor="name">Название</Label>
          <Input
            id="name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Meduza"
            required
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="url">URL</Label>
          <Input
            id="url"
            type="url"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://example.com/rss"
            required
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
