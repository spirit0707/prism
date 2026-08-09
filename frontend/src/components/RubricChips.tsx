import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import type { ArticleRubric, Rubric } from "@/lib/api";
import { X } from "lucide-react";

function chipStyle(color: string | null | undefined): React.CSSProperties {
  if (!color) return {};
  return { boxShadow: `inset 3px 0 0 ${color}` };
}

function sourceVariant(source: string): "secondary" | "default" | "outline" {
  if (source === "human") return "default";
  if (source === "llm") return "secondary";
  return "outline";
}

function sourceLabel(source: string): string {
  if (source === "human") return "Человек";
  if (source === "llm") return "LLM";
  if (source === "retrieval_candidate") return "Кандидат";
  return source;
}

export function ArticleRubricList({
  rubrics,
  showCandidates = true,
  onRemoveHuman,
}: {
  rubrics: ArticleRubric[];
  showCandidates?: boolean;
  onRemoveHuman?: (rubric_id: number) => void;
}) {
  const filtered = showCandidates
    ? rubrics
    : rubrics.filter((r) => r.source !== "retrieval_candidate");

  if (filtered.length === 0) {
    return <div className="text-xs text-muted-foreground">—</div>;
  }

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {filtered.map((r) => (
        <span
          key={`${r.source}-${r.rubric_id}`}
          className={cn(
            "inline-flex items-center gap-1 rounded-md border bg-background px-2 py-0.5 text-xs",
            r.source === "retrieval_candidate" && "opacity-60",
          )}
          style={chipStyle(r.color)}
          title={
            r.confidence != null
              ? `${sourceLabel(r.source)} · уверенность ${r.confidence.toFixed(2)}`
              : sourceLabel(r.source)
          }
        >
          <span className="font-medium">{r.name}</span>
          {r.confidence != null && (
            <span className="tabular-nums text-muted-foreground">
              {(r.confidence * 100).toFixed(0)}%
            </span>
          )}
          <Badge variant={sourceVariant(r.source)} className="h-4 px-1 text-[10px]">
            {sourceLabel(r.source)}
          </Badge>
          {r.source === "human" && onRemoveHuman && (
            <button
              type="button"
              className="-mr-1 ml-0.5 text-muted-foreground hover:text-destructive"
              onClick={() => onRemoveHuman(r.rubric_id)}
              title="Снять метку"
            >
              <X className="h-3 w-3" />
            </button>
          )}
        </span>
      ))}
    </div>
  );
}

/**
 * Редактор human-меток: чипы по всем рубрикам, выбранные — выделены.
 * Клик переключает выбор. Хоткеи 1–9 обрабатываются в родительском компоненте.
 */
export function RubricMultiSelect({
  allRubrics,
  selectedIds,
  onToggle,
  onClear,
}: {
  allRubrics: Rubric[];
  selectedIds: Set<number>;
  onToggle: (rubric_id: number) => void;
  onClear?: () => void;
}) {
  const sorted = allRubrics
    .slice()
    .sort((a, b) => a.sort_order - b.sort_order || a.id - b.id);

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-1.5">
        {sorted.map((r, idx) => {
          const selected = selectedIds.has(r.id);
          const hotkey = idx < 9 ? String(idx + 1) : null;
          return (
            <button
              key={r.id}
              type="button"
              onClick={() => onToggle(r.id)}
              className={cn(
                "inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-xs transition-colors",
                selected
                  ? "border-primary bg-primary/10 text-foreground"
                  : "bg-background text-muted-foreground hover:bg-accent hover:text-foreground",
              )}
              style={chipStyle(r.color)}
              title={r.description ?? r.name}
            >
              {hotkey && (
                <kbd className="rounded border bg-background px-1 text-[10px] leading-none text-muted-foreground">
                  {hotkey}
                </kbd>
              )}
              <span className="font-medium">{r.name}</span>
            </button>
          );
        })}
        {onClear && selectedIds.size > 0 && (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="h-7 px-2 text-xs text-muted-foreground"
            onClick={onClear}
          >
            Очистить
          </Button>
        )}
      </div>
      <div className="text-xs text-muted-foreground">
        Выбрано: {selectedIds.size}. Клавиши <kbd className="rounded border bg-background px-1">1</kbd>–
        <kbd className="rounded border bg-background px-1">9</kbd> переключают выбор.
      </div>
    </div>
  );
}
