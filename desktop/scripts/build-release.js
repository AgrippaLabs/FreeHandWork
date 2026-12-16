// Keep release builds non-publishing; one later job verifies and creates the draft after all platforms succeed.
const path = require("node:path");
const { spawnSync } = require("node:child_process");

const desktop = path.resolve(__dirname, "..");
const builder = require.resolve("electron-builder/cli.js");

function run(script, args, env) {
  const result = spawnSync(process.execPath, [script, ...args], { cwd: desktop, env, stdio: "inherit" });
  if (result.error) throw result.error;
  if (result.status !== 0) throw new Error(`${path.basename(script)} exited with status ${result.status}`);
}

function buildRelease(env = process.env, platform = process.platform) {
  const unsigned = env.RELEASE_ALLOW_UNSIGNED === "true";
  const bundleEnv = { ...env };
  for (const name of ["CSC_LINK", "CSC_KEY_PASSWORD", "APPLE_API_KEY_ID", "APPLE_API_ISSUER", "APPLE_API_KEY"]) {
    delete bundleEnv[name];
  }
  run(path.join(__dirname, "bundle-cli.js"), [], bundleEnv);

  const buildEnv = { ...env };
  const args = ["--publish", "never",
    `--config.extraMetadata.freehandUpdateChannel=${env.RELEASE_CHANNEL || "preview"}`,
    `--config.extraMetadata.freehandMacSigned=${env.MAC_SIGNED || "false"}`];
  if (platform === "darwin" && unsigned) {
    for (const name of ["CSC_LINK", "CSC_KEY_PASSWORD", "APPLE_API_KEY_ID", "APPLE_API_ISSUER", "APPLE_API_KEY"]) {
      delete buildEnv[name];
    }
    args.push("--config.mac.identity=-", "--config.mac.notarize=false", "--config.mac.hardenedRuntime=false");
  } else if (platform === "darwin") {
    args.push("--config.forceCodeSigning=true");
  }
  run(builder, args, buildEnv);
}

if (require.main === module) {
  try {
    buildRelease();
  } catch (error) {
    console.error(error.message);
    process.exitCode = 1;
  }
}

module.exports = { buildRelease };
