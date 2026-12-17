"""Keep the shipped icon, theme lockups and generated desktop artwork in sync, without image dependencies."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import struct
import xml.etree.ElementTree as ET

from freehand import server

ROOT = Path(__file__).resolve().parents[1]
NS = "{http://www.w3.org/2000/svg}"
PALETTE = ("#FFC42E", "#FF8A2A", "#22C3F3", "#3A78FF", "#FF8A2A",
           "#FF4A4A", "#FF4D8D", "#7A4DFF", "#3A78FF")


def svg(name):
    return ET.parse(ROOT / name).getroot()


def colors(root):
    return tuple(g.find(NS + "stop").get("stop-color") for g in root.iter(NS + "radialGradient"))


def test_signature_and_original_spectrum_match_in_both_themes_and_readme():
    paths = []
    for theme in ("light", "dark"):
        logo = svg(f"src/freehand/web/logo-on-{theme}.svg")
        header = svg(f"docs/assets/readme-header-{theme}.svg")
        assert colors(logo) == colors(header) == PALETTE
        logo_paths = list(logo.iter(NS + "path"))
        header_paths = list(header.iter(NS + "path"))
        mark = logo_paths[0].get("d")
        assert all(p.get("d") == mark for p in logo_paths[:10] + header_paths[:10])
        assert len(logo_paths) == 11 and len(header_paths) == 12
        assert logo_paths[10].get("d") == header_paths[10].get("d")
        for wordmark in (logo_paths[10], header_paths[10]):
            assert wordmark.get("stroke") == wordmark.get("fill")
            assert wordmark.get("stroke-width") == "4"
            assert wordmark.get("stroke-linejoin") == "round"
        paths.append((mark, logo_paths[10].get("d"), logo.get("viewBox")))
    assert paths[0] == paths[1]
    icon = svg("src/freehand/web/favicon.svg")
    assert colors(icon) == PALETTE
    assert icon.find(NS + "path").get("fill") == "#FFFFFF"
    assert all(rect.get("rx") == "115.2" for rect in icon.findall(NS + "rect"))


def test_desktop_rasters_are_current_and_have_the_expected_canvas():
    manifest = json.loads((ROOT / "desktop/build/icons.json").read_text())
    outputs = {"desktop/build/icon.png", "desktop/build/icon-mac.png"}
    assert set(manifest["sha256"]) == outputs | {"src/freehand/web/favicon.svg"}
    assert manifest["size"] == 1024 and manifest["mac_tile"] == 824
    for name, digest in manifest["sha256"].items():
        data = (ROOT / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == digest, f"Regenerate desktop icons: {name} has changed"
        if name in outputs:
            assert data[:8] == b"\x89PNG\r\n\x1a\n"
            assert data[12:16] == b"IHDR"
            assert struct.unpack(">IIBB", data[16:26]) == (1024, 1024, 8, 6)


def test_desktop_packages_use_the_current_icons():
    build = json.loads((ROOT / "desktop/package.json").read_text())["build"]
    assert build["mac"]["icon"] == "build/icon-mac.png"
    assert build["linux"]["icon"] == "build/icon.png"
    assert {"build/icon.png", "build/icon-mac.png"} <= set(build["files"])


def test_web_serves_the_same_brand_assets_that_ship_on_disk():
    for name in ("favicon.svg", "logo-on-light.svg", "logo-on-dark.svg"):
        data, content_type = server.STATIC["/" + name]
        assert content_type == "image/svg+xml"
        assert data == (ROOT / "src/freehand/web" / name).read_bytes()


def test_fork_landing_pages_link_the_banner_install_guide_and_each_other():
    banner = "docs/assets/fhw.svg"
    assert svg(banner).find(NS + "title").text == "FreeHandWork"
    pages = [ROOT / ("README" + suffix + ".md") for suffix in ("", ".ru", ".zh-CN", ".ja", ".ko", ".fr", ".es")]
    for page in pages:
        text = page.read_text(encoding="utf-8")
        assert text.startswith("# FreeHandWork\n")
        assert all(f"({other.name})" in text for other in pages)
        assert f"({banner})" in text and "(docs/windows.md)" in text
        assert "install.ps1" in text and "freehand login" in text
        for required in ("WinGet", "install-runtime.ps1", "freehand update --check", "freehand update --rollback",
                         "uninstall.ps1", "-RemoveFromPath", "fhw-stable", "ConPTY"):
            assert required in text, (page.name, required)
        assert "https://github.com/AgrippaLabs/FreeHandWork.git" in text
        for link in re.findall(r"\]\(([^)]+)\)", text):
            if not link.startswith(("https://", "#")):
                assert (ROOT / link.split("#")[0]).is_file(), (page, link)


def test_fork_guides_install_the_reviewed_source():
    docker = (ROOT / "docs/container.md").read_text(encoding="utf-8")
    harbor = (ROOT / "docs/benchmarks.md").read_text(encoding="utf-8")
    assert "COPY src/freehand/" in docker and "pip install --no-cache-dir /opt/fhw" in docker
    assert "python -m pip install . harbor" in harbor
    assert "git+https://github.com/microsoft/FreeHand" not in docker + harbor
    assert (ROOT / "docs/releases/0.1.5-fhw.1.md").is_file()
