import {
  FormControl,
  RadioGroup,
  RadioGroupItem,
  Stack,
  Typography,
} from "@adsk/weave-shadcn";
import type { Density } from "@adsk/weave-shadcn";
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

type Props = { compact?: boolean };

export default function AppearanceSettings({ compact = false }: Props) {
  const { prefs, setAppearance, setDarkColor, setDensity } = useThemePrefs();
  const darkColorsAvailable = prefs.appearance === "dark" || prefs.appearance === "system";

  return (
    <Stack gap="lg" className={compact ? "" : "pt-4"}>
      <FormControl label="Appearance">
        <RadioGroup
          value={prefs.appearance}
          onValueChange={(value) => setAppearance(value as AppearanceMode)}
          className="gap-2"
        >
          {APPEARANCE_OPTIONS.map((opt) => (
            <label key={opt.value} className="flex items-center gap-2 text-sm">
              <RadioGroupItem value={opt.value} />
              {opt.label}
            </label>
          ))}
        </RadioGroup>
      </FormControl>
      <FormControl
        label="Dark color palette"
        helperText={darkColorsAvailable ? undefined : "Applies when using dark or system (dark) appearance."}
      >
        <RadioGroup
          value={prefs.darkColor}
          onValueChange={(value) => setDarkColor(value as DarkColorPalette)}
          className="gap-2"
          disabled={!darkColorsAvailable}
        >
          {COLOR_OPTIONS.map((opt) => (
            <label key={opt.value} className="flex items-center gap-2 text-sm">
              <RadioGroupItem value={opt.value} disabled={!darkColorsAvailable} />
              {opt.label}
            </label>
          ))}
        </RadioGroup>
      </FormControl>
      <FormControl label="Density">
        <RadioGroup
          value={prefs.density}
          onValueChange={(value) => setDensity(value as Density)}
          className="gap-2"
        >
          {DENSITY_OPTIONS.map((opt) => (
            <label key={opt.value} className="flex items-center gap-2 text-sm">
              <RadioGroupItem value={opt.value} />
              {opt.label}
            </label>
          ))}
        </RadioGroup>
      </FormControl>
      {!compact ? (
        <Typography variant="caption" className="text-[var(--foreground-muted)]">
          Same options as the theme control in the top bar. Saved to this browser and synced via UI preferences.
        </Typography>
      ) : null}
    </Stack>
  );
}
