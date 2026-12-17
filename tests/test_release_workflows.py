"""Publishing must validate the release ref, not rely on an unrelated green main build."""
from pathlib import Path
import json
import re

import pytest

from freehand import __version__

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"


def test_desktop_package_and_lockfile_versions_match_the_cli():
    package = json.loads((ROOT / "desktop" / "package.json").read_text())
    lock = json.loads((ROOT / "desktop" / "package-lock.json").read_text())
    assert package["version"] == __version__
    assert lock["version"] == __version__
    assert lock["packages"][""]["version"] == __version__


def job(source, name):
    match = re.search(rf"(?ms)^  {re.escape(name)}:\n(.*?)(?=^  [\w-]+:\n|\Z)", source)
    assert match, f"Missing workflow job: {name}"
    return match.group(1)


@pytest.mark.parametrize("workflow,publisher", [("release.yml", "verify"), ("desktop-release.yml", "package")])
def test_publishers_require_the_shared_checks_on_the_release_ref(workflow, publisher):
    source = (WORKFLOWS / workflow).read_text()
    checks = job(source, "checks")
    assert checks.strip() == "uses: ./.github/workflows/ci.yml"
    publishing = job(source, publisher)
    assert "    needs: checks\n" in publishing
    assert not re.search(r"^    (if|continue-on-error):", publishing, re.MULTILINE)
    assert "ref:" not in source


def test_shared_checks_cover_supported_platforms_browser_runtime_install_and_dependencies():
    source = (WORKFLOWS / "ci.yml").read_text()
    assert "  workflow_call:\n" in source
    assert "  workflow_dispatch:\n" in source
    tests = job(source, "core")
    dispatch = source.split("  workflow_dispatch:\n", 1)[1].split("\n\n", 1)[0]
    assert "macos_arm64:" in dispatch and "default: false" in dispatch
    matrix = """os: [ubuntu-latest, "${{ inputs.macos_arm64 && 'macos-latest' || 'macos-15-intel' }}"]"""
    assert matrix in tests
    assert 'python: ["3.10", "3.14"]' in tests
    assert "pytest -q --suite=core" in tests
    quality = job(source, "quality")
    for command in ("pyflakes src tests .github/scripts", "node --check", "uv build", "actionlint"):
        assert command in quality
    browser = job(source, "browser")
    assert "--suite=browser --require-browser" in browser
    assert matrix in browser
    assert "shard: [1, 2, 3]" in browser
    assert "--shard=${{ matrix.shard }}/3" in browser
    assert "--python 3.9" in job(source, "runtime-python39")
    assert 'sh install.sh' in job(source, "install-script")
    dependencies = job(source, "desktop-dependencies")
    commands = ("npm ci", "python3 ../.github/scripts/npm_audit.py", "npm run test:build-deps", "npm run test:updates")
    positions = [dependencies.index(command) for command in commands]
    assert positions == sorted(positions)
    assert "--omit" not in dependencies
    assert "continue-on-error" not in source


def test_lockfile_excludes_the_reported_vulnerable_build_dependencies():
    lock = json.loads((ROOT / "desktop" / "package-lock.json").read_text())
    seen = set()
    for path, package in lock["packages"].items():
        name = path.rsplit("/", 1)[-1]
        if name not in ("minimatch", "cross-spawn"):
            continue
        seen.add(name)
        version = tuple(int(part) for part in package["version"].split("."))
        if name == "cross-spawn":
            assert version >= (7, 1, 0), (path, version)
        else:
            assert version < (7, 0, 0) or version >= (11, 0, 1), (path, version)
    assert seen == {"minimatch", "cross-spawn"}


def test_desktop_build_node_requirement_matches_the_toolchain_and_docs():
    package = json.loads((ROOT / "desktop" / "package.json").read_text())
    assert package["engines"]["node"] == ">=22.12.0"
    for workflow in ("ci.yml", "desktop-release.yml"):
        source = (WORKFLOWS / workflow).read_text()
        assert re.search(r"node-version: [\"']22[\"']", source)
        assert not re.search(r"node-version: [\"']20[\"']", source)
    for name in ("README.md", "README.zh-CN.md", "desktop/README.md"):
        source = (ROOT / name).read_text(encoding="utf-8")
        assert "Node 22.12" in source
        assert "Linux" in source
    assert "docs/windows.md" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert "docs/windows.md" in (ROOT / "README.zh-CN.md").read_text(encoding="utf-8")
    desktop_readme = (ROOT / "desktop" / "README.md").read_text(encoding="utf-8")
    assert "Windows x64" in desktop_readme and "FreeHandWork-Preview-VERSION.exe" in desktop_readme
    assert "Native Windows: coming soon" not in desktop_readme


def test_workflows_declare_least_privilege_permissions_and_pin_third_party_actions():
    sha_ref = re.compile(r"uses:\s+[\w.-]+/[\w.-]+@[0-9a-f]{40}\b")
    for path in sorted(WORKFLOWS.glob("*.yml")):
        source = path.read_text()
        assert re.search(r"(?m)^permissions:\n  contents: read\n", source), path.name
        for line in source.splitlines():
            stripped = line.strip()
            if stripped.startswith("- uses:") or stripped.startswith("uses:"):
                if "./.github/" in stripped:
                    continue
                assert sha_ref.search(stripped), (path.name, stripped)
    desktop_release = (WORKFLOWS / "desktop-release.yml").read_text()
    assert "APPLE_API_KEY_PATH" not in desktop_release
    assert re.search(r"(?ms)allow_unsigned:.*?default:\s*false\b", desktop_release)
    assert "if: runner.os == 'macOS' && !inputs.allow_unsigned" in desktop_release


def test_signing_secrets_reach_only_the_macos_build_and_publish_drops_checkout_credentials():
    source = (WORKFLOWS / "desktop-release.yml").read_text()
    package = job(source, "package")
    job_env = re.search(r"(?ms)^    env:\n(.*?)^    steps:", package).group(1)
    assert "secrets." not in job_env                            # not to uv sync, npm ci or the tests
    build = re.search(r"(?ms)^      - name: Build self-contained CLI and installers\n(.*?)(?=^      - )", package)
    assert build
    for name in ("MAC_CSC_LINK", "MAC_CSC_KEY_PASSWORD", "APPLE_API_KEY_ID", "APPLE_API_ISSUER"):
        assert f"runner.os == 'macOS' && secrets.{name}" in build.group(1)
    assert package.index("npm ci") < package.index("secrets.MAC_CSC_LINK")
    publish = job(source, "publish")
    checkout = publish.split("- uses: actions/checkout", 1)[1].split("- ", 1)[0]
    assert "persist-credentials: false" in checkout
    assert "npm ci --ignore-scripts" in publish


def test_desktop_main_ipc_handlers_validate_trusted_sender():
    main = (ROOT / "desktop" / "main.js").read_text()
    blocks = re.findall(r"(?ms)^ipcMain\.(?:handle|on)\(\"([^\"]+)\",(.*?)(?=^\}\);|(?<=\);\n)|\Z)", main)
    assert blocks
    for channel, body in blocks:
        if channel.startswith("notice-"):
            assert "event.sender" in body, channel
        else:
            assert "trusted(event)" in body or "assertTrusted(event)" in body, channel


def test_one_required_result_checks_skips_and_failures_without_skipping_the_workflow():
    source = (WORKFLOWS / "ci.yml").read_text()
    assert "paths-ignore:" not in source and "paths:" not in source.split("jobs:")[0]
    assert "cancel-in-progress:" in source and "github.event_name == 'pull_request'" in source
    assert "group: ci-${{ github.workflow }}-" in source
    result = job(source, "result")
    assert "name: CI result" in result and "if: always()" in result
    checks = re.findall(r"^  ([\w-]+):$", source.split("jobs:", 1)[1], re.MULTILINE)
    needs = re.search(r"needs: \[([^]]+)\]", result).group(1).split(", ")
    assert set(needs) == set(checks) - {"result"}
    assert "toJSON(needs)" in result and "ci.py result" in result
    for name in set(needs) - {"scope", "quality"}:
        source_job = job(source, name)
        assert "needs: [scope, quality]" in source_job
        assert "if: needs.scope.outputs.full == 'true'" in source_job
    for name in ("core", "browser"):
        source_job = job(source, name)
        assert "--durations=20" in source_job and "--junitxml=" in source_job
        assert "if: always()" in source_job and "actions/upload-artifact@" in source_job


def test_packaging_uses_validated_sources_and_smoke_tests_the_native_bundle_instead_of_repeating_pytest():
    source = (WORKFLOWS / "desktop-release.yml").read_text()
    package = job(source, "package")
    assert "needs: checks" in package
    assert "pytest" not in package and "pyflakes" not in package
    for command in ("npm_audit.py", "npm run test:build-deps", "npm run test:updates",
                    "node scripts/build-release.js"):
        assert command in package
    build_script = (ROOT / "desktop" / "scripts" / "build-release.js").read_text()
    assert '"--publish", "never"' in build_script and "bundle-cli.js" in build_script
    bundle = (ROOT / "desktop" / "scripts" / "bundle-cli.js").read_text()
    assert '"--with", "pyinstaller"' in bundle and '"--version"' in bundle


def test_desktop_publishing_joins_all_platforms_and_never_lets_builders_upload():
    source = (WORKFLOWS / "desktop-release.yml").read_text()
    package = job(source, "package")
    build_script = (ROOT / "desktop" / "scripts" / "build-release.js").read_text()
    assert '"--publish", "never"' in build_script and "--publish always" not in source
    assert "contents: write" not in package and "GH_TOKEN" not in package
    assert "npm run test:updates" in package
    assert "stapler validate" in package
    build_script = (ROOT / "desktop" / "scripts" / "build-release.js").read_text()
    assert "forceCodeSigning=true" in build_script
    assert "freehandUpdateChannel" in build_script and "freehandMacSigned" in build_script
    assert "options: [preview, stable]" in source and "default: preview" in source
    assert "group: desktop-release" in source and "cancel-in-progress: false" in source
    publishing = job(source, "publish")
    assert "needs: [checks, package]" in publishing
    assert "if: inputs.publish" in publishing
    assert "always()" not in publishing and "continue-on-error" not in source
    assert "merge-multiple: true" not in publishing
    assert publishing.index("release-updates.js merge") < publishing.index("release-updates.js publish")
    assert "RELEASE_COMMIT: ${{ github.sha }}" in publishing


def test_desktop_preview_has_no_updater_or_upstream_identity():
    source = (ROOT / "desktop/main.js").read_text()
    assert 'require("electron-updater")' not in source and 'require("./updates")' not in source
    assert 'setTimeout(() => checkUpdates()' not in source
    package = json.loads((ROOT / "desktop/package.json").read_text())
    assert package["freehandUpdateChannel"] is None and package["build"]["publish"] is None
    assert package["name"] == "freehandwork-preview" and package["productName"] == "FreeHandWork Preview"
    assert package["build"]["appId"] == "org.freehandwork.preview"


def test_linux_desktop_release_builds_and_collects_rpm_alongside_existing_formats():
    package = json.loads((ROOT / "desktop" / "package.json").read_text())
    assert package["build"]["linux"]["target"] == ["AppImage", "deb", "rpm"]
    assert package["homepage"] == "https://github.com/AgrippaLabs/FreeHandWork"
    assert package["build"]["linux"]["maintainer"] == "FreeHandWork maintainers"

    source = (WORKFLOWS / "desktop-release.yml").read_text()
    packaging = job(source, "package")
    # The native Ubuntu runner is x64; the bundled CLI and Electron must have the same architecture.
    assert "os: [macos-15, macos-15-intel, ubuntu-24.04, windows-2022]" in packaging
    linux_deps = re.search(
        r"(?ms)^      - name: Install Linux packaging tools\n(.*?)(?=^      - )", packaging,
    )
    assert linux_deps
    assert "if: runner.os == 'Linux'" in linux_deps.group(1)
    assert "sudo apt-get install -y --no-install-recommends rpm xz-utils" in linux_deps.group(1)
    assert packaging.index("Install Linux packaging tools") < packaging.index("Build self-contained CLI and installers")
    for suffix in ("AppImage", "deb", "rpm", "exe"):
        assert f"            desktop/dist/*.{suffix}\n" in packaging
    # Builders retain every configured format; only the joined job can publish.
    assert "--publish always" not in source
    assert "release-updates.js publish" in job(source, "publish")
    assert "node scripts/build-release.js" in packaging


def test_upstream_publication_and_live_calls_are_not_enabled_on_forks():
    upstream = "github.repository == 'microsoft/FreeHand'"
    release = (WORKFLOWS / "release.yml").read_text()
    assert 'tags: ["v*-fhw.*"]' in release
    assert "uv publish" not in release and ": write" not in release
    assert "persist-credentials: false" in job(release, "verify")
    desktop = (WORKFLOWS / "desktop-release.yml").read_text()
    assert f"if: inputs.publish && {upstream}" in job(desktop, "publish")
    assert f"if: {upstream}" in job((WORKFLOWS / "nightly-live.yml").read_text(), "smoke")


def test_prerequisite_tests_are_in_the_native_windows_suite():
    source = (ROOT / "tests/test_installer_prerequisites.py").read_text(encoding="utf-8")
    assert "pytestmark = pytest.mark.windows" in source.splitlines()
    assert "pytest -q --suite=windows" in (WORKFLOWS / "ci.yml").read_text()


@pytest.mark.parametrize("tag,valid", [
    (f"v{__version__}-fhw.1", True), (f"v{__version__}-fhw.12", True), (f"v{__version__}", False),
    (f"v{__version__}-fhw.0", False), ("v0.0.0-fhw.1", False), (f"v{__version__}-fhw.1x", False),
])
def test_source_release_version_gate(tag, valid):
    import os
    import subprocess
    import sys
    import textwrap

    verify = job((WORKFLOWS / "release.yml").read_text(), "verify")
    code = textwrap.dedent(verify.split("run: |", 1)[1])
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=dict(os.environ, GITHUB_REF_NAME=tag),
                            capture_output=True, text=True, timeout=15)
    assert (result.returncode == 0) == valid, result.stderr
    if not valid:
        assert "positive release number" in result.stderr
