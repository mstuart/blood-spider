import { strict as assert } from "node:assert";
import { closeSync, openSync } from "node:fs";
import { Spider, SpiderError } from "./index.js";

async function checkSpawnFailure(binary, code) {
  const client = new Spider({ binary, timeoutMs: 1500 });
  const failed = error => error instanceof SpiderError && error.cause?.code === code;
  await assert.rejects(client.markdown("one"), failed);

  const session = client.markdownSession();
  await assert.rejects(session.markdown("one"), failed);
  await assert.rejects(session.markdown("two"), /closed/);
  await session.close();
  await session.close();
  const unused = client.markdownSession();
  const closing = unused.close();
  assert.equal(unused.close(), closing);
  await assert.rejects(closing, failed);

  const pages = client.crawlPages("http://127.0.0.1/");
  await assert.rejects(pages.next(), failed);
  assert.equal((await pages.next()).done, true);
  await pages.close();
  const cancelled = client.crawlPages("http://127.0.0.1/");
  await cancelled.close();
  assert.equal((await cancelled.next()).done, true);

  const controller = new AbortController();
  const aborted = client.crawlPages("http://127.0.0.1/", { signal: controller.signal });
  const pending = aborted.next();
  controller.abort();
  assert.equal((await pending).done, true);
  await aborted.close();
}

await checkSpawnFailure("/missing/spider", "ENOENT");
if (process.argv[2] === "--exhaust-fds") {
  const fds = [];
  try {
    assert.throws(() => {
      while (fds.length < 64) fds.push(openSync("/dev/null", "r"));
    }, { code: "EMFILE" });
    await checkSpawnFailure("/bin/false", "EMFILE");
  } finally {
    for (const fd of fds) closeSync(fd);
  }
}
