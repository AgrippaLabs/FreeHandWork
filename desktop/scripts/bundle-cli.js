// Build the CLI on the target OS so the frozen executable matches the Electron runtime architecture.
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { spawnSync } = require("node:child_process");

const desktop = path.resolve(__dirname, "..");
const runtime = path.join(desktop, "runtime");
const output = path.join(runtime, "freehand");
const work = path.join(desktop, ".pyinstaller");

function run(executable, args, options = {}) {
  const result = spawnSync(executable, args, { cwd: desktop, stdio: "inherit", ...options });
  if (result.error) throw result.error;
  if (result.status !== 0) throw new Error(`${path.basename(executable)} exited with status ${result.status}`);
}

function bundle() {
  fs.rmSync(output, { recursive: true, force: true });
  fs.rmSync(work, { recursive: true, force: true });
  fs.mkdirSync(runtime, { recursive: true });

  const uv = process.platform === "win32" ? "uv.exe" : "uv";
  run(uv, ["run", "--with", "pyinstaller", "pyinstaller", "--noconfirm", "--clean", "--onedir",
    "--name", "freehand", "--distpath", runtime,
    "--workpath", work, "--specpath", work, "--collect-all", "freehand", "--collect-all", "anthropic",
    "--collect-all", "prompt_toolkit", "--collect-all", "rich", "--hidden-import", "freehand.terminal_child",
    "--hidden-import", "freehand.__main__", path.join(desktop, "bundle_entry.py")]);

  const executable = path.join(output, process.platform === "win32" ? "freehand.exe" : "freehand");
  const home = fs.mkdtempSync(path.join(os.tmpdir(), "freehand-desktop-smoke-"));
  try {
    run(executable, ["--version"], { env: { ...process.env, FREEHAND_HOME: home } });
  } finally {
    fs.rmSync(home, { recursive: true, force: true });
  }
}

try {
  bundle();
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
