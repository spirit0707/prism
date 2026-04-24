import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { articlesApi } from "@/lib/api";
import { formatDate } from "@/lib/utils";

const STATUSES = [
  { value: "", label: "Все" },
  { value: "new", label: "new" },
  { value: "extracted", label: "extracted" },
  { value: "failed", label: "failed" },
];

const STATUS_COLORS: Record<string, "default" | "secondary" | "destructive" | "outline"> = {
  new: "secondary",
  extracted: "default",
  failed: "destructive",
  duplicate: "outline",
  rejected_lang: "outline",
  rejected_filter: "outline",
};

export function Articles() {
  const [status, setStatus] = useState<string>("");
  const [query, setQuery] = useState("");
  const articles = useQuery({
    queryKey: ["articles", status],
    queryFn: () => articlesApi.list({ status: status || undefined, limit: 100 }),
  });

  const filtered =
    articles.data?.filter((a) =>
      query ? a.title.toLowerCase().includes(query.toLowerCase()) : true
    ) ?? [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Статьи</h1>
        <p className="text-muted-foreground">Собранные материалы из RSS-источников</p>
      </div>

      <div className="flex flex-wrap gap-2">
        {STATUSES.map((s) => (
          <Button
            key={s.value || "all"}
            variant={status === s.value ? "default" : "outline"}
            size="sm"
            onClick={() => setStatus(s.value)}
          >
            {s.label}
          </Button>
        ))}
        <div className="ml-auto w-64">
          <Input
            placeholder="Поиск по заголовку…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
      </div>

      <div className="rounded-lg border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Заголовок</TableHead>
              <TableHead>Статус</TableHead>
              <TableHead>Опубликовано</TableHead>
              <TableHead>Получено</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {filtered.map((a) => (
              <TableRow key={a.id}>
                <TableCell className="font-medium">
                  <Link to={`/articles/${a.id}`} className="hover:underline">
                    {a.title}
                  </Link>
                </TableCell>
                <TableCell>
                  <Badge variant={STATUS_COLORS[a.status] ?? "outline"}>{a.status}</Badge>
                </TableCell>
                <TableCell className="text-xs">{formatDate(a.published_at)}</TableCell>
                <TableCell className="text-xs">{formatDate(a.fetched_at)}</TableCell>
              </TableRow>
            ))}
            {filtered.length === 0 && (
              <TableRow>
                <TableCell colSpan={4} className="text-center text-muted-foreground">
                  {articles.isLoading ? "Загрузка…" : "Статей пока нет"}
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}
