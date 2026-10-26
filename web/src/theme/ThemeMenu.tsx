import {
  Button,
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuTrigger,
} from "@adsk/weave-shadcn";
import { Monitor, Moon, Sun } from "lucide-react";
import AppearanceSettings from "@/theme/AppearanceSettings";
import { useThemePrefs } from "@/theme/AppThemeProvider";

export default function ThemeMenu() {
  const { prefs } = useThemePrefs();

  const triggerIcon =
    prefs.appearance === "dark" ? (
      <Moon size={16} />
    ) : prefs.appearance === "light" ? (
      <Sun size={16} />
    ) : (
      <Monitor size={16} />
    );

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="sm" aria-label="Theme and density">
          {triggerIcon}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-56 p-3">
        <AppearanceSettings compact />
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
