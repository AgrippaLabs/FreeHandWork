const path = require("node:path");
const fs = require("node:fs");
const { spawnSync } = require("node:child_process");

const desktop = path.resolve(__dirname, "..");
const electron = require.resolve("electron/cli.js");
const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function stopService(home) {
  const statePath = path.join(home, "web.json");
  if (!fs.existsSync(statePath)) return null;
  const state = JSON.parse(fs.readFileSync(statePath, "utf8"));
  if (!Number.isInteger(state.pid) || state.pid <= 0) throw new Error("Desktop smoke found an invalid service PID.");
  const headers = { Authorization: `Bearer ${state.token}`, "Content-Type": "application/json" };
  const shutdown = await fetch(new URL("/api/shutdown", state.url), {
    method: "POST",
    headers,
    body: "{}",
    signal: AbortSignal.timeout(5000),
  });
  if (!shutdown.ok) throw new Error(`Desktop smoke could not stop its local service (${shutdown.status}).`);

  const ping = new URL("/api/ping", state.url);
  const deadline = Date.now() + 5000;
  while (Date.now() < deadline) {
    try {
      await fetch(ping, { headers, signal: AbortSignal.timeout(300) });
    } catch {
      return state.pid;
    }
    await delay(100);
  }
  throw new Error("Desktop smoke's local service did not stop.");
}

function processRunning(pid) {
  try {
    process.kill(pid, 0);
    return true;
  } catch (error) {
    if (error.code === "ESRCH") return false;
    throw error;
  }
}

async function main() {
  const temp = fs.mkdtempSync(path.join(desktop, ".smoke-"));
  const home = path.join(temp, "home");
  fs.mkdirSync(home);
  let failure = null;
  try {
    const result = spawnSync(process.execPath, [electron, desktop], {
      cwd: desktop,
      env: { ...process.env, FREEHAND_DESKTOP_SMOKE: "1", FREEHAND_HOME: home, TEMP: temp, TMP: temp },
      stdio: "inherit",
      timeout: 120_000,
    });
    if (result.error) throw result.error;
    if (result.status !== 0) throw new Error(`Desktop smoke exited with status ${result.status || 1}.`);
  } catch (error) {
    failure = error;
  }

  try {
    const servicePid = await stopService(home);
    if (servicePid) {
      const deadline = Date.now() + 5000;
      while (processRunning(servicePid) && Date.now() < deadline) await delay(100);
      if (processRunning(servicePid)) throw new Error("Desktop smoke's local service process did not exit.");
    }
  } catch (error) {
    failure ||= error;
  } finally {
    if (fs.lstatSync(temp).isSymbolicLink()) throw new Error("Refusing to remove a reparse point from desktop smoke.");
    fs.rmSync(temp, { recursive: true, force: true, maxRetries: 20, retryDelay: 100 });
  }
  if (failure) {
    console.error(failure.message);
    process.exitCode = 1;
  }
}

main().catch((error) => {
  console.error(error.message);
  process.exitCode = 1;
});
