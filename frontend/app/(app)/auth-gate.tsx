"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { redirect } from "next/navigation";
import { DashboardLayout } from "@/components/shell/dashboard-layout";
import { Spinner } from "@/components/ui/spinner";
import { Button } from "@/components/ui/button";
import { isAuthenticated, sessionUser } from "@/lib/auth/session";
import { authErrorMessage, useAuth } from "@/features/auth/use-auth";
import { useTelegramWebApp } from "@/features/telegram-webapp/telegram-webapp-provider";

export function AuthGate({ children }: { children: ReactNode }) {
  const { status, loading, logout, loginWithTelegram } = useAuth();
  const { isTelegram, ready: tgReady, initData } = useTelegramWebApp();
  const [tgError, setTgError] = useState<string | null>(null);
  const [tgTrying, setTgTrying] = useState(false);
  const attempted = useRef(false);

  useEffect(() => {
    if (!tgReady || !isTelegram || loading) return;
    if (isAuthenticated(status)) return;
    if (!initData || attempted.current) return;
    attempted.current = true;
    setTgTrying(true);
    setTgError(null);
    void loginWithTelegram(initData)
      .catch((err) => {
        setTgError(authErrorMessage(err));
        attempted.current = false;
      })
      .finally(() => setTgTrying(false));
  }, [tgReady, isTelegram, loading, status, initData, loginWithTelegram]);

  if (loading || !tgReady || (isTelegram && (tgTrying || (!isAuthenticated(status) && !tgError)))) {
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
      <div className="mx-auto flex min-h-dvh max-w-md flex-col items-start justify-center gap-4 px-6">
        <h1 className="text-lg font-semibold text-[var(--ink)]">Could not sign in with Telegram</h1>
        <p className="text-sm text-[var(--danger)]" role="alert">
          {tgError}
        </p>
        <p className="text-sm text-[var(--muted)]">
          Open Compass from the bot menu, or add your Telegram chat id under Connections on the
          website.
        </p>
        <Button
          variant="secondary"
          onClick={() => {
            attempted.current = false;
            setTgError(null);
            if (initData) {
              attempted.current = true;
              setTgTrying(true);
              void loginWithTelegram(initData)
                .catch((err) => {
                  setTgError(authErrorMessage(err));
                  attempted.current = false;
                })
                .finally(() => setTgTrying(false));
            }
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
