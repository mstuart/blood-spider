import { setTimeout as sleep } from "node:timers/promises";
import { robots } from "./browser-robots.mjs";

const agent = "BloodSpider/0.11.0";
const MiB = 1024 * 1024;
const redirectCodes = [301, 302, 303, 307, 308];
export const resources = ["script", "stylesheet", "font", "image", "media", "xhr", "fetch"];

export function target(raw, origin) {
  if (typeof raw !== "string" || !/^https?:\/\/[^/]/i.test(raw) || /[\s\\\x00-\x1f\x7f]/.test(raw)) {
    throw new Error();
  }
  const url = new URL(raw);
  if (url.username || url.password || url.port === "0" || url.href.length > 8192 ||
      (origin && url.origin !== origin)) throw new Error();
  return url;
}

async function read(response, max, budget) {
  if (!response.body) return Buffer.alloc(0);
  const chunks = [];
  let bytes = 0;
  for await (const chunk of response.body) {
    bytes += chunk.length;
    if (bytes > max) throw new Error();
    if (budget) {
      budget.remaining -= chunk.length;
      if (budget.remaining < 0) throw new Error();
    }
    chunks.push(chunk);
  }
  return Buffer.concat(chunks, bytes);
}

async function policyFor(origin, signal) {
  let url = new URL("/robots.txt", origin);
  for (let hop = 0; hop <= 5; hop++) {
    const response = await fetch(url, { headers: { "user-agent": agent }, redirect: "manual", signal });
    if (response.ok && response.status !== 206) return robots((await read(response, MiB / 2)).toString("utf8"));
    await response.body?.cancel();
    if ([404, 410].includes(response.status)) return robots("");
    const location = response.headers.get("location");
    if (!redirectCodes.includes(response.status) || !location) break;
    url = target(new URL(location, url).href, origin);
  }
  throw new Error();
}

// Chromium stays offline. Every response comes from a bounded Node GET,
// including each hop in a redirect. No browser request is ever continued.
export async function network(plan, signal) {
  const { origin } = plan;
  const policy = await policyFor(origin, signal);
  const budget = { remaining: 32 * MiB };
  let captures = 2 * MiB;
  let requests = 0;
  let next = performance.now() + policy.delay;
  return async function intercept(page, result, stop) {
    const devtools = await page.context().newCDPSession(page);
    const { frameTree } = await devtools.send("Page.getFrameTree");
    const pending = new AbortController();
    const active = AbortSignal.any([signal, pending.signal]);
    let documents = 0;

    // Fetch.requestPaused alone can classify fetch() as XHR on Chromium.
    const types = new Map();
    const waiting = new Map();
    devtools.on("Network.requestWillBeSent", ({ requestId, type }) => {
      if (types.size < 256) types.set(requestId, type);
      waiting.get(requestId)?.();
    });
    await devtools.send("Network.enable");

    async function serve({ requestId, networkId, request, resourceType, frameId }) {
      if (++requests > 256) return stop("request limit reached");
      // The Network event may arrive just after the interception event.
      // Never accept a misclassified API request if a filter could be bypassed.
      if (networkId && ["XHR", "Fetch"].includes(resourceType) && !types.has(networkId)) {
        await Promise.race([new Promise((done) => waiting.set(networkId, done)), sleep(200)]);
        waiting.delete(networkId);
      }
      const type = (types.get(networkId) || resourceType).toLowerCase();
      const main = type === "document" && frameId === frameTree.frame.id;
      const deny = async () => {
        result.blocked++;
        if (main) stop("navigation blocked");
        await devtools.send("Fetch.failRequest", { requestId, errorReason: "BlockedByClient" });
      };
      if (["xhr", "fetch"].includes(type) && !types.has(networkId) &&
          plan.block.some((item) => ["xhr", "fetch"].includes(item))) return deny();
      let url;
      try {
        url = target(request.url, origin);
      } catch {
        return deny();
      }
      if (request.method !== "GET" || !policy.permits(url) ||
          (!main && (!resources.includes(type) || plan.block.includes(type)))) return deny();
      if (main && ++documents > 12) return stop("navigation limit reached");

      if (policy.delay) {
        const now = performance.now();
        const start = Math.max(now, next);
        next = start + policy.delay;
        await sleep(start - now, undefined, { signal: active });
      }
      const headers = { "user-agent": agent };
      for (const [name, value] of Object.entries(request.headers)) {
        if (["accept", "accept-language", "cookie"].includes(name.toLowerCase())) headers[name] = value;
      }
      const response = await fetch(url, { headers, redirect: "manual", signal: active });
      const { status } = response;
      const mime = response.headers.get("content-type")?.split(";")[0].trim().toLowerCase() || "";
      if (redirectCodes.includes(status)) {
        const location = response.headers.get("location");
        await response.body?.cancel();
        try {
          if (!location || !policy.permits(target(new URL(location, url).href, origin))) return deny();
        } catch {
          return deny();
        }
      } else if (main) {
        if (!response.ok || status === 206 || !["text/html", "application/xhtml+xml", "text/plain"].includes(mime)) {
          await response.body?.cancel();
          return stop("unexpected document type or HTTP status");
        }
        result.status = status;
      }
      const body = redirectCodes.includes(status) ? Buffer.alloc(0) : await read(response, 4 * MiB, budget);
      if (plan.capture !== "off") {
        const item = { url: url.href, type, method: request.method, status, mime };
        if (plan.capture === "text" && ["xhr", "fetch"].includes(type) &&
            /^(text\/|application\/(?:[\w.+-]+\+)?(?:json|xml)$)/.test(mime)) {
          if (body.length <= Math.min(MiB / 2, captures)) {
            item.body = body.toString("utf8");
            captures -= body.length;
          } else item.omitted = "limit";
        }
        result.network.push(item);
      }

      // Node decoded the entity. Preserve origin policy and cookie headers,
      // omitting wire encodings, speculative preloads and reporting endpoints.
      const responseHeaders = [];
      for (const [name, value] of response.headers) {
        if (["content-type", "set-cookie", "location", "content-security-policy",
             "x-content-type-options", "referrer-policy", "content-disposition",
             "cross-origin-resource-policy", "cross-origin-embedder-policy",
             "cross-origin-opener-policy", "permissions-policy"].includes(name)) {
          responseHeaders.push({ name, value });
        }
      }
      if (main) {
        responseHeaders.push({ name: "X-DNS-Prefetch-Control", value: "off" });
        responseHeaders.push({ name: "Content-Security-Policy",
          value: "sandbox allow-scripts allow-same-origin allow-forms; object-src 'none'; worker-src 'none'; frame-src 'none'; form-action 'self'" });
      }
      await devtools.send("Fetch.fulfillRequest", {
        requestId, responseCode: status, responseHeaders, body: body.toString("base64"),
      });
    }

    devtools.on("Fetch.requestPaused", (event) => {
      serve(event).catch(() => {
        if (!active.aborted) stop("request failed or response too large");
      });
    });
    await devtools.send("Fetch.enable");
    return () => pending.abort();
  };
}
