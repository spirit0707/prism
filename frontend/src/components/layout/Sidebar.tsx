import { NavLink } from "react-router-dom";
import {
  ClipboardCheck,
  Download,
  FileText,
  Settings as SettingsIcon,
  LayoutDashboard,
  MessageSquareText,
  Upload,
  Search,
  Sparkles,
  Tags,
  Database,
} from "lucide-react";
import { cn } from "@/lib/utils";

const items = [
  { to: "/", label: "Дашборд", icon: LayoutDashboard },
  { to: "/articles", label: "Документы", icon: FileText },
  { to: "/review", label: "Ревью", icon: ClipboardCheck },
  { to: "/search", label: "Поиск", icon: Search },
  { to: "/assistant", label: "Ассистент", icon: Sparkles },
  { to: "/import", label: "Импорт", icon: Upload },
  { to: "/export", label: "Экспорт", icon: Download },
  { to: "/sources", label: "Источники", icon: Database },
  { to: "/taxonomy", label: "Рубрики", icon: Tags },
  { to: "/prompts", label: "Промпты", icon: MessageSquareText },
  { to: "/settings", label: "Настройки", icon: SettingsIcon },
];

export function Sidebar() {
  return (
    <aside className="flex w-60 flex-col border-r border-border bg-card/50 px-3 py-6">
      <div className="mb-8 flex items-center gap-2 px-3">
        <span className="text-lg font-semibold tracking-tight">Prism</span>
      </div>
      <nav className="flex flex-col gap-1">
        {items.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            className={({ isActive }) =>
              cn(
                "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                isActive
                  ? "bg-secondary text-secondary-foreground"
                  : "text-muted-foreground hover:bg-secondary/60 hover:text-foreground"
              )
            }
          >
            <Icon className="h-4 w-4" />
            {label}
          </NavLink>
        ))}
      </nav>
    </aside>
  );
}
