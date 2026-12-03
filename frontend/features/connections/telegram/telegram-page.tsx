"use client";

import { useState } from "react";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Pagination } from "@/components/ui/pagination";
import { Spinner } from "@/components/ui/spinner";
import { paginate } from "@/lib/pagination";
import { formatWhen, telegramEventDetail, telegramEventLabel } from "../format";
import { TelegramControls } from "./telegram-controls";
import { TelegramStatusPanel } from "./telegram-status-panel";
import { useTelegram } from "./use-telegram";

const PAGE_SIZE = 8;

export function TelegramPage() {
  const { status, activity, loading, error, refresh } = useTelegram();
  const [page, setPage] = useState(1);
  const pageCount = Math.max(1, Math.ceil(activity.length / PAGE_SIZE));
  const safePage = Math.min(page, pageCount);
  const paged = paginate(activity, safePage, PAGE_SIZE);

  return (
    <div className="mx-auto flex w-full max-w-5xl flex-col gap-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <Link
            href="/connections"
            className="text-xs font-medium text-[var(--accent)] hover:underline"
          >
            All channels
          </Link>
          <h1
            className="mt-2 text-2xl font-semibold tracking-tight text-[var(--ink)]"
            style={{ fontFamily: "var(--font-display)" }}
          >
            Telegram
          </h1>
          <p className="mt-2 max-w-xl text-sm text-[var(--muted)]">
            Chat and push notifications stay on the bot; the full Compass UI opens as a Telegram
            Mini App from the menu button.
          </p>
        </div>
        <Button variant="secondary" size="sm" onClick={() => void refresh()} disabled={loading}>
          Refresh
        </Button>
      </header>

      {error ? (
        <div className="flex flex-col items-start gap-3">
          <p className="text-sm text-[var(--danger)]" role="alert">
            {error}
          </p>
          <Button variant="secondary" size="sm" onClick={() => void refresh({ initial: !status })}>
            Try again
          </Button>
        </div>
      ) : null}

      {loading && !status ? (
        <div className="flex items-center justify-center gap-2 py-16 text-sm text-[var(--muted)]">
          <Spinner size="sm" />
          Loading Telegram…
        </div>
      ) : null}

      {status ? <TelegramStatusPanel status={status} /> : null}

      {status ? (
        <section className="flex flex-col gap-3">
          <h2 className="text-base font-semibold text-[var(--ink)]">Controls</h2>
          <TelegramControls status={status} onChanged={() => void refresh()} />
        </section>
      ) : null}

      {status ? (
        <>
          <section className="flex flex-col gap-3">
            <div>
              <h2 className="text-base font-semibold text-[var(--ink)]">How it helps you</h2>
            </div>
            <ul className="list-disc space-y-2 pl-5 text-sm text-[var(--muted)]">
              <li>Answers questions in Telegram the same way as Chat</li>
              <li>Opens the full dashboard (Today, Chat, Inbox, Tasks, Settings) as a Mini App</li>
              <li>Can check Important email and upcoming calendar when Google is connected</li>
              <li>
                Write actions still need your approval — Approve/Deny in chat or in the Mini App
              </li>
              <li>
                Stays quiet on casual &quot;ok / thanks&quot;; replies when you ask for something
              </li>
            </ul>
          </section>
          <section className="flex flex-col gap-3">
            <div>
              <h2 className="text-base font-semibold text-[var(--ink)]">Mini App setup</h2>
            </div>
            <ol className="list-decimal space-y-2 pl-5 text-sm text-[var(--muted)]">
              <li>
                Deploy the Next.js app on HTTPS and set{" "}
                <code className="text-[var(--ink)]">TELEGRAM_MINIAPP_URL</code> (same value as{" "}
                <code className="text-[var(--ink)]">FRONTEND_ORIGIN</code> is fine)
              </li>
              <li>
                Put your Telegram user/chat id in{" "}
                <code className="text-[var(--ink)]">TELEGRAM_ALLOWED_CHAT_IDS</code>
              </li>
              <li>
                Start the bot — it sets the chat menu button to the Mini App. In BotFather you can
                also set Menu Button → Web App to that HTTPS URL
              </li>
              <li>
                Open the bot
                {status.username ? (
                  <>
                    {" "}
                    (
                    <a
                      href={`https://t.me/${status.username}`}
                      className="font-medium text-[var(--accent)] hover:underline"
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      @{status.username}
                    </a>
                    )
                  </>
                ) : null}{" "}
                and tap the menu / Open Compass
              </li>
              <li>
                Google Connect may open an external browser; finish OAuth there, then return to the
                Mini App — Compass never fakes a connected state
              </li>
            </ol>
          </section>
          <section className="flex flex-col gap-3">
            <div>
              <h2 className="text-base font-semibold text-[var(--ink)]">How to use</h2>
            </div>
            <ol className="list-decimal space-y-2 pl-5 text-sm text-[var(--muted)]">
              <li>Message the bot for quick asks, or open the Mini App for the full UI</li>
              <li>Ask a real request (examples below)</li>
              <li>Return here to see Agent replied / Skipped under Recent activity</li>
            </ol>
            <ul className="mt-1 list-disc space-y-1 pl-5 text-sm text-[var(--muted)]">
              <li>What&apos;s on my calendar today?</li>
              <li>Any important email I should see?</li>
              <li>Create a task to follow up on CI</li>
            </ul>
          </section>
        </>
      ) : null}

      {status || activity.length > 0 ? (
        <section className="flex flex-col gap-3">
          <div>
            <h2 className="text-base font-semibold text-[var(--ink)]">Recent activity</h2>
            <p className="mt-1 text-xs text-[var(--muted)]">
              Replies and skipped messages from your allowlisted chats.
            </p>
          </div>
          {!loading && !error && activity.length === 0 ? (
            <EmptyState
              title="Waiting for your first message"
              description="Ask a question in Telegram first — then replies and skips show up here."
            />
          ) : null}
          {activity.length > 0 ? (
            <>
              <ul className="flex flex-col gap-2">
                {paged.items.map((event) => {
                  const detail = telegramEventDetail(event.details);
                  return (
                    <li
                      key={event.id}
                      className="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--surface)] px-4 py-3"
                    >
                      <div className="flex flex-wrap items-baseline justify-between gap-2">
                        <p className="text-sm font-medium text-[var(--ink)]">
                          {telegramEventLabel(event.event)}
                        </p>
                        <time className="text-xs text-[var(--muted)]" dateTime={event.occurred_at}>
                          {formatWhen(event.occurred_at)}
                        </time>
                      </div>
                      <p className="mt-1 text-xs text-[var(--muted)]">
                        {[detail, event.actor].filter(Boolean).join(" · ")}
                      </p>
                    </li>
                  );
                })}
              </ul>
              <Pagination
                page={paged.page}
                pageSize={paged.pageSize}
                total={paged.total}
                onPageChange={setPage}
              />
            </>
          ) : null}
        </section>
      ) : null}
    </div>
  );
}
