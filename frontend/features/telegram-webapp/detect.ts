import type { TelegramWebApp, TelegramWindow } from "./types";

/** True when Telegram injected the WebApp bridge (initData may still be empty briefly). */
export function hasTelegramWebAppBridge(win: Window = window): boolean {
  const tg = (win as TelegramWindow).Telegram?.WebApp;
  return Boolean(tg && typeof tg.ready === "function");
}

/** True when the page is running inside Telegram's Mini App WebView with launch data. */
export function isTelegramWebApp(win: Window = window): boolean {
  const tg = (win as TelegramWindow).Telegram?.WebApp;
  return Boolean(tg && typeof tg.initData === "string" && tg.initData.length > 0);
}

export function getTelegramWebApp(win: Window = window): TelegramWebApp | null {
  const tg = (win as TelegramWindow).Telegram?.WebApp;
  if (!tg || typeof tg.ready !== "function") return null;
  return tg;
}

/** Map Telegram start_param / query into an in-app path. */
export function pathFromTelegramLaunch(options: {
  startParam?: string | null;
  search?: string;
}): string | null {
  const params = new URLSearchParams(options.search || "");
  const approval = params.get("approval");
  if (approval) return `/inbox?approval=${encodeURIComponent(approval)}`;

  const start = (options.startParam || params.get("tgWebAppStartParam") || "").trim();
  if (!start) return null;
  if (start === "today" || start === "home") return "/";
  if (start === "chat") return "/chat";
  if (start === "inbox" || start === "approvals") return "/inbox";
  if (start === "tasks") return "/tasks";
  if (start.startsWith("approval_")) {
    const id = start.slice("approval_".length);
    if (id) return `/inbox?approval=${encodeURIComponent(id)}`;
  }
  if (start.startsWith("apr_")) {
    const id = start.slice("apr_".length);
    if (id) return `/inbox?approval=${encodeURIComponent(id)}`;
  }
  return null;
}
