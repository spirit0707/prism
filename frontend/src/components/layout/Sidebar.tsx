import { NavLink } from "react-router-dom";
import { FileText, LayoutDashboard, Rss, Sparkles } from "lucide-react";
import { cn } from "@/lib/utils";

const items = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/articles", label: "Статьи", icon: FileText },
  { to: "/sources", label: "Источники", icon: Rss },
];

export function Sidebar() {
  return (
    <aside className="flex w-60 flex-col border-r border-border bg-card/50 px-3 py-6">
      <div className="mb-8 flex items-center gap-2 px-3">
        <Sparkles className="h-5 w-5 text-primary" />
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
      <div className="mt-auto px-3 text-xs text-muted-foreground">
        v0.1 · Phase 1
      </div>
    </aside>
  );
}
