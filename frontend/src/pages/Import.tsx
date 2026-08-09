import { useCallback, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { FileUp, Upload } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { documentsApi } from "@/lib/api";

const CONTENT_TYPES = [
  { value: "document", label: "Документ" },
  { value: "news", label: "Новость" },
  { value: "report", label: "Отчёт" },
  { value: "post", label: "Пост" },
  { value: "transcript", label: "Транскрипт" },
  { value: "legal", label: "Юридический" },
  { value: "other", label: "Другое" },
];

function ContentTypeSelect({
  value,
  onChange,
}: {
  value: string;
  onChange: (v: string) => void;
}) {
  return (
    <div className="space-y-2">
      <Label>Тип содержимого</Label>
      <select
        className="flex h-9 w-full rounded-md border border-input bg-transparent px-3 text-sm"
        value={value}
        onChange={(e) => onChange(e.target.value)}
      >
        {CONTENT_TYPES.map((t) => (
          <option key={t.value} value={t.value}>
            {t.label}
          </option>
        ))}
      </select>
    </div>
  );
}

export function Import() {
  const navigate = useNavigate();
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [contentType, setContentType] = useState("document");
  const [pasteTitle, setPasteTitle] = useState("");
  const [pasteText, setPasteText] = useState("");

  const upload = useMutation({
    mutationFn: () => {
      if (!file) throw new Error("Выберите файл");
      return documentsApi.importFile(file, { title: title || undefined, content_type: contentType });
    },
    onSuccess: (data) => {
      toast.success("Документ импортирован, запущена обработка");
      navigate(`/articles/${data.article_id}`);
    },
    onError: (e: any) =>
      toast.error(e.response?.data?.detail || e.message || "Не удалось импортировать"),
  });

  const paste = useMutation({
    mutationFn: () =>
      documentsApi.createText({
        title: pasteTitle.trim(),
        text: pasteText,
        content_type: contentType,
      }),
    onSuccess: (data) => {
      toast.success("Документ создан");
      navigate(`/articles/${data.article_id}`);
    },
    onError: (e: any) => toast.error(e.response?.data?.detail || e.message || "Ошибка"),
  });

  const onDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    const f = e.dataTransfer.files[0];
    if (f) setFile(f);
  }, []);

  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <h1 className="text-3xl font-bold tracking-tight">Импорт</h1>
        <p className="text-muted-foreground">
          Загрузите TXT, MD, PDF или DOCX — документ пройдёт тот же пайплайн разметки
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Upload className="h-5 w-5" />
              Файл
            </CardTitle>
            <CardDescription>PDF без OCR: извлекается только встроенный текст</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div
              className="flex min-h-[140px] cursor-pointer flex-col items-center justify-center rounded-lg border border-dashed bg-muted/30 p-6 text-center text-sm text-muted-foreground"
              onDragOver={(e) => e.preventDefault()}
              onDrop={onDrop}
              onClick={() => document.getElementById("file-input")?.click()}
            >
              <FileUp className="mb-2 h-8 w-8" />
              {file ? (
                <span className="font-medium text-foreground">{file.name}</span>
              ) : (
                <span>Перетащите файл или нажмите для выбора</span>
              )}
              <input
                id="file-input"
                type="file"
                className="hidden"
                accept=".txt,.md,.markdown,.pdf,.docx,.doc"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="title">Название (опционально)</Label>
              <Input id="title" value={title} onChange={(e) => setTitle(e.target.value)} />
            </div>
            <ContentTypeSelect value={contentType} onChange={setContentType} />
            <Button className="w-full" disabled={!file || upload.isPending} onClick={() => upload.mutate()}>
              Импортировать
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Вставить текст</CardTitle>
            <CardDescription>Без файла — сразу в пайплайн фильтрации и разметки</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="paste-title">Название</Label>
              <Input
                id="paste-title"
                value={pasteTitle}
                onChange={(e) => setPasteTitle(e.target.value)}
                required
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="paste-text">Текст</Label>
              <Textarea
                id="paste-text"
                rows={8}
                value={pasteText}
                onChange={(e) => setPasteText(e.target.value)}
                placeholder="Вставьте содержимое документа…"
              />
            </div>
            <ContentTypeSelect value={contentType} onChange={setContentType} />
            <Button
              className="w-full"
              variant="secondary"
              disabled={!pasteTitle.trim() || !pasteText.trim() || paste.isPending}
              onClick={() => paste.mutate()}
            >
              Создать документ
            </Button>
          </CardContent>
        </Card>
      </div>

      <p className="text-sm text-muted-foreground">
        Источники сбора (RSS, web, API) настраиваются на{" "}
        <Link to="/sources" className="text-primary underline-offset-4 hover:underline">
          странице источников
        </Link>
        .
      </p>
    </div>
  );
}
