export type ThemePreference = "light" | "dark" | "system";

const THEME_STORAGE_KEY = "buildfy-theme";
const DARK_MEDIA_QUERY = "(prefers-color-scheme: dark)";

function isBrowser(): boolean {
  return typeof window !== "undefined" && typeof document !== "undefined";
}

function isThemePreference(value: string | null): value is ThemePreference {
  return value === "light" || value === "dark" || value === "system";
}

/**
 * Reads the persisted theme preference from localStorage, defaulting to "system".
 */
export function getThemePreference(): ThemePreference {
  if (!isBrowser()) {
    return "system";
  }

  try {
    const stored = window.localStorage.getItem(THEME_STORAGE_KEY);
    return isThemePreference(stored) ? stored : "system";
  } catch {
    return "system";
  }
}

/**
 * Resolves a theme preference ("light" | "dark" | "system") to a concrete theme.
 */
export function resolveTheme(pref: ThemePreference): "light" | "dark" {
  if (pref === "light" || pref === "dark") {
    return pref;
  }

  if (!isBrowser() || typeof window.matchMedia !== "function") {
    return "light";
  }

  return window.matchMedia(DARK_MEDIA_QUERY).matches ? "dark" : "light";
}

/**
 * Applies the resolved theme class and color-scheme onto document.documentElement.
 */
export function applyTheme(pref: ThemePreference): "light" | "dark" {
  const resolved = resolveTheme(pref);

  if (!isBrowser()) {
    return resolved;
  }

  const root = document.documentElement;
  root.classList.toggle("dark", resolved === "dark");
  root.style.colorScheme = resolved;
  return resolved;
}

/**
 * Persists the theme preference and immediately applies it to the document.
 */
export function setThemePreference(pref: ThemePreference): void {
  if (isBrowser()) {
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, pref);
    } catch {
      // Ignore storage access errors (e.g. private browsing restrictions).
    }
  }

  applyTheme(pref);
}

/**
 * Initializes the document theme from storage and subscribes to system theme changes.
 */
export function initTheme(): () => void {
  applyTheme(getThemePreference());

  if (!isBrowser() || typeof window.matchMedia !== "function") {
    return () => {};
  }

  const mediaQuery = window.matchMedia(DARK_MEDIA_QUERY);
  const handleChange = () => {
    if (getThemePreference() === "system") {
      applyTheme("system");
    }
  };

  mediaQuery.addEventListener("change", handleChange);
  return () => {
    mediaQuery.removeEventListener("change", handleChange);
  };
}
