"use client";

import type { ReactNode } from "react";
import { AuthProvider } from "@/features/auth/use-auth";
import { DensityProvider } from "@/features/appearance/density-provider";
import { ThemeProvider } from "@/features/appearance/theme-provider";
import { TelegramWebAppProvider } from "@/features/telegram-webapp/telegram-webapp-provider";

export function Providers({ children }: { children: ReactNode }) {
  return (
    <ThemeProvider>
      <DensityProvider>
        <TelegramWebAppProvider>
          <AuthProvider>{children}</AuthProvider>
        </TelegramWebAppProvider>
      </DensityProvider>
    </ThemeProvider>
  );
}
