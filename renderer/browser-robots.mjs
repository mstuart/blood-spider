// Keep the browser policy aligned with src/robots.blood. Decode only
// unreserved escapes and compare reserved octets in their escaped form.
function key(text) {
  return text.replace(/%[\da-f]{2}|[^!-~]/giu, (part) => {
    if (part.length === 3 && part[0] === "%") {
      const literal = String.fromCharCode(parseInt(part.slice(1), 16));
      return /[\w.~\-]/.test(literal) ? literal : part.toUpperCase();
    }
    return encodeURIComponent(part);
  });
}

// Match literal runs in order. Treat only raw stars and a final dollar as
// special, avoiding regex backtracking on a server-supplied pattern.
function matches(pattern, path) {
  const anchored = pattern.endsWith("$");
  const parts = (anchored ? pattern.slice(0, -1) : pattern).split("*");
  if (!path.startsWith(parts[0])) return false;
  let offset = parts[0].length;
  for (let i = 1; i < parts.length; i++) {
    const part = parts[i];
    if (anchored && i === parts.length - 1) {
      return path.length - offset >= part.length && path.endsWith(part);
    }
    offset = path.indexOf(part, offset);
    if (offset < 0) return false;
    offset += part.length;
  }
  return !anchored || offset === path.length;
}

export function robots(text) {
  const groups = {
    "*": { delay: 0, rules: [] },
    bloodspider: { delay: 0, rules: [] },
  };
  const agents = new Set();
  let specific = false;
  let directives = false;
  for (const raw of text.split(/[\r\n]/)) {
    const line = raw.split("#", 1)[0];
    const at = line.indexOf(":");
    if (at < 0) continue;
    const name = line.slice(0, at).trim().toLowerCase();
    const value = line.slice(at + 1).trim();
    if (name === "user-agent") {
      if (directives) agents.clear();
      directives = false;
      const agent = value.toLowerCase();
      if (agent === "bloodspider") specific = true;
      if (Object.hasOwn(groups, agent)) agents.add(agent);
    } else if (["allow", "disallow", "crawl-delay"].includes(name)) {
      directives = true;
      for (const agent of agents) {
        const group = groups[agent];
        if (name === "crawl-delay") {
          const delay = Math.ceil(Number(value) * 1000);
          if (delay > group.delay) group.delay = delay;
        } else if (/^[/*]/.test(value)) {
          if (Buffer.byteLength(value) > 8192 || group.rules.length >= 16384) throw new Error();
          group.rules.push({ pattern: key(value), allow: name === "allow" });
        }
      }
    }
  }
  const { delay, rules } = specific ? groups.bloodspider : groups["*"];
  if (delay > 60000) throw new Error();
  return {
    delay,
    permits(url) {
      const path = key(url.href.slice(url.origin.length).split("#", 1)[0]);
      if (path === "/robots.txt") return true;
      let longest = 0;
      let result = true;
      for (const { pattern, allow } of rules) {
        if (pattern.length < longest || !matches(pattern, path)) continue;
        if (pattern.length > longest || allow) result = allow;
        longest = pattern.length;
      }
      return result;
    },
  };
}
