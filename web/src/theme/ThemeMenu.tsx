import {
  Button,
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@adsk/weave-shadcn";
import type { Density } from "@adsk/weave-shadcn";
import { Monitor, Moon, Palette, Sun } from "lucide-react";
import { useThemePrefs } from "@/theme/AppThemeProvider";
import type { AppearanceMode, DarkColorPalette } from "@/theme/themePrefs";

const APPEARANCE_OPTIONS: { value: AppearanceMode; label: string }[] = [
  { value: "light", label: "Light" },
  { value: "dark", label: "Dark" },
  { value: "system", label: "System" },
];

const COLOR_OPTIONS: { value: DarkColorPalette; label: string }[] = [
  { value: "gray", label: "Gray" },
  { value: "blue", label: "Blue" },
];

const DENSITY_OPTIONS: { value: Density; label: string }[] = [
  { value: "low", label: "Comfortable" },
  { value: "medium", label: "Default" },
  { value: "high", label: "Compact" },
];

export default function ThemeMenu() {
  const { prefs, setAppearance, setDarkColor, setDensity } = useThemePrefs();
  const darkColorsAvailable =
    prefs.appearance === "dark" || prefs.appearance === "system";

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
      <DropdownMenuContent align="end" className="w-52">
        <DropdownMenuLabel className="flex items-center gap-2">
          <Palette className="size-3.5" aria-hidden />
          Appearance
        </DropdownMenuLabel>
        <DropdownMenuRadioGroup
          value={prefs.appearance}
          onValueChange={(value) => setAppearance(value as AppearanceMode)}
        >
          {APPEARANCE_OPTIONS.map((opt) => (
            <DropdownMenuRadioItem key={opt.value} value={opt.value}>
              {opt.label}
            </DropdownMenuRadioItem>
          ))}
        </DropdownMenuRadioGroup>
        <DropdownMenuSeparator />
        <DropdownMenuLabel>Color</DropdownMenuLabel>
        <DropdownMenuRadioGroup
          value={prefs.darkColor}
          onValueChange={(value) => setDarkColor(value as DarkColorPalette)}
        >
          {COLOR_OPTIONS.map((opt) => (
            <DropdownMenuRadioItem
              key={opt.value}
              value={opt.value}
              disabled={!darkColorsAvailable}
            >
              {opt.label}
            </DropdownMenuRadioItem>
          ))}
        </DropdownMenuRadioGroup>
        {!darkColorsAvailable ? (
          <p className="px-2 pb-1 text-xs text-[var(--foreground-muted)]">
            Blue palette applies in dark mode.
          </p>
        ) : null}
        <DropdownMenuSeparator />
        <DropdownMenuLabel>Density</DropdownMenuLabel>
        <DropdownMenuRadioGroup
          value={prefs.density}
          onValueChange={(value) => setDensity(value as Density)}
        >
          {DENSITY_OPTIONS.map((opt) => (
            <DropdownMenuRadioItem key={opt.value} value={opt.value}>
              {opt.label}
            </DropdownMenuRadioItem>
          ))}
        </DropdownMenuRadioGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
