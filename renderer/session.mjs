// JSON Lines on stdin and stdout. Keep the CLI local to one process.
import { once } from "node:events";
import { parseArgs } from "node:util";
import { sessions } from "./live.mjs";
import { sessionOptions } from "./session-options.mjs";

async function* commands() {
  let line = Buffer.alloc(0);
  for await (const chunk of process.stdin) {
    let start = 0;
    for (;;) {
      const end = chunk.indexOf(10, start);
      line = Buffer.concat([line, chunk.subarray(start, end < 0 ? chunk.length : end)]);
      if (line.length > 32768) throw new Error();
      if (end < 0) break;
      yield line;
      start = end + 1;
      line = Buffer.alloc(0);
    }
  }
  if (line.length) yield line;
}

let browser;
try {
  const { values } = parseArgs({ options: sessionOptions });
  browser = sessions(values, false);
  const stop = () => {
    process.stdin.destroy();
    void browser.shutdown();
  };
  process.once("SIGINT", stop);
  process.once("SIGTERM", stop);
  for await (const line of commands()) {
    const input = JSON.parse(new TextDecoder("utf8", { fatal: true }).decode(line));
    const result = await browser.call(input);
    if (!process.stdout.write(JSON.stringify(result) + "\n")) await once(process.stdout, "drain");
  }
} catch {
  process.exitCode = 1;
  process.stderr.write("Browser session failed. Check --browser-origin, state files, Chromium, command and limits.\n");
} finally {
  await browser?.shutdown();
}
