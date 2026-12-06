"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { redirect } from "next/navigation";
import { DashboardLayout } from "@/components/shell/dashboard-layout";
import { Spinner } from "@/components/ui/spinner";
import { Button } from "@/components/ui/button";
import { isAuthenticated, sessionUser } from "@/lib/auth/session";
import { authErrorMessage, useAuth } from "@/features/auth/use-auth";
import { getAuth } from "@/lib/api/auth";
import { useTelegramWebApp } from "@/features/telegram-webapp/telegram-webapp-provider";

export function AuthGate({ children }: { children: ReactNode }) {
  const { status, loading, logout, loginWithTelegram, refresh } = useAuth();
  const { isTelegram, ready: tgReady, initData } = useTelegramWebApp();
  const [tgError, setTgError] = useState<string | null>(null);
  const [tgTrying, setTgTrying] = useState(false);
  const [timedOut, setTimedOut] = useState(false);
  const attempted = useRef(false);

  useEffect(() => {
    if (!tgReady || !isTelegram || loading) return;
    if (isAuthenticated(status)) return;
    if (!initData) {
      setTgError(
        "Telegram did not send login data. Close this screen and open Compass from @CompassMikiasBot → Open Compass.",
      );
      return;
    }
    if (attempted.current) return;
    attempted.current = true;
    setTgTrying(true);
    setTgError(null);
    void (async () => {
      try {
        await loginWithTelegram(initData);
        const next = await getAuth();
        if (!next.authenticated) {
          throw new Error(
            "Signed in with Telegram, but the session cookie was blocked. Open Compass again from the bot.",
          );
        }
        await refresh();
      } catch (err) {
        setTgError(authErrorMessage(err));
        attempted.current = false;
      } finally {
        setTgTrying(false);
      }
    })();
  }, [tgReady, isTelegram, loading, status, initData, loginWithTelegram, refresh]);

  useEffect(() => {
    if (!isTelegram) return;
    const id = window.setTimeout(() => setTimedOut(true), 12_000);
    return () => window.clearTimeout(id);
  }, [isTelegram]);

  const showTelegramLoading =
    isTelegram &&
    !isAuthenticated(status) &&
    !tgError &&
    (!tgReady || loading || tgTrying || !!initData);

  if (showTelegramLoading) {
    return (
      <div
        className="flex min-h-dvh flex-col items-center justify-center gap-3 px-6 text-center"
        style={{ background: "#f6f5f2", color: "#16191d" }}
        aria-live="polite"
        aria-busy="true"
      >
        <Spinner />
        <p className="text-sm font-medium">Opening Compass…</p>
        <p className="max-w-xs text-xs" style={{ color: "#667085" }}>
          {timedOut
            ? "The API may be waking up. Keep this open, then tap Retry."
            : "Signing you in with Telegram."}
        </p>
        {timedOut ? (
          <Button
            variant="secondary"
            onClick={() => {
              attempted.current = false;
              setTimedOut(false);
              setTgError(null);
              void refresh();
            }}
          >
            Retry
          </Button>
        ) : null}
      </div>
    );
  }

  if (loading || !tgReady) {
    return (
      <div
        className="flex min-h-dvh items-center justify-center"
        aria-live="polite"
        aria-busy="true"
      >
        <Spinner />
      </div>
    );
  }

  if (isTelegram && tgError && !isAuthenticated(status)) {
    return (
      <div
        className="mx-auto flex min-h-dvh max-w-md flex-col items-start justify-center gap-4 px-6"
        style={{ background: "#f6f5f2", color: "#16191d" }}
      >
        <h1 className="text-lg font-semibold">Could not sign in with Telegram</h1>
        <p className="text-sm" style={{ color: "#b42318" }} role="alert">
          {tgError}
        </p>
        <p className="text-sm" style={{ color: "#667085" }}>
          Open Compass from @CompassMikiasBot (menu or Open Compass). Your Telegram id must be
          allowlisted.
        </p>
        <Button
          variant="secondary"
          onClick={() => {
            attempted.current = false;
            setTgError(null);
            setTimedOut(false);
          }}
        >
          Try again
        </Button>
      </div>
    );
  }

  if (!isAuthenticated(status)) {
    redirect("/login");
  }

  return (
    <DashboardLayout user={sessionUser(status)} onSignOut={logout}>
      {children}
    </DashboardLayout>
  );
}
