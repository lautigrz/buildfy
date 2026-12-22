"use strict";

const DEFAULT_APP_URL = "http://127.0.0.1:8000";
const KNOWN_BUILDFY_ORIGINS = [
  "http://127.0.0.1:8000",
  "http://localhost:8000",
  "http://localhost:5173",
  "http://127.0.0.1:5173",
];

function normalizeOrigin(rawUrl) {
  try {
    const parsed = new URL(rawUrl || DEFAULT_APP_URL);
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
      return DEFAULT_APP_URL;
    }
    return parsed.origin;
  } catch {
    return DEFAULT_APP_URL;
  }
}

function buildHandoffUrl(baseUrl, handoffId) {
  const parsed = new URL(baseUrl || DEFAULT_APP_URL);
  parsed.pathname = "/";
  parsed.search = "";
  parsed.hash = "";
  if (handoffId) {
    parsed.searchParams.set("handoff", String(handoffId));
  }
  return parsed.toString();
}

async function openOrFocusBuildfy(appUrl, handoffId) {
  const targetOrigin = normalizeOrigin(appUrl);
  const candidateOrigins = Array.from(new Set([targetOrigin, ...KNOWN_BUILDFY_ORIGINS]));

  const tabs = await chrome.tabs.query({});
  let matchingTab = null;

  // Prefer exact origin match with requested appUrl first
  for (const tab of tabs) {
    if (!tab.url || typeof tab.id !== "number") continue;
    if (tab.url.startsWith(`${targetOrigin}/`) || tab.url === targetOrigin) {
      matchingTab = tab;
      break;
    }
  }

  // Fallback to any known local buildfy origin (API or Vite dev server)
  if (!matchingTab) {
    for (const tab of tabs) {
      if (!tab.url || typeof tab.id !== "number") continue;
      if (candidateOrigins.some((origin) => tab.url.startsWith(`${origin}/`) || tab.url === origin)) {
        matchingTab = tab;
        break;
      }
    }
  }

  if (matchingTab && typeof matchingTab.id === "number") {
    const tabOrigin = normalizeOrigin(matchingTab.url);
    const nextUrl = buildHandoffUrl(tabOrigin, handoffId);
    await chrome.tabs.update(matchingTab.id, { url: nextUrl, active: true });
    if (typeof matchingTab.windowId === "number") {
      try {
        await chrome.windows.update(matchingTab.windowId, { focused: true });
      } catch {
        // Ignore if window cannot be focused on this platform
      }
    }
    return { ok: true, reused: true, tabId: matchingTab.id, url: nextUrl };
  }

  const nextUrl = buildHandoffUrl(targetOrigin, handoffId);
  const createdTab = await chrome.tabs.create({ url: nextUrl, active: true });
  return { ok: true, reused: false, tabId: createdTab.id, url: nextUrl };
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (!message || message.type !== "OPEN_OR_FOCUS_BUILDFY") {
    return false;
  }

  openOrFocusBuildfy(message.appUrl, message.handoffId)
    .then((result) => sendResponse(result))
    .catch((error) => {
      sendResponse({
        ok: false,
        error: error instanceof Error ? error.message : String(error),
      });
    });

  return true;
});
