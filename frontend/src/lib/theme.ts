export type ThemePreference = "light" | "dark" | "system";

const THEME_STORAGE_KEY = "buildfy-theme";

function isBrowser(): boolean {
  return typeof window !== "undefined" && typeof document !== "undefined";
}

/**
 * Reads the persisted theme preference; buildfy uses a light-only neutral palette.
 */
export function getThemePreference(): ThemePreference {
  return "light";
}

/**
 * Resolves any preference to "light" (dark mode is intentionally disabled).
 */
export function resolveTheme(_pref: ThemePreference): "light" | "dark" {
  return "light";
}

/**
 * Ensures light mode is applied onto document.documentElement regardless of OS preference.
 */
export function applyTheme(_pref: ThemePreference = "light"): "light" | "dark" {
  if (!isBrowser()) {
    return "light";
  }

  const root = document.documentElement;
  root.classList.remove("dark");
  root.style.colorScheme = "light";
  return "light";
}

/**
 * Persists "light" preference and applies light mode.
 */
export function setThemePreference(_pref: ThemePreference): void {
  if (isBrowser()) {
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, "light");
    } catch {
      // Ignore storage access errors (e.g. private browsing restrictions).
    }
  }

  applyTheme("light");
}

/**
 * Initializes the light-only theme on document startup.
 */
export function initTheme(): () => void {
  applyTheme("light");
  return () => {};
}
