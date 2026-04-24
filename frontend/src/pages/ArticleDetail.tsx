import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, ExternalLink } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { articlesApi } from "@/lib/api";
import { formatDate } from "@/lib/utils";

export function ArticleDetail() {
  const { id } = useParams<{ id: string }>();
  const article = useQuery({
    queryKey: ["article", id],
    queryFn: () => articlesApi.get(Number(id)),
    enabled: !!id,
  });

  if (article.isLoading) return <div className="text-muted-foreground">Загрузка…</div>;
  if (article.error || !article.data)
    return <div className="text-destructive">Не найдено</div>;

  const a = article.data;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <Button variant="ghost" size="sm" asChild>
          <Link to="/articles">
            <ArrowLeft className="mr-2 h-4 w-4" />
            К списку
          </Link>
        </Button>
        <Button variant="outline" size="sm" asChild>
          <a href={a.url} target="_blank" rel="noreferrer">
            Открыть оригинал
            <ExternalLink className="ml-2 h-4 w-4" />
          </a>
        </Button>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-2xl">{a.title}</CardTitle>
          <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
            <Badge variant="outline">{a.status}</Badge>
            <span>·</span>
            <span>{formatDate(a.published_at)}</span>
            {a.language && (
              <>
                <span>·</span>
                <span>{a.language}</span>
              </>
            )}
          </div>
        </CardHeader>
        <CardContent>
          {a.error_message && (
            <div className="mb-4 rounded-md border border-destructive/30 bg-destructive/10 p-3 text-sm text-destructive">
              {a.error_message}
            </div>
          )}
          <article className="prose prose-invert max-w-none whitespace-pre-wrap text-sm leading-relaxed">
            {a.content_clean ?? a.content_raw ?? "Содержимое не извлечено"}
          </article>
        </CardContent>
      </Card>
    </div>
  );
}
