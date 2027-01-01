import { setTimeout as sleep } from "node:timers/promises";
import { apiRecord } from "./browser-api.mjs";
import { robots } from "./browser-robots.mjs";

const agent = "BloodSpider/0.52.0";
const MiB = 1024 * 1024;
const redirectCodes = [301, 302, 303, 307, 308];
export const maxRequests = 256;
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
  const origins = new Map();
  const budget = { remaining: 32 * MiB };
  let captures = 2 * MiB;
  let requests = 0;
  // Track interception order privately. A slow response to an earlier request
  // must not satisfy a wait for data requested by a later interaction.
  const apiTimes = new WeakMap();
  function apiCheckpoint() {
    const before = requests;
    return (record, deadline) => {
      const times = apiTimes.get(record);
      return times && times.sequence > before && times.completed <= deadline;
    };
  }

  const metrics = { requests: 0, bytes: 0, robotsChecks: 0 };
  // Share each origin's robots lookup and rate limiter across HTTP probes
  // and all pages. Don't contact a permitted asset host until needed.
  function permission(host) {
    if (!origins.has(host)) {
      metrics.robotsChecks++;
      origins.set(host, policyFor(host, signal).then((policy) => {
        let next = performance.now() + policy.delay;
        return {
          permits: policy.permits,
          async wait(active) {
            if (!policy.delay) return;
            const now = performance.now();
            const start = Math.max(now, next);
            next = start + policy.delay;
            await sleep(start - now, undefined, { signal: active });
          },
        };
      }));
    }
    return origins.get(host);
  }
  const primary = await permission(origin);

  async function sendRequest(url, type, headers, policy, active, result, sequence) {
    await policy.wait(active);
    active.throwIfAborted();
    metrics.requests++;
    const response = await fetch(url, { headers, redirect: "manual", signal: active });
    const { status } = response;
    const mime = response.headers.get("content-type")?.split(";")[0].trim().toLowerCase() || "";
    let location;
    let body = Buffer.alloc(0);
    if (redirectCodes.includes(status)) {
      await response.body?.cancel();
      try {
        const raw = response.headers.get("location");
        if (!raw) return;
        location = target(new URL(raw, url).href, url.origin);
        if (!policy.permits(location)) return;
      } catch {
        return;
      }
    } else {
      if (type === "document" && (!response.ok || status === 206 ||
          !["text/html", "application/xhtml+xml", "text/plain"].includes(mime))) {
        await response.body?.cancel();
        throw new Error();
      }
      body = await read(response, 4 * MiB, budget);
      metrics.bytes += body.length;
    }
    if (plan.capture === "api") {
      const item = apiRecord(url, type, response, mime, body, plan.api, captures);
      if (item) {
        if (item.json !== undefined) {
          apiTimes.set(item, { sequence, completed: performance.now() });
          captures -= Buffer.byteLength(JSON.stringify(item.json));
        }
        result.network.push(item);
      }
    } else if (plan.capture !== "off") {
      const item = { url: url.href, type, method: "GET", status, mime };
      if (plan.capture === "text" && ["xhr", "fetch"].includes(type) &&
          /^(text\/|application\/(?:[\w.+-]+\+)?(?:json|xml)$)/.test(mime)) {
        if (body.length <= Math.min(MiB / 2, captures)) {
          item.body = body.toString("utf8");
          captures -= body.length;
        } else item.omitted = "limit";
      }
      result.network.push(item);
    }
    return { response, body, location, mime };
  }

  // A probe is always anonymous, independent of the Chromium cookie jar.
  async function probe(raw, result) {
    let url = target(raw, origin);
    for (let hop = 0; hop <= 5; hop++) {
      if (++requests > maxRequests || !primary.permits(url)) throw new Error();
      const reply = await sendRequest(url, "document", { "user-agent": agent }, primary, signal, result);
      if (!reply) throw new Error();
      if (reply.location) {
        url = reply.location;
        continue;
      }
      if (reply.mime !== "text/html" || reply.body.length > 2 * MiB) throw new Error();
      const charset = /charset\s*=\s*["']?([^;"'\s]+)/i.exec(reply.response.headers.get("content-type"));
      if (charset && !/^utf-?8$/i.test(charset[1])) throw new Error();
      result.url = url.href;
      result.status = reply.response.status;
      return new TextDecoder("utf8", { fatal: true }).decode(reply.body);
    }
    throw new Error();
  }

  async function intercept(page, result, stop) {
    const devtools = await page.context().newCDPSession(page);
    const { frameTree } = await devtools.send("Page.getFrameTree");
    const pending = new AbortController();
    const active = AbortSignal.any([signal, pending.signal]);
    let documents = 0;

    // Fetch.requestPaused alone can classify fetch() as XHR on Chromium.
    const types = new Map();
    const waiting = new Map();
    devtools.on("Network.requestWillBeSent", ({ requestId, type }) => {
      if (types.size < maxRequests) types.set(requestId, type);
      waiting.get(requestId)?.();
    });
    await devtools.send("Network.enable");

    const redirectStarts = new Map();
    async function serve({ requestId, redirectedRequestId, networkId, request, resourceType, frameId }) {
      if (++requests > maxRequests) return stop("request limit reached");
      // Count and authorize every hop, but a redirect still belongs to the
      // original fetch or XHR when deciding which interaction started it.
      const sequence = redirectStarts.get(redirectedRequestId) ?? requests;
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
        url = target(request.url);
      } catch {
        return deny();
      }
      const external = url.origin !== origin;
      const frame = !main && type === "document" && plan.frames;
      if (request.method !== "GET" || (!main && !frame &&
          (!resources.includes(type) || plan.block.includes(type)))) return deny();
      if (external && (!plan.resourceOrigins?.includes(url.origin) ||
          !["script", "stylesheet", "image", "font", "media"].includes(type))) return deny();
      if (type === "document" && ++documents > 12) return stop("navigation limit reached");
      const policy = await permission(url.origin);
      if (!policy.permits(url)) return deny();

      const headers = { "user-agent": agent };
      for (const [name, value] of Object.entries(request.headers)) {
        const key = name.toLowerCase();
        if (["accept", "accept-language"].includes(key) || (!external && key === "cookie")) headers[name] = value;
      }
      const reply = await sendRequest(url, type, headers, policy, active, result, sequence);
      if (!reply) return deny();
      const { response, body } = reply;
      const { status } = response;
      if (main && !reply.location) result.status = status;
      if (reply.location && plan.capture === "api") redirectStarts.set(requestId, sequence);

      // Node decoded the entity. Preserve origin policy and cookie headers,
      // omitting wire encodings, speculative preloads and reporting endpoints.
      const responseHeaders = [];
      for (const [name, value] of response.headers) {
        if (external && name === "set-cookie") continue;
        if (["content-type", "x-frame-options", "access-control-allow-origin", "set-cookie", "location", "content-security-policy",
             "x-content-type-options", "referrer-policy", "content-disposition",
             "cross-origin-resource-policy", "cross-origin-embedder-policy",
             "cross-origin-opener-policy", "permissions-policy"].includes(name)) {
          responseHeaders.push({ name, value });
        }
      }
      if (type === "document") {
        responseHeaders.push({ name: "X-DNS-Prefetch-Control", value: "off" });
        responseHeaders.push({ name: "Content-Security-Policy",
          value: "sandbox allow-scripts allow-same-origin allow-forms; object-src 'none'; worker-src 'none'; " +
            (plan.frames ? "frame-src 'self'; " : "frame-src 'none'; ") + "form-action 'self'" });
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
  }
  return { intercept, probe, metrics, apiCheckpoint };
}
