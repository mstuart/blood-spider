// Importing these switches must not load Playwright in an offline bridge.
export const sessionOptions = {
  "browser-origin": { type: "string" },
  "state-in": { type: "string" },
  "state-out": { type: "string" },
  "session-ms": { type: "string" },
  capture: { type: "string" },
  block: { type: "string" },
};
