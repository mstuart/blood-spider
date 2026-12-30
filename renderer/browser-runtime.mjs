// Shared by one-shot browser plans and interactive sessions.
import { existsSync } from "node:fs";
import { chromium } from "playwright-core";

export function check(condition) {
  if (!condition) throw new Error();
}

export function fields(object, names) {
  check(object && typeof object === "object" && !Array.isArray(object) &&
    Object.keys(object).every((key) => names.includes(key)));
}

export function number(value, max) {
  check(Number.isInteger(value) && value >= 1 && value <= max);
}

export function validate(action) {
  const keys = ["wait", "click", "type", "scroll", "waitMs", "load"];
  const key = keys.find((name) => Object.hasOwn(action, name));
  check(key);
  fields(action, key === "type" ? [key, "text"] : key === "wait" ? [key, "state"] : [key]);
  if (key === "scroll") return number(action.scroll, 50);
  if (key === "waitMs") return number(action.waitMs, 5000);
  if (key === "load") return check(["load", "domcontentloaded", "networkidle"].includes(action.load));
  const selector = action[key];
  check(typeof selector === "string" && selector.trim() && selector.length <= 2048 && !selector.includes(">>"));
  if (key === "type") check(typeof action.text === "string" && action.text.length <= 1024);
  if (key === "wait" && action.state !== undefined) {
    check(["visible", "attached", "hidden", "detached"].includes(action.state));
  }
}

export async function perform(page, action) {
  if (action.waitMs) return page.waitForTimeout(action.waitMs);
  if (action.load) return page.waitForLoadState(action.load);
  if (action.scroll) {
    for (let i = 0; i < action.scroll; i++) {
      await page.mouse.wheel(0, 600);
      await page.waitForTimeout(100);
    }
    return;
  }
  const locator = page.locator("css=" + (action.wait || action.click || action.type));
  if (action.wait) return locator.first().waitFor({ state: action.state || "visible" });
  if (action.click) return locator.click();
  await locator.fill(action.text);
}

export async function launch(timeout) {
  const executablePath = process.env.CHROMIUM_PATH ||
    (existsSync("/usr/bin/chromium") ? "/usr/bin/chromium" : undefined);
  return chromium.launch({
    executablePath, chromiumSandbox: true, timeout,
    args: ["--disable-background-networking", "--disable-extensions",
      "--host-resolver-rules=MAP * ~NOTFOUND", "--force-webrtc-ip-handling-policy=disable_non_proxied_udp"],
  });
}

export async function newContext(browser, storageState) {
  const context = await browser.newContext({
    offline: true, acceptDownloads: false, serviceWorkers: "block", storageState,
  });
  await context.routeWebSocket("**/*", (socket) => socket.close());
  return context;
}
