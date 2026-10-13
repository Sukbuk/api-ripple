import { Button, DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@adsk/weave-shadcn";
import { Monitor, Moon, Sun } from "lucide-react";
import { type ThemeMode, useThemeMode } from "@/theme/AppThemeProvider";

const LABELS: Record<ThemeMode, string> = {
  "light-gray-medium": "Light",
  "dark-gray-medium": "Dark",
  system: "System",
};

export default function ThemeMenu() {
  const [mode, setMode] = useThemeMode();

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="sm" aria-label="Theme">
          {mode === "dark-gray-medium" ? <Moon size={16} /> : mode === "light-gray-medium" ? <Sun size={16} /> : <Monitor size={16} />}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        {(Object.keys(LABELS) as ThemeMode[]).map((key) => (
          <DropdownMenuItem key={key} onSelect={() => setMode(key)}>
            {LABELS[key]}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
