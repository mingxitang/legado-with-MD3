#!/usr/bin/env python3
"""Apply fork customizations after syncing upstream commits or tags.

Idempotent and re-applied on every upstream sync so upstream changes never
silently reset the fork's applicationId, update feed, or launcher icon.
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FORK_PACKAGE = "io.legato.kazusa.fork"
UPSTREAM_PACKAGE = "io.legato.kazusa"
FORK_REPO = "mingxitang/legado-with-MD3"
UPSTREAM_REPO = "HapeLee/legado-with-MD3"
ICON_SRC = ROOT / ".fork/icons"
MARKER = ROOT / ".fork-customization"


def replace_regex(text: str, pattern: str, repl: str, label: str) -> str:
    new_text, n = re.subn(pattern, repl, text, count=1, flags=re.S)
    if n == 0:
        raise SystemExit(f"[fork-custom] pattern not found: {label} ({pattern})")
    return new_text


def customize_package_and_updates() -> None:
    gradle = ROOT / "app/build.gradle.kts"
    gradle.write_text(
        replace_regex(
            gradle.read_text(encoding="utf-8"),
            r'applicationId\s*=\s*"[^"]+"',
            f'applicationId = "{FORK_PACKAGE}"',
            "applicationId",
        ),
        encoding="utf-8",
    )

    upd = ROOT / "app/src/main/java/io/legado/app/help/update/AppUpdateGitHub.kt"
    upd.write_text(
        replace_regex(
            upd.read_text(encoding="utf-8"),
            r'private const val repoPath\s*=\s*"[^"]+"',
            f'private const val repoPath = "{FORK_REPO}"',
            "update repoPath",
        ),
        encoding="utf-8",
    )

    # Google Services plugin requires a client entry matching applicationId.
    gs_path = ROOT / "app/google-services.json"
    data = json.loads(gs_path.read_text(encoding="utf-8"))
    clients = data.get("client", [])
    template = next(
        (c for c in clients
         if c.get("client_info", {}).get("android_client_info", {}).get("package_name") == UPSTREAM_PACKAGE),
        clients[0] if clients else None,
    )
    if template is None:
        raise SystemExit("[fork-custom] empty google-services.json client list")

    existing_pkgs = {
        c.get("client_info", {}).get("android_client_info", {}).get("package_name")
        for c in clients
    }
    for pkg in (FORK_PACKAGE, f"{FORK_PACKAGE}.debug"):
        if pkg not in existing_pkgs:
            clone = json.loads(json.dumps(template))
            clone["client_info"]["android_client_info"]["package_name"] = pkg
            clients.append(clone)
    data["client"] = clients
    gs_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def customize_label() -> None:
    mapping = {
        "values/strings.xml": "Legado Fork",
        "values-zh-rCN/strings.xml": "阅读 Fork",
        "values-zh-rHK/strings.xml": "閱讀 Fork",
        "values-zh-rTW/strings.xml": "閱讀 Fork",
    }
    for rel, label in mapping.items():
        p = ROOT / "app/src/main/res" / rel
        if p.is_file():
            text = p.read_text(encoding="utf-8")
            if "Fork" not in text.split('name="app_name"', 1)[-1].split("</string>", 1)[0]:
                p.write_text(
                    replace_regex(text, r'(<string name="app_name">)[^<]*(</string>)', rf'\g<1>{label}\2', f"app_name {rel}"),
                    encoding="utf-8",
                )


def customize_icons() -> None:
    # Main application icon (legacy + adaptive).
    for sub in ("mdpi", "hdpi", "xhdpi", "xxhdpi", "xxxhdpi"):
        dst_dir = ROOT / f"app/src/main/res/mipmap-{sub}"
        dst_dir.mkdir(parents=True, exist_ok=True)
        for name in ("ic_launcher.webp", "ic_launcher_round.webp"):
            shutil.copyfile(ICON_SRC / sub / name, dst_dir / name)

    shutil.copyfile(ICON_SRC / "drawable/ic_launcher.webp", ROOT / "app/src/main/res/drawable/ic_launcher.webp")

    adaptive_xml = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
        '    <background android:drawable="@color/ic_launcher_fork_bg" />\n'
        '    <foreground android:drawable="@drawable/ic_launcher_fork_fg" />\n'
        '    <monochrome android:drawable="@drawable/ic_launcher_fork_mono" />\n'
        '</adaptive-icon>\n'
    )
    for folder in ("mipmap-anydpi-v26", "mipmap-anydpi-v33"):
        d = ROOT / "app/src/main/res" / folder
        d.mkdir(parents=True, exist_ok=True)
        for name in ("ic_launcher.xml", "ic_launcher_round.xml"):
            (d / name).write_text(adaptive_xml, encoding="utf-8")

    for bucket in ("mdpi", "hdpi", "xhdpi", "xxhdpi", "xxxhdpi"):
        d = ROOT / f"app/src/main/res/drawable-{bucket}"
        d.mkdir(parents=True, exist_ok=True)
        for sub in ("ic_launcher_fork_fg.png", "ic_launcher_fork_mono.png"):
            shutil.copyfile(ICON_SRC / f"drawable-{bucket}/{sub}", d / sub)

    colors = ROOT / "app/src/main/res/values/colors.xml"
    ctext = colors.read_text(encoding="utf-8")
    if "ic_launcher_fork_bg" not in ctext:
        ctext = ctext.replace("</resources>", '    <color name="ic_launcher_fork_bg">#FFFFFF</color>\n</resources>')
        colors.write_text(ctext, encoding="utf-8")

    # Point the "iconMain" alias (LauncherW, default pref icon label) at our icon too.
    manifest_path = ROOT / "app/src/main/AndroidManifest.xml"
    mtext = manifest_path.read_text(encoding="utf-8")
    def fix_launcherw(match: re.Match) -> str:
        block = match.group(0)
        return re.sub(r'android:icon="[^"]+"', 'android:icon="@mipmap/ic_launcher"', block, count=1)
    mtext = re.sub(
        r'<activity\s+android:name="\.ui\.main\.LauncherW".*?</activity>',
        fix_launcherw,
        mtext,
        count=1,
        flags=re.S,
    )
    manifest_path.write_text(mtext, encoding="utf-8")


def main() -> None:
    customize_package_and_updates()
    customize_label()
    customize_icons()
    MARKER.write_text("fork-package=io.legato.kazusa.fork\nicon=fandeng\n", encoding="utf-8")
    print("[fork-custom] applied applicationId=io.legato.kazusa.fork, label, update feed and icon")


if __name__ == "__main__":
    main()
