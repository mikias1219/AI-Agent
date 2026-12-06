import { describe, expect, it } from "vitest";
import { hasTelegramWebAppBridge, isTelegramWebApp, pathFromTelegramLaunch } from "./detect";
import type { TelegramWindow } from "./types";

describe("pathFromTelegramLaunch", () => {
  it("maps approval query", () => {
    expect(pathFromTelegramLaunch({ search: "?approval=abc" })).toBe("/inbox?approval=abc");
  });

  it("maps start_param shortcuts", () => {
    expect(pathFromTelegramLaunch({ startParam: "chat" })).toBe("/chat");
    expect(pathFromTelegramLaunch({ startParam: "tasks" })).toBe("/tasks");
    expect(pathFromTelegramLaunch({ startParam: "approval_x1" })).toBe("/inbox?approval=x1");
  });

  it("returns null when nothing useful is present", () => {
    expect(pathFromTelegramLaunch({})).toBeNull();
  });
});

describe("isTelegramWebApp", () => {
  it("is true only with non-empty initData", () => {
    const empty = {
      Telegram: { WebApp: { initData: "", ready() {} } },
    } as unknown as TelegramWindow;
    const filled = {
      Telegram: { WebApp: { initData: "user=%7B%7D", ready() {} } },
    } as unknown as TelegramWindow;
    expect(isTelegramWebApp(empty as unknown as Window)).toBe(false);
    expect(isTelegramWebApp(filled as unknown as Window)).toBe(true);
    expect(hasTelegramWebAppBridge(empty as unknown as Window)).toBe(true);
  });
});
