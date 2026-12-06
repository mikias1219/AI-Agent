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
import {
  getTelegramWebApp,
  hasTelegramWebAppBridge,
  isTelegramWebApp,
  pathFromTelegramLaunch,
} from "./detect";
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

function applyTelegramShell(params: TelegramThemeParams) {
  const root = document.documentElement;
  // Keep Compass readable in Telegram: force a light shell instead of a black WebView.
  root.dataset.telegram = "1";
  root.dataset.theme = "light";
  root.style.setProperty("--tg-bg", params.bg_color || "#f6f5f2");
  root.style.setProperty("--tg-text", params.text_color || "#16191d");
  root.style.setProperty("--tg-hint", params.hint_color || "#667085");
  root.style.setProperty("--tg-button", params.button_color || "#1f4e79");
  root.style.setProperty("--tg-button-text", params.button_text_color || "#ffffff");
  root.style.setProperty("--tg-secondary-bg", params.secondary_bg_color || "#ffffff");
  document.body.style.background = "#f6f5f2";
  document.body.style.color = "#16191d";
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
    if (!tg) {
      return false;
    }

    const launched = isTelegramWebApp();
    try {
      tg.ready();
      tg.expand();
      applyTelegramShell(tg.themeParams || {});
      // Prefer a light header so the first paint is not a black sheet.
      if (tg.setHeaderColor) tg.setHeaderColor("#f6f5f2");
      if (tg.setBackgroundColor) tg.setBackgroundColor("#f6f5f2");
    } catch {
      /* older clients may lack expand/header APIs */
    }

    if (launched || hasTelegramWebAppBridge()) {
      setIsTelegram(true);
      setWebApp(tg);
      setThemeParams(tg.themeParams || {});
      if (tg.initData) setInitData(tg.initData);
      setStartParam(tg.initDataUnsafe?.start_param ?? null);
    }

    if (launched) {
      setReady(true);
      return true;
    }
    return false;
  }, []);

  useEffect(() => {
    if (bootstrap()) return;
    const delays = [50, 150, 300, 600, 1000, 1800, 3000];
    const timers = delays.map((ms) =>
      window.setTimeout(() => {
        if (bootstrap()) return;
        if (ms === delays[delays.length - 1]) {
          // Outside Telegram, or bridge never appeared with initData.
          if (hasTelegramWebAppBridge()) {
            setIsTelegram(true);
            const tg = getTelegramWebApp();
            if (tg) {
              setWebApp(tg);
              setInitData(tg.initData || "");
              setStartParam(tg.initDataUnsafe?.start_param ?? null);
              applyTelegramShell(tg.themeParams || {});
            }
          }
          setReady(true);
        }
      }, ms),
    );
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
