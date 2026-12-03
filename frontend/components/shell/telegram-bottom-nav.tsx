"use client";

import type { ComponentType } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Inbox, ListChecks, MessageSquare, MoreHorizontal, Sun } from "lucide-react";
import { TELEGRAM_BOTTOM_NAV, isTelegramNavActive } from "./nav";

type IconType = ComponentType<{ className?: string; "aria-hidden"?: boolean }>;

const ICONS: Record<string, IconType> = {
  "/": Sun,
  "/chat": MessageSquare,
  "/inbox": Inbox,
  "/tasks": ListChecks,
  "/agent": MoreHorizontal,
};

/**
 * Telegram Mini App bar: Today, Chat, Inbox, Tasks, More (Agent hub for the rest).
 */
export function TelegramBottomNav() {
  const pathname = usePathname();

  return (
    <nav
      aria-label="Telegram"
      className="fixed inset-x-0 bottom-0 z-50 border-t border-[var(--border)] bg-[color-mix(in_srgb,var(--tg-secondary-bg,var(--surface))_92%,transparent)] backdrop-blur-md"
      style={{ paddingBottom: "env(safe-area-inset-bottom)" }}
    >
      <ul className="grid grid-cols-5" style={{ minHeight: "var(--bottom-nav-height)" }}>
        {TELEGRAM_BOTTOM_NAV.map((item) => {
          const active = isTelegramNavActive(pathname, item.href);
          const Icon = ICONS[item.href] ?? Sun;
          return (
            <li key={item.href} className="min-w-0">
              <Link
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={`relative flex h-full min-h-[48px] flex-col items-center justify-center gap-0.5 px-1 text-[length:var(--text-caption)] leading-4 font-medium transition-colors duration-150 active:bg-[var(--pressed)] ${
                  active ? "text-[var(--accent-strong)]" : "text-[var(--muted)]"
                }`}
              >
                <span
                  aria-hidden
                  className={`absolute top-0 h-[3px] w-8 rounded-b-full bg-[var(--accent)] transition-opacity duration-150 ${active ? "opacity-100" : "opacity-0"}`}
                />
                <Icon className="h-5 w-5" aria-hidden />
                <span className="truncate">{item.label}</span>
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
