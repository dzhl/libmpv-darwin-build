#!/usr/bin/env python3
"""
Build Libmpv.xcframework (mpv v0.41.0 + MPVKit 1.0.0 patches + mpv_instant_sub_switch.patch)
by reusing prebuilt dependency XCFrameworks from MPVKit 1.0.0.
"""

import hashlib
import os
import plistlib
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

MPV_VERSION = "v0.41.0"
MPV_URL = f"https://github.com/mpv-player/mpv/archive/refs/tags/{MPV_VERSION}.tar.gz"

BASE_XCFRAMEWORK_URL = "https://github.com/mpvkit/MPVKit/releases/download/1.0.0/Libmpv.xcframework.zip"

DEP_XCFRAMEWORKS = {
    "libavcodec": "https://github.com/mpvkit/MPVKit/releases/download/1.0.0/Libavcodec.xcframework.zip",
    "libavdevice": "https://github.com/mpvkit/MPVKit/releases/download/1.0.0/Libavdevice.xcframework.zip",
    "libavfilter": "https://github.com/mpvkit/MPVKit/releases/download/1.0.0/Libavfilter.xcframework.zip",
    "libavformat": "https://github.com/mpvkit/MPVKit/releases/download/1.0.0/Libavformat.xcframework.zip",
    "libavutil": "https://github.com/mpvkit/MPVKit/releases/download/1.0.0/Libavutil.xcframework.zip",
    "libswresample": "https://github.com/mpvkit/MPVKit/releases/download/1.0.0/Libswresample.xcframework.zip",
    "libswscale": "https://github.com/mpvkit/MPVKit/releases/download/1.0.0/Libswscale.xcframework.zip",
    "libplacebo": "https://github.com/mpvkit/libplacebo-build/releases/download/7.360.1/Libplacebo.xcframework.zip",
    "libass": "https://github.com/mpvkit/libass-build/releases/download/0.17.5/Libass.xcframework.zip",
    "freetype2": "https://github.com/mpvkit/libass-build/releases/download/0.17.5/Libfreetype.xcframework.zip",
    "fribidi": "https://github.com/mpvkit/libass-build/releases/download/0.17.5/Libfribidi.xcframework.zip",
    "harfbuzz": "https://github.com/mpvkit/libass-build/releases/download/0.17.5/Libharfbuzz.xcframework.zip",
    "libunibreak": "https://github.com/mpvkit/libass-build/releases/download/0.17.5/Libunibreak.xcframework.zip",
    "uchardet": "https://github.com/mpvkit/libuchardet-build/releases/download/0.0.8/Libuchardet.xcframework.zip",
    "vulkan": "https://github.com/mpvkit/moltenvk-build/releases/download/1.4.2/MoltenVK.xcframework.zip",
    "libbluray": "https://github.com/mpvkit/libbluray-build/releases/download/1.4.0/Libbluray.xcframework.zip",
    "luajit": "https://github.com/mpvkit/libluajit-build/releases/download/2.1.0-fix/Libluajit.xcframework.zip",
    "gmp": "https://github.com/mpvkit/gnutls-build/releases/download/3.8.11/gmp.xcframework.zip",
    "lcms2": "https://github.com/mpvkit/lcms2-build/releases/download/2.17.0/lcms2.xcframework.zip",
    "libdovi": "https://github.com/mpvkit/libdovi-build/releases/download/3.3.2/Libdovi.xcframework.zip",
    "dav1d": "https://github.com/mpvkit/libdav1d-build/releases/download/1.5.3/Libdav1d.xcframework.zip",
}

PC_META = {
    "libavcodec": ("libavcodec", "62.11.100", "libavutil libswresample"),
    "libavdevice": ("libavdevice", "62.1.100", "libavformat libavcodec libavutil"),
    "libavfilter": ("libavfilter", "11.4.100", "libavutil libswresample libswscale libavformat libavcodec"),
    "libavformat": ("libavformat", "62.3.100", "libavcodec libavutil"),
    "libavutil": ("libavutil", "60.8.100", ""),
    "libswresample": ("libswresample", "6.1.100", "libavutil"),
    "libswscale": ("libswscale", "9.1.100", "libavutil"),
    "libplacebo": ("libplacebo", "7.360.1", "lcms2 vulkan"),
    "libass": ("libass", "0.17.5", "freetype2 fribidi harfbuzz libunibreak"),
    "freetype2": ("freetype2", "26.2.20", ""),
    "fribidi": ("fribidi", "1.0.16", ""),
    "harfbuzz": ("harfbuzz", "10.0.0", "freetype2"),
    "libunibreak": ("libunibreak", "6.1.0", ""),
    "uchardet": ("uchardet", "0.0.8", ""),
    "vulkan": ("vulkan", "1.4.2", ""),
    "libbluray": ("libbluray", "1.4.0", ""),
    "luajit": ("luajit", "2.1.0", ""),
    "gmp": ("gmp", "6.3.0", ""),
    "lcms2": ("lcms2", "2.17.0", ""),
    "libdovi": ("dovi", "3.3.2", ""),
    "dav1d": ("dav1d", "1.5.3", ""),
}

TARGETS = [
    {
        "name": "ios-arm64",
        "slice": "ios-arm64",
        "os": "ios",
        "sdk": "iphoneos",
        "arch": "arm64",
        "meson_cpu_family": "aarch64",
        "meson_cpu": "arm64",
        "min_flag": "-miphoneos-version-min=15.0",
        "target_triple": "arm64-apple-ios15.0",
    },
    {
        "name": "ios-sim-arm64",
        "slice": "ios-arm64_x86_64-simulator",
        "os": "ios",
        "sdk": "iphonesimulator",
        "arch": "arm64",
        "meson_cpu_family": "aarch64",
        "meson_cpu": "arm64",
        "min_flag": "-mios-simulator-version-min=15.0",
        "target_triple": "arm64-apple-ios15.0-simulator",
    },
    {
        "name": "ios-sim-x86_64",
        "slice": "ios-arm64_x86_64-simulator",
        "os": "ios",
        "sdk": "iphonesimulator",
        "arch": "x86_64",
        "meson_cpu_family": "x86_64",
        "meson_cpu": "x86_64",
        "min_flag": "-mios-simulator-version-min=15.0",
        "target_triple": "x86_64-apple-ios15.0-simulator",
    },
    {
        "name": "macos-arm64",
        "slice": "macos-arm64_x86_64",
        "os": "macos",
        "sdk": "macosx",
        "arch": "arm64",
        "meson_cpu_family": "aarch64",
        "meson_cpu": "arm64",
        "min_flag": "-mmacosx-version-min=11.0",
        "target_triple": "arm64-apple-macos11.0",
    },
    {
        "name": "macos-x86_64",
        "slice": "macos-arm64_x86_64",
        "os": "macos",
        "sdk": "macosx",
        "arch": "x86_64",
        "meson_cpu_family": "x86_64",
        "meson_cpu": "x86_64",
        "min_flag": "-mmacosx-version-min=11.0",
        "target_triple": "x86_64-apple-macos11.0",
    },
]


def run(cmd, env=None, cwd=None):
    print(f"+ {' '.join(map(str, cmd))}", flush=True)
    subprocess.run(cmd, check=True, env=env, cwd=cwd)


def download(url: str, dest: Path):
    if dest.exists():
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {url} -> {dest}", flush=True)
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    urllib.request.urlretrieve(url, tmp)
    tmp.replace(dest)


def get_sdk_path(sdk: str) -> str:
    return subprocess.check_output(["xcrun", "--sdk", sdk, "--show-sdk-path"], text=True).strip()


def prepare_deps(work: Path, downloads: Path, slice_name: str, arch: str) -> Path:
    prefix = work / "deps" / f"{slice_name}-{arch}"
    if (prefix / ".ready").exists():
        return prefix
    inc_dir = prefix / "include"
    lib_dir = prefix / "lib"
    pc_dir = lib_dir / "pkgconfig"
    inc_dir.mkdir(parents=True, exist_ok=True)
    pc_dir.mkdir(parents=True, exist_ok=True)

    for key, url in DEP_XCFRAMEWORKS.items():
        zip_path = downloads / f"{key}.xcframework.zip"
        download(url, zip_path)
        extract_dir = work / "xc_extract" / key
        if not extract_dir.exists():
            extract_dir.mkdir(parents=True, exist_ok=True)
            run(["unzip", "-q", "-o", str(zip_path), "-d", str(extract_dir)])

        xcfw = next(extract_dir.glob("*.xcframework"))
        slice_dir = xcfw / slice_name
        if not slice_dir.exists():
            print(f"[warn] {key} missing slice {slice_name}", flush=True)
            continue

        fw_dir = next(slice_dir.glob("*.framework"))
        # Locate Headers (macOS uses Versions/A/Headers or Headers symlink)
        headers_dir = fw_dir / "Headers"
        if not headers_dir.exists():
            headers_dir = fw_dir / "Versions" / "A" / "Headers"
        if headers_dir.exists():
            for item in headers_dir.iterdir():
                dst = inc_dir / item.name
                if item.is_dir():
                    shutil.copytree(item, dst, dirs_exist_ok=True, symlinks=False)
                else:
                    shutil.copy2(item, dst)

        # Locate binary
        fw_name = fw_dir.stem
        bin_path = fw_dir / fw_name
        if not bin_path.exists():
            bin_path = fw_dir / "Versions" / "A" / fw_name
        out_lib = lib_dir / f"{key if key.startswith('lib') else 'lib' + key}.a"
        if key == "freetype2":
            out_lib = lib_dir / "libfreetype.a"
        elif key == "vulkan":
            out_lib = lib_dir / "libMoltenVK.a"
        elif key == "libdovi":
            out_lib = lib_dir / "libdovi.a"
        elif key == "dav1d":
            out_lib = lib_dir / "libdav1d.a"
        elif key == "uchardet":
            out_lib = lib_dir / "libuchardet.a"
        elif key == "fribidi":
            out_lib = lib_dir / "libfribidi.a"
        elif key == "harfbuzz":
            out_lib = lib_dir / "libharfbuzz.a"
        elif key == "gmp":
            out_lib = lib_dir / "libgmp.a"
        elif key == "lcms2":
            out_lib = lib_dir / "liblcms2.a"
        elif key == "luajit":
            out_lib = lib_dir / "libluajit-5.1.a"

        # Extract thin slice if fat binary, otherwise copy
        lipo_info = subprocess.check_output(["lipo", "-info", str(bin_path)], text=True)
        if "Non-fat" in lipo_info:
            shutil.copy2(bin_path, out_lib)
        else:
            run(["lipo", str(bin_path), "-thin", arch, "-output", str(out_lib)])

        pc_name, ver, req = PC_META[key]
        lib_flag = out_lib.stem[3:]  # strip 'lib'
        # luajit header is under luajit-2.1 or direct
        extra_cflags = ""
        if key == "luajit" and (inc_dir / "luajit-2.1").exists():
            extra_cflags = " -I${includedir}/luajit-2.1"
        elif key == "freetype2" and (inc_dir / "freetype2").exists():
            extra_cflags = " -I${includedir}/freetype2"
        elif key == "fribidi" and (inc_dir / "fribidi").exists():
            extra_cflags = " -I${includedir}/fribidi"
        elif key == "harfbuzz" and (inc_dir / "harfbuzz").exists():
            extra_cflags = " -I${includedir}/harfbuzz"

        pc_content = (
            f"prefix={prefix}\n"
            f"includedir=${{prefix}}/include\n"
            f"libdir=${{prefix}}/lib\n\n"
            f"Name: {pc_name}\n"
            f"Description: {pc_name}\n"
            f"Version: {ver}\n"
            f"Requires: {req}\n"
            f"Libs: -L${{libdir}} -l{lib_flag}\n"
            f"Cflags: -I${{includedir}}{extra_cflags}\n"
        )
        (pc_dir / f"{pc_name}.pc").write_text(pc_content)

    # Also expose vulkan.pc alias if needed
    (prefix / ".ready").write_text("ok")
    return prefix


def prepare_mpv_source(repo_root: Path, work: Path, downloads: Path) -> Path:
    mpv_tar = downloads / f"mpv-{MPV_VERSION}.tar.gz"
    download(MPV_URL, mpv_tar)
    src_dir = work / "mpv-src"
    if src_dir.exists():
        return src_dir
    tmp_extract = work / "mpv-extract"
    if tmp_extract.exists():
        shutil.rmtree(tmp_extract)
    with tarfile.open(mpv_tar) as tf:
        tf.extractall(tmp_extract)
    extracted = next(tmp_extract.iterdir())
    shutil.move(str(extracted), str(src_dir))

    # src_dir 位于工作流 checkout 仓库内部，必须初始化独立 git 仓库，
    # 否则 git apply 会按外层仓库根路径解析并静默 "Skipped patch"
    run(["git", "init", "-q"], cwd=src_dir)

    patches = [
        repo_root / "patches" / "0001-player-add-moltenvk-context.patch",
        repo_root / "patches" / "0002-revert-build-static.patch",
        repo_root / "patches" / "0003-enable-avfoundation-ao-tvos.patch",
        repo_root / "patches" / "mpv_instant_sub_switch.patch",
    ]
    for p in patches:
        print(f"Applying patch: {p.name}", flush=True)
        # git apply tolerates CRLF patch files (patch -p1 does not)
        out = subprocess.run(
            ["git", "apply", "--ignore-whitespace", "--whitespace=nowarn", "-v", str(p)],
            cwd=src_dir, capture_output=True, text=True,
        )
        print(out.stdout + out.stderr, flush=True)
        if out.returncode != 0 or "Skipped patch" in (out.stdout + out.stderr):
            raise SystemExit(f"Patch failed or skipped: {p.name}")
    return src_dir


def build_target(target: dict, src_dir: Path, deps_prefix: Path, work: Path) -> Path:
    name = target["name"]
    build_dir = work / "build" / name
    install_dir = work / "install" / name
    if (install_dir / "lib" / "libmpv.a").exists():
        return install_dir
    if build_dir.exists():
        shutil.rmtree(build_dir)

    sdk_path = get_sdk_path(target["sdk"])
    cc = subprocess.check_output(["xcrun", "--sdk", target["sdk"], "--find", "clang"], text=True).strip()
    cxx = subprocess.check_output(["xcrun", "--sdk", target["sdk"], "--find", "clang++"], text=True).strip()
    ar = subprocess.check_output(["xcrun", "--sdk", target["sdk"], "--find", "ar"], text=True).strip()
    strip = subprocess.check_output(["xcrun", "--sdk", target["sdk"], "--find", "strip"], text=True).strip()

    common_flags = [
        "-arch", target["arch"],
        "-isysroot", sdk_path,
        target["min_flag"],
        f"-I{deps_prefix / 'include'}",
        "-Wno-error=incompatible-function-pointer-types",
        "-O2",
    ]
    link_flags = [
        "-arch", target["arch"],
        "-isysroot", sdk_path,
        target["min_flag"],
    ]

    cross_file = work / f"cross-{name}.ini"
    cross_file.write_text(
        f"[binaries]\n"
        f"c = '{cc}'\n"
        f"cpp = '{cxx}'\n"
        f"ar = '{ar}'\n"
        f"strip = '{strip}'\n"
        f"pkg-config = 'pkg-config'\n\n"
        f"[built-in options]\n"
        f"c_args = {common_flags!r}\n"
        f"cpp_args = {common_flags!r}\n"
        f"objc_args = {common_flags!r}\n"
        f"c_link_args = {link_flags!r}\n\n"
        f"[host_machine]\n"
        f"system = 'darwin'\n"
        f"cpu_family = '{target['meson_cpu_family']}'\n"
        f"cpu = '{target['meson_cpu']}'\n"
        f"endian = 'little'\n"
    )

    meson_args = [
        "meson", "setup", str(build_dir), str(src_dir),
        f"--cross-file={cross_file}",
        f"--prefix={install_dir}",
        "--default-library=static",
        "-Dlibmpv=true",
        "-Dcplayer=false",
        "-Dgl=enabled",
        "-Dplain-gl=enabled",
        "-Diconv=enabled",
        "-Duchardet=enabled",
        "-Dvulkan=enabled",
        "-Dmoltenvk=enabled",
        "-Dlibbluray=enabled",
        "-Djavascript=disabled",
        "-Dzimg=disabled",
        "-Djpeg=disabled",
        "-Dvapoursynth=disabled",
        "-Drubberband=disabled",
        "-Dgpl=false",
        "-Dswift-build=disabled",
        "-Dvideotoolbox-pl=enabled",
        "-Davfoundation=enabled",
    ]
    if target["os"] == "macos":
        meson_args += [
            "-Dcocoa=enabled",
            "-Dcoreaudio=enabled",
            "-Dgl-cocoa=enabled",
            "-Dvideotoolbox-gl=enabled",
            "-Dlua=luajit",
        ]
    else:
        meson_args += [
            "-Dvideotoolbox-gl=disabled",
            "-Daudiounit=enabled",
            "-Dcoreaudio=disabled",
            "-Dlua=disabled",
            "-Dios-gl=enabled",
        ]

    env = os.environ.copy()
    env["PKG_CONFIG_LIBDIR"] = str(deps_prefix / "lib" / "pkgconfig")
    env["PKG_CONFIG_PATH"] = str(deps_prefix / "lib" / "pkgconfig")
    env["SDKROOT"] = sdk_path

    run(meson_args, env=env)
    run(["meson", "compile", "-C", str(build_dir)], env=env)
    run(["meson", "install", "-C", str(build_dir)], env=env)
    return install_dir


def main():
    repo_root = Path(__file__).resolve().parent.parent
    work = repo_root / "build_mpvkit"
    downloads = work / "downloads"
    out_dir = repo_root / "dist"
    out_dir.mkdir(parents=True, exist_ok=True)

    src_dir = prepare_mpv_source(repo_root, work, downloads)

    built = {}
    for t in TARGETS:
        deps_prefix = prepare_deps(work, downloads, t["slice"], t["arch"])
        built[t["name"]] = build_target(t, src_dir, deps_prefix, work)

    # Download base Libmpv.xcframework.zip and replace ios-arm64, ios-sim, macos binaries
    base_zip = downloads / "Libmpv-base.xcframework.zip"
    download(BASE_XCFRAMEWORK_URL, base_zip)
    xc_work = work / "xc_repack"
    if xc_work.exists():
        shutil.rmtree(xc_work)
    xc_work.mkdir(parents=True, exist_ok=True)
    run(["unzip", "-q", "-o", str(base_zip), "-d", str(xc_work)])

    xcfw = xc_work / "Libmpv.xcframework"
    # 1. ios-arm64
    shutil.copy2(
        built["ios-arm64"] / "lib" / "libmpv.a",
        xcfw / "ios-arm64" / "Libmpv.framework" / "Libmpv",
    )
    # 2. ios-arm64_x86_64-simulator
    run([
        "lipo", "-create",
        str(built["ios-sim-arm64"] / "lib" / "libmpv.a"),
        str(built["ios-sim-x86_64"] / "lib" / "libmpv.a"),
        "-output",
        str(xcfw / "ios-arm64_x86_64-simulator" / "Libmpv.framework" / "Libmpv"),
    ])
    # 3. macos-arm64_x86_64
    run([
        "lipo", "-create",
        str(built["macos-arm64"] / "lib" / "libmpv.a"),
        str(built["macos-x86_64"] / "lib" / "libmpv.a"),
        "-output",
        str(xcfw / "macos-arm64_x86_64" / "Libmpv.framework" / "Versions" / "A" / "Libmpv"),
    ])

    # Verify our patch string is compiled into all 3 binaries
    for label, bin_p in [
        ("ios-arm64", xcfw / "ios-arm64" / "Libmpv.framework" / "Libmpv"),
        ("ios-sim", xcfw / "ios-arm64_x86_64-simulator" / "Libmpv.framework" / "Libmpv"),
        ("macos", xcfw / "macos-arm64_x86_64" / "Libmpv.framework" / "Versions" / "A" / "Libmpv"),
    ]:
        raw = bin_p.read_bytes()
        assert b"instant subtitle switch" in raw, f"{label} missing instant subtitle switch!"
        print(f"[verified] {label}: instant subtitle switch present ({len(raw)} bytes)", flush=True)

    # Zip preserving symlinks (-y)
    out_zip = out_dir / "Libmpv.xcframework.zip"
    if out_zip.exists():
        out_zip.unlink()
    run(["zip", "-r", "-y", str(out_zip), "Libmpv.xcframework"], cwd=xc_work)

    sha256 = hashlib.sha256(out_zip.read_bytes()).hexdigest()
    (out_dir / "Libmpv.xcframework.checksum.txt").write_text(sha256 + "\n")
    print(f"Built {out_zip} (sha256={sha256})", flush=True)


if __name__ == "__main__":
    main()
