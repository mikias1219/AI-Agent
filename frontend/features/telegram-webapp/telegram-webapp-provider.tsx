"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { usePathname, useRouter } from "next/navigation";
import { getTelegramWebApp, isTelegramWebApp, pathFromTelegramLaunch } from "./detect";
import type { TelegramThemeParams, TelegramWebApp } from "./types";

export type TelegramWebAppContextValue = {
  isTelegram: boolean;
  ready: boolean;
  initData: string;
  startParam: string | null;
  webApp: TelegramWebApp | null;
  themeParams: TelegramThemeParams;
};

const TelegramWebAppContext = createContext<TelegramWebAppContextValue | null>(null);

function applyTheme(params: TelegramThemeParams) {
  const root = document.documentElement;
  if (params.bg_color) root.style.setProperty("--tg-bg", params.bg_color);
  if (params.text_color) root.style.setProperty("--tg-text", params.text_color);
  if (params.hint_color) root.style.setProperty("--tg-hint", params.hint_color);
  if (params.button_color) root.style.setProperty("--tg-button", params.button_color);
  if (params.button_text_color)
    root.style.setProperty("--tg-button-text", params.button_text_color);
  if (params.secondary_bg_color) {
    root.style.setProperty("--tg-secondary-bg", params.secondary_bg_color);
  }
  root.dataset.telegram = "1";
}

export function TelegramWebAppProvider({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const [isTelegram, setIsTelegram] = useState(false);
  const [initData, setInitData] = useState("");
  const [startParam, setStartParam] = useState<string | null>(null);
  const [webApp, setWebApp] = useState<TelegramWebApp | null>(null);
  const [themeParams, setThemeParams] = useState<TelegramThemeParams>({});
  const router = useRouter();
  const pathname = usePathname();
  const [routedStart, setRoutedStart] = useState(false);

  const bootstrap = useCallback(() => {
    const tg = getTelegramWebApp();
    if (!tg || !isTelegramWebApp()) {
      setReady(true);
      return;
    }
    try {
      tg.ready();
      tg.expand();
      if (tg.themeParams.bg_color && tg.setHeaderColor) {
        tg.setHeaderColor(tg.themeParams.bg_color);
      }
      if (tg.themeParams.bg_color && tg.setBackgroundColor) {
        tg.setBackgroundColor(tg.themeParams.bg_color);
      }
      applyTheme(tg.themeParams || {});
    } catch {
      /* older clients may lack expand/header APIs */
    }
    setIsTelegram(true);
    setInitData(tg.initData);
    setStartParam(tg.initDataUnsafe?.start_param ?? null);
    setWebApp(tg);
    setThemeParams(tg.themeParams || {});
    setReady(true);
  }, []);

  useEffect(() => {
    bootstrap();
    // Script may load after first paint; retry briefly.
    const timers = [50, 200, 500].map((ms) => window.setTimeout(bootstrap, ms));
    return () => timers.forEach((id) => window.clearTimeout(id));
  }, [bootstrap]);

  useEffect(() => {
    if (!ready || !isTelegram || routedStart) return;
    const target = pathFromTelegramLaunch({
      startParam,
      search: typeof window !== "undefined" ? window.location.search : "",
    });
    setRoutedStart(true);
    if (!target) return;
    const [path, query] = target.split("?");
    if (path === pathname && !query) return;
    router.replace(target);
  }, [ready, isTelegram, startParam, routedStart, router, pathname]);

  const value = useMemo(
    () => ({ isTelegram, ready, initData, startParam, webApp, themeParams }),
    [isTelegram, ready, initData, startParam, webApp, themeParams],
  );

  return <TelegramWebAppContext.Provider value={value}>{children}</TelegramWebAppContext.Provider>;
}

export function useTelegramWebApp(): TelegramWebAppContextValue {
  const ctx = useContext(TelegramWebAppContext);
  if (!ctx) {
    throw new Error("useTelegramWebApp must be used within TelegramWebAppProvider");
  }
  return ctx;
}

/** Safe for components that may render outside the provider in tests. */
export function useOptionalTelegramWebApp(): TelegramWebAppContextValue | null {
  return useContext(TelegramWebAppContext);
}
