#!/usr/bin/env python3
"""Apply fork customizations after syncing upstream commits or tags.

Idempotent and re-applied on every upstream sync so upstream changes never
silently reset the fork's applicationId, update feed, or launcher/splash icon.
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


def customize_icons() -> None:
    # Legacy raster icons (mdpi..xxxhdpi webp) from vector-rendered high-res sources
    # Copy vector fg/mono and splash color xmls from .fork/icons (persist across upstream checkouts)
    for vname in ("ic_launcher_fork_fg.xml", "ic_launcher_fork_mono.xml"):
        shutil.copyfile(ICON_SRC / vname, ROOT / "app/src/main/res/drawable" / vname)
    for vrel in ("values/splash_colors.xml", "values-night/splash_colors.xml"):
        dst_v = ROOT / "app/src/main/res" / vrel
        dst_v.parent.mkdir(parents=True, exist_ok=True)
        src_v = ICON_SRC / ("splash_colors_night.xml" if "night" in vrel else "splash_colors.xml")
        shutil.copyfile(src_v, dst_v)
    (ROOT / "app/src/main/res/drawable").mkdir(parents=True, exist_ok=True)
    for sub in ("mdpi", "hdpi", "xhdpi", "xxhdpi", "xxxhdpi"):
        dst_dir = ROOT / f"app/src/main/res/mipmap-{sub}"
        dst_dir.mkdir(parents=True, exist_ok=True)
        for name in ("ic_launcher.webp", "ic_launcher_round.webp"):
            shutil.copyfile(ICON_SRC / sub / name, dst_dir / name)
        splash_dst = dst_dir / "ic_launcher_splash.webp"
        shutil.copyfile(ICON_SRC / sub / "ic_launcher_round.webp", splash_dst)

    # Remove any stale PNG fg/mono so our vector XML drawables are used
    for bucket in ("mdpi", "hdpi", "xhdpi", "xxhdpi", "xxxhdpi"):
        for stale in ("ic_launcher_fork_fg.png", "ic_launcher_fork_mono.png"):
            f = ROOT / f"app/src/main/res/drawable-{bucket}/{stale}"
            if f.exists():
                f.unlink()

    for d in ("mipmap-anydpi-v26", "mipmap-anydpi-v33"):
        ad = ROOT / "app/src/main/res" / d
        ad.mkdir(parents=True, exist_ok=True)
        adaptive = (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
            '    <background android:drawable="@color/ic_launcher_fork_bg" />\n'
            '    <foreground android:drawable="@drawable/ic_launcher_fork_fg" />\n'
            '    <monochrome android:drawable="@drawable/ic_launcher_fork_mono" />\n'
            '</adaptive-icon>\n'
        )
        for name in ("ic_launcher.xml", "ic_launcher_round.xml", "ic_launcher_splash.xml"):
            (ad / name).write_text(adaptive, encoding="utf-8")

    colors = ROOT / "app/src/main/res/values/colors.xml"
    ctext = colors.read_text(encoding="utf-8")
    if "ic_launcher_fork_bg" not in ctext:
        ctext = ctext.replace("</resources>", '    <color name="ic_launcher_fork_bg">#FFFFFF</color>\n</resources>')
        colors.write_text(ctext, encoding="utf-8")

    # Splash theme background/icon and MainActivity/LauncherW theme
    for rel in ("app/src/main/res/values/themes.xml", "app/src/main/res/values-night/themes.xml"):
        tp = ROOT / rel
        t = tp.read_text(encoding="utf-8")
        if "Theme.App.Starting" in t:
            t = re.sub(r'windowSplashScreenBackground">[^<]+<', 'windowSplashScreenBackground">@color/ic_launcher_splash_bg<', t)
            t = re.sub(r'windowSplashScreenAnimatedIcon">[^<]+<', 'windowSplashScreenAnimatedIcon">@mipmap/ic_launcher_splash<', t)
        else:
            t = t.replace(
                "</resources>",
                '<style name="Theme.App.Starting" parent="Theme.SplashScreen">\n'
                '        <item name="windowSplashScreenBackground">@color/ic_launcher_splash_bg</item>\n'
                '        <item name="windowSplashScreenAnimatedIcon">@mipmap/ic_launcher_splash</item>\n'
                '        <item name="postSplashScreenTheme">@style/Base.AppTheme</item>\n'
                '    </style>\n</resources>',
            )
        tp.write_text(t, encoding="utf-8")

    mp = ROOT / "app/src/main/AndroidManifest.xml"
    m = mp.read_text(encoding="utf-8")
    for act in ("MainActivity", "LauncherW"):
        pat2 = re.compile(r'(<activity\s+android:name="(?:\.ui\.main\.)?' + act + r'"[^>]*?)(>)')
        def repl(mt):
            tag = mt.group(1)
            if "android:theme=" in tag:
                tag = re.sub(r'android:theme="[^"]*"', 'android:theme="@style/Theme.App.Starting"', tag)
            else:
                tag += '\n            android:theme="@style/Theme.App.Starting"'
            return tag + ">"
        m, n = pat2.subn(repl, m, count=1)
        if n == 0:
            raise SystemExit(f"[fork-custom] activity not found: {act}")
    mp.write_text(m, encoding="utf-8")


def main() -> None:
    customize_package_and_updates()
    customize_icons()
    MARKER.write_text("fork-package=io.legato.kazusa.fork\nicon=fandeng-vector\n", encoding="utf-8")
    print("[fork-custom] applied applicationId=io.legato.kazusa.fork, vector icon and splash theme")


if __name__ == "__main__":
    main()
