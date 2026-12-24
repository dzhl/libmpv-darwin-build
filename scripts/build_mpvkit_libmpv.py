#!/usr/bin/env python3
"""
Build Libmpv.xcframework + GPL FFmpeg n9.1 XCFrameworks (with libdavs2 AVS2 + libuavs3d AVS3)
from mpv v0.42.0 + MPVKit 1.1.1 patches + mpv_instant_sub_switch.patch + mpv_ad_orender.patch,
reusing all non-FFmpeg prebuilt *-all.zip SDK bundles from MPVKit 1.1.1.
"""

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

MPV_VERSION = "v0.42.0"
MPV_URL = f"https://github.com/mpv-player/mpv/archive/refs/tags/{MPV_VERSION}.tar.gz"
FFMPEG_VERSION = "n9.1"
FFMPEG_URL = f"https://github.com/FFmpeg/FFmpeg/archive/refs/tags/{FFMPEG_VERSION}.tar.gz"
DAVS2_GIT = "https://github.com/saindriches/davs2.git"

MPVKIT_RELEASE = "https://github.com/mpvkit/MPVKit/releases/download/1.1.1"
BASE_XCFRAMEWORK_URL = f"{MPVKIT_RELEASE}/Libmpv.xcframework.zip"

FFMPEG_LIBS = [
    ("Libavcodec", "libavcodec.a"),
    ("Libavdevice", "libavdevice.a"),
    ("Libavfilter", "libavfilter.a"),
    ("Libavformat", "libavformat.a"),
    ("Libavutil", "libavutil.a"),
    ("Libswresample", "libswresample.a"),
    ("Libswscale", "libswscale.a"),
]

# Reuse all non-FFmpeg prebuilt dependencies from MPVKit 1.1.1
ALL_BUNDLES = {
    "libplacebo": "https://github.com/mpvkit/libplacebo-build/releases/download/7.387.0/libplacebo-all.zip",
    "libass": "https://github.com/mpvkit/libass-build/releases/download/0.17.5/libass-all.zip",
    "libfreetype": "https://github.com/mpvkit/libass-build/releases/download/0.17.5/libfreetype-all.zip",
    "libfribidi": "https://github.com/mpvkit/libass-build/releases/download/0.17.5/libfribidi-all.zip",
    "libharfbuzz": "https://github.com/mpvkit/libass-build/releases/download/0.17.5/libharfbuzz-all.zip",
    "libunibreak": "https://github.com/mpvkit/libass-build/releases/download/0.17.5/libunibreak-all.zip",
    "moltenvk": "https://github.com/mpvkit/moltenvk-build/releases/download/1.4.2/MoltenVK-all.zip",
    "libuchardet": "https://github.com/mpvkit/libuchardet-build/releases/download/0.0.8/libuchardet-all.zip",
    "libbluray": "https://github.com/mpvkit/libbluray-build/releases/download/1.4.0/libbluray-all.zip",
    "libluajit": "https://github.com/mpvkit/libluajit-build/releases/download/2.1.0-fix/libluajit-all.zip",
    "gmp": "https://github.com/mpvkit/gnutls-build/releases/download/3.8.11/gmp-all.zip",
    "nettle": "https://github.com/mpvkit/gnutls-build/releases/download/3.8.11/nettle-all.zip",
    "gnutls": "https://github.com/mpvkit/gnutls-build/releases/download/3.8.11/gnutls-all.zip",
    "openssl": "https://github.com/mpvkit/openssl-build/releases/download/3.3.5/openssl-all.zip",
    "lcms2": "https://github.com/mpvkit/lcms2-build/releases/download/2.17.0/lcms2-all.zip",
    "libdovi": "https://github.com/mpvkit/libdovi-build/releases/download/3.3.2/libdovi-all.zip",
    "libdav1d": "https://github.com/mpvkit/libdav1d-build/releases/download/1.5.3/libdav1d-all.zip",
    "libshaderc": "https://github.com/mpvkit/libshaderc-build/releases/download/2025.5.0/libshaderc-all.zip",
    "libuavs3d": "https://github.com/mpvkit/libuavs3d-build/releases/download/1.2.1-fix/libuavs3d-all.zip",
}

TARGETS = [
    {
        "name": "ios-arm64",
        "plat": "ios",
        "os": "ios",
        "sdk": "iphoneos",
        "arch": "arm64",
        "ffmpeg_arch": "aarch64",
        "host_triple": "aarch64-apple-darwin",
        "meson_cpu_family": "aarch64",
        "meson_cpu": "arm64",
        "min_flag": "-miphoneos-version-min=15.0",
    },
    {
        "name": "ios-sim-arm64",
        "plat": "isimulator",
        "os": "ios",
        "sdk": "iphonesimulator",
        "arch": "arm64",
        "ffmpeg_arch": "aarch64",
        "host_triple": "aarch64-apple-darwin",
        "meson_cpu_family": "aarch64",
        "meson_cpu": "arm64",
        "min_flag": "-mios-simulator-version-min=15.0",
    },
    {
        "name": "ios-sim-x86_64",
        "plat": "isimulator",
        "os": "ios",
        "sdk": "iphonesimulator",
        "arch": "x86_64",
        "ffmpeg_arch": "x86_64",
        "host_triple": "x86_64-apple-darwin",
        "meson_cpu_family": "x86_64",
        "meson_cpu": "x86_64",
        "min_flag": "-mios-simulator-version-min=15.0",
    },
    {
        "name": "macos-arm64",
        "plat": "macos",
        "os": "macos",
        "sdk": "macosx",
        "arch": "arm64",
        "ffmpeg_arch": "aarch64",
        "host_triple": "aarch64-apple-darwin",
        "meson_cpu_family": "aarch64",
        "meson_cpu": "arm64",
        "min_flag": "-mmacosx-version-min=11.0",
    },
    {
        "name": "macos-x86_64",
        "plat": "macos",
        "os": "macos",
        "sdk": "macosx",
        "arch": "x86_64",
        "ffmpeg_arch": "x86_64",
        "host_triple": "x86_64-apple-darwin",
        "meson_cpu_family": "x86_64",
        "meson_cpu": "x86_64",
        "min_flag": "-mmacosx-version-min=11.0",
    },
]


def ncpu() -> int:
    try:
        return int(subprocess.check_output(["sysctl", "-n", "hw.ncpu"], text=True).strip())
    except Exception:
        return 4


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


def prepare_deps(work: Path, downloads: Path, plat: str, arch: str, sdk_path: str) -> Path:
    prefix = work / "deps" / f"{plat}-{arch}"
    if (prefix / ".ready").exists():
        return prefix
    inc_dir = prefix / "include"
    lib_dir = prefix / "lib"
    pc_dir = lib_dir / "pkgconfig"
    inc_dir.mkdir(parents=True, exist_ok=True)
    lib_dir.mkdir(parents=True, exist_ok=True)
    pc_dir.mkdir(parents=True, exist_ok=True)

    for key, url in ALL_BUNDLES.items():
        zip_path = downloads / f"{key}-all.zip"
        download(url, zip_path)
        extract_dir = work / "all_extract" / key
        if not extract_dir.exists():
            extract_dir.mkdir(parents=True, exist_ok=True)
            run(["unzip", "-q", "-o", str(zip_path), "-d", str(extract_dir)])

        for cand_inc in [
            extract_dir / "include",
            extract_dir / "lib" / plat / "thin" / arch / "include",
        ]:
            if cand_inc.is_dir():
                shutil.copytree(cand_inc, inc_dir, dirs_exist_ok=True, symlinks=True)

        thin_lib = extract_dir / "lib" / plat / "thin" / arch / "lib"
        if thin_lib.is_dir():
            for a_file in thin_lib.glob("*.a"):
                shutil.copy2(a_file, lib_dir / a_file.name)

        for cand_pc_dir in [
            extract_dir / "pkgconfig-example" / plat / arch,
            extract_dir / "lib" / plat / "thin" / arch / "lib" / "pkgconfig",
        ]:
            if cand_pc_dir.is_dir():
                for pc_file in cand_pc_dir.glob("*.pc"):
                    text = pc_file.read_text(encoding="utf-8", errors="replace")
                    has_prefix = re.search(r"(?m)^prefix=", text) is not None
                    text = re.sub(r"(?m)^prefix=.*$", f"prefix={prefix}", text)
                    if not has_prefix:
                        text = re.sub(r"(?m)^includedir=.*$", f"includedir={inc_dir}", text)
                        text = re.sub(r"(?m)^libdir=.*$", f"libdir={lib_dir}", text)
                    else:
                        text = re.sub(r"(?m)^includedir=/[^\r\n]*/include(.*)$", rf"includedir={inc_dir}\1", text)
                        text = re.sub(r"(?m)^libdir=/[^\r\n]*/lib(.*)$", rf"libdir={lib_dir}\1", text)
                    (pc_dir / pc_file.name).write_text(text, encoding="utf-8")

    sys_pcs = {
        "libxml-2.0.pc": (
            f"Name: libXML\nDescription: libXML library\nVersion: 2.9.13\n"
            f"Libs: -lxml2\nCflags: -I{sdk_path}/usr/include/libxml2\n"
        ),
        "zlib.pc": "Name: zlib\nDescription: zlib compression library\nVersion: 1.2.12\nLibs: -lz\n",
        "bzip2.pc": "Name: bzip2\nDescription: bzip2 compression library\nVersion: 1.0.8\nLibs: -lbz2\n",
        "iconv.pc": "Name: iconv\nDescription: iconv library\nVersion: 1.0\nLibs: -liconv\n",
    }
    for name, content in sys_pcs.items():
        if not (pc_dir / name).exists():
            (pc_dir / name).write_text(content, encoding="utf-8")

    (prefix / ".ready").write_text("ok", encoding="utf-8")
    return prefix


def prepare_davs2_source(work: Path) -> Path:
    src = work / "davs2-src"
    if not src.exists():
        run(["git", "clone", "--depth", "1", DAVS2_GIT, str(src)])
    return src


def prepare_ffmpeg_source(work: Path, downloads: Path) -> Path:
    tar_path = downloads / f"ffmpeg-{FFMPEG_VERSION}.tar.gz"
    download(FFMPEG_URL, tar_path)
    src_dir = work / "ffmpeg-src"
    if src_dir.exists():
        return src_dir
    tmp = work / "ffmpeg-extract"
    if tmp.exists():
        shutil.rmtree(tmp)
    with tarfile.open(tar_path) as tf:
        tf.extractall(tmp)
    extracted = next(tmp.iterdir())
    shutil.move(str(extracted), str(src_dir))
    return src_dir


def build_davs2(target: dict, davs2_src: Path, deps_prefix: Path, sdk_path: str, work: Path):
    if (deps_prefix / "lib" / "libdavs2.a").exists():
        return
    name = target["name"]
    build_root = work / "davs2-build" / name
    if build_root.exists():
        shutil.rmtree(build_root)
    shutil.copytree(davs2_src, build_root)

    cc = subprocess.check_output(["xcrun", "--sdk", target["sdk"], "--find", "clang"], text=True).strip()
    cxx = subprocess.check_output(["xcrun", "--sdk", target["sdk"], "--find", "clang++"], text=True).strip()
    ar = subprocess.check_output(["xcrun", "--sdk", target["sdk"], "--find", "ar"], text=True).strip()
    ranlib = subprocess.check_output(["xcrun", "--sdk", target["sdk"], "--find", "ranlib"], text=True).strip()

    flags = f"-arch {target['arch']} -isysroot {sdk_path} {target['min_flag']} -O2 -fPIC"
    env = os.environ.copy()
    env["CONF"] = "1"
    env["CC"] = f"{cc} {flags}"
    env["CXX"] = f"{cxx} {flags}"
    env["AR"] = ar
    env["RANLIB"] = ranlib

    cfg_dir = build_root / "build" / "linux"
    run(
        [
            "./configure",
            f"--host={target['host_triple']}",
            f"--prefix={deps_prefix}",
            "--disable-cli",
            "--bit-depth=10",
            "--disable-asm",
            f"--extra-cflags={flags}",
            f"--extra-cxxflags={flags}",
            f"--extra-ldflags=-arch {target['arch']} -isysroot {sdk_path} {target['min_flag']}",
        ],
        env=env,
        cwd=cfg_dir,
    )
    run(["make", f"-j{ncpu()}"], env=env, cwd=cfg_dir)
    run(["make", "install"], env=env, cwd=cfg_dir)

    pc_path = deps_prefix / "lib" / "pkgconfig" / "davs2.pc"
    if pc_path.exists():
        pc_text = pc_path.read_text(encoding="utf-8")
        pc_text = pc_text.replace("-lstdc++", "-lc++")
        if "-lc++" not in pc_text:
            pc_text = re.sub(r"(?m)^(Libs:.*)$", r"\1 -lc++", pc_text)
        pc_path.write_text(pc_text, encoding="utf-8")


def build_ffmpeg(target: dict, ffmpeg_src: Path, deps_prefix: Path, sdk_path: str, work: Path):
    if (deps_prefix / "lib" / "libavcodec.a").exists() and (deps_prefix / ".ffmpeg_gpl_ready").exists():
        return
    name = target["name"]
    build_dir = work / "ffmpeg-build" / name
    if build_dir.exists():
        shutil.rmtree(build_dir)
    build_dir.mkdir(parents=True, exist_ok=True)

    cc = subprocess.check_output(["xcrun", "--sdk", target["sdk"], "--find", "clang"], text=True).strip()
    cxx = subprocess.check_output(["xcrun", "--sdk", target["sdk"], "--find", "clang++"], text=True).strip()
    ar = subprocess.check_output(["xcrun", "--sdk", target["sdk"], "--find", "ar"], text=True).strip()
    ranlib = subprocess.check_output(["xcrun", "--sdk", target["sdk"], "--find", "ranlib"], text=True).strip()
    strip = subprocess.check_output(["xcrun", "--sdk", target["sdk"], "--find", "strip"], text=True).strip()

    cflags = f"-arch {target['arch']} -isysroot {sdk_path} {target['min_flag']} -I{deps_prefix / 'include'} -O2"
    ldflags = f"-arch {target['arch']} -isysroot {sdk_path} {target['min_flag']} -L{deps_prefix / 'lib'}"

    env = os.environ.copy()
    env["PKG_CONFIG_LIBDIR"] = str(deps_prefix / "lib" / "pkgconfig")
    env["PKG_CONFIG_PATH"] = str(deps_prefix / "lib" / "pkgconfig")
    # Do NOT export SDKROOT here: FFmpeg probes the macOS host compiler (host_cc)
    # and setting SDKROOT to iPhoneOS.sdk breaks host C11 header checks.
    env.pop("SDKROOT", None)

    cfg = [
        str(ffmpeg_src / "configure"),
        f"--prefix={deps_prefix}",
        "--target-os=darwin",
        f"--arch={target['ffmpeg_arch']}",
        "--enable-cross-compile",
        f"--cc={cc}",
        f"--cxx={cxx}",
        f"--ar={ar}",
        f"--ranlib={ranlib}",
        f"--strip={strip}",
        "--pkg-config=pkg-config",
        "--pkg-config-flags=--static",
        f"--extra-cflags={cflags}",
        f"--extra-cxxflags={cflags}",
        f"--extra-ldflags={ldflags}",
        "--enable-gpl",
        "--enable-version3",
        "--enable-static",
        "--disable-shared",
        "--disable-programs",
        "--disable-doc",
        "--disable-debug",
        "--enable-pic",
        "--enable-optimizations",
        "--enable-avcodec",
        "--enable-avformat",
        "--enable-avfilter",
        "--enable-avutil",
        "--enable-avdevice",
        "--enable-swresample",
        "--enable-swscale",
        "--disable-indevs",
        "--disable-outdevs",
        "--disable-vulkan",
        "--enable-videotoolbox",
        "--enable-audiotoolbox",
        "--enable-gnutls",
        "--enable-libdav1d",
        "--enable-libdavs2",
        "--enable-libuavs3d",
        "--enable-libxml2",
        "--enable-zlib",
        "--enable-bzlib",
        "--enable-iconv",
        "--enable-network",
    ]
    if target["arch"] == "arm64":
        cfg.append("--enable-neon")
    else:
        cfg.append("--disable-x86asm")

    try:
        run(cfg, env=env, cwd=build_dir)
    except subprocess.CalledProcessError:
        cfg_log = build_dir / "ffbuild" / "config.log"
        if cfg_log.exists():
            print("=== FFmpeg config.log tail ===", flush=True)
            print("\n".join(cfg_log.read_text(errors="replace").splitlines()[-60:]), flush=True)
        raise

    run(["make", f"-j{ncpu()}"], env=env, cwd=build_dir)
    run(["make", "install"], env=env, cwd=build_dir)

    # Merge libdavs2.a into libavcodec.a so consumers don't need a new XCFramework target
    avcodec_a = deps_prefix / "lib" / "libavcodec.a"
    davs2_a = deps_prefix / "lib" / "libdavs2.a"
    merged_a = deps_prefix / "lib" / "libavcodec_merged.a"
    run(["libtool", "-static", "-o", str(merged_a), str(avcodec_a), str(davs2_a)])
    shutil.move(str(merged_a), str(avcodec_a))

    (deps_prefix / ".ffmpeg_gpl_ready").write_text("ok", encoding="utf-8")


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

    run(["git", "init", "-q"], cwd=src_dir)

    patches = [
        repo_root / "patches" / "0001-player-add-moltenvk-context.patch",
        repo_root / "patches" / "0002-revert-build-static.patch",
        repo_root / "patches" / "0003-enable-avfoundation-ao-tvos.patch",
        repo_root / "patches" / "0004-default-tls-verify-off.patch",
        repo_root / "patches" / "mpv_instant_sub_switch.patch",
        repo_root / "patches" / "mpv_ad_orender.patch",
    ]
    for p in patches:
        print(f"Applying patch: {p.name}", flush=True)
        out = subprocess.run(
            ["git", "apply", "--ignore-whitespace", "--whitespace=nowarn", "-v", str(p)],
            cwd=src_dir,
            capture_output=True,
            text=True,
        )
        print(out.stdout + out.stderr, flush=True)
        if out.returncode != 0 or "Skipped patch" in (out.stdout + out.stderr):
            raise SystemExit(f"Patch failed or skipped: {p.name}")
    return src_dir


def build_target(target: dict, src_dir: Path, deps_prefix: Path, sdk_path: str, work: Path) -> Path:
    name = target["name"]
    build_dir = work / "build" / name
    install_dir = work / "install" / name
    if (install_dir / "lib" / "libmpv.a").exists():
        return install_dir
    if build_dir.exists():
        shutil.rmtree(build_dir)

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
    luajit_inc = deps_prefix / "include" / "luajit-2.1"
    if luajit_inc.is_dir():
        common_flags.append(f"-I{luajit_inc}")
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
        f"objc = '{cc}'\n"
        f"objcpp = '{cxx}'\n"
        f"ar = '{ar}'\n"
        f"strip = '{strip}'\n"
        f"pkg-config = 'pkg-config'\n\n"
        f"[built-in options]\n"
        f"c_args = {common_flags!r}\n"
        f"cpp_args = {common_flags!r}\n"
        f"objc_args = {common_flags!r}\n"
        f"objcpp_args = {common_flags!r}\n"
        f"c_link_args = {link_flags!r}\n\n"
        f"[host_machine]\n"
        f"system = 'darwin'\n"
        f"cpu_family = '{target['meson_cpu_family']}'\n"
        f"cpu = '{target['meson_cpu']}'\n"
        f"endian = 'little'\n",
        encoding="utf-8",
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
        "-Dlibcurl=disabled",
        "-Dgpl=true",
        "-Dvideotoolbox-pl=enabled",
        "-Davfoundation=enabled",
    ]
    if target["os"] == "macos":
        meson_args += [
            f"-Dswift-flags=-sdk {sdk_path} -target {target['arch']}-apple-macos11.0",
            "-Dcocoa=enabled",
            "-Dcoreaudio=enabled",
            "-Dgl-cocoa=enabled",
            "-Dvideotoolbox-gl=enabled",
            "-Dlua=luajit",
        ]
    else:
        meson_args += [
            "-Dvideotoolbox-gl=disabled",
            "-Dswift-build=disabled",
            "-Daudiounit=enabled",
            "-Dcoreaudio=disabled",
            "-Dlua=disabled",
            "-Dios-gl=enabled",
        ]

    env = os.environ.copy()
    env["PKG_CONFIG_LIBDIR"] = str(deps_prefix / "lib" / "pkgconfig")
    env["PKG_CONFIG_PATH"] = str(deps_prefix / "lib" / "pkgconfig")
    # Do NOT export SDKROOT here: FFmpeg probes the macOS host compiler (host_cc)
    # and setting SDKROOT to iPhoneOS.sdk breaks host C11 header checks.
    env.pop("SDKROOT", None)

    run(meson_args, env=env)
    run(["meson", "compile", "-C", str(build_dir)], env=env)
    run(["meson", "install", "-C", str(build_dir)], env=env)
    return install_dir


def repack_xcframework(
    fw_name: str,
    base_url: str,
    ios_arm64_lib: Path,
    ios_sim_arm64_lib: Path,
    ios_sim_x64_lib: Path,
    macos_arm64_lib: Path,
    macos_x64_lib: Path,
    work: Path,
    downloads: Path,
    out_dir: Path,
) -> tuple[Path, str]:
    base_zip = downloads / f"{fw_name}-base.xcframework.zip"
    download(base_url, base_zip)
    xc_work = work / "xc_repack" / fw_name
    if xc_work.exists():
        shutil.rmtree(xc_work)
    xc_work.mkdir(parents=True, exist_ok=True)
    run(["unzip", "-q", "-o", str(base_zip), "-d", str(xc_work)])

    xcfw = xc_work / f"{fw_name}.xcframework"
    shutil.copy2(ios_arm64_lib, xcfw / "ios-arm64" / f"{fw_name}.framework" / fw_name)
    run([
        "lipo", "-create",
        str(ios_sim_arm64_lib),
        str(ios_sim_x64_lib),
        "-output",
        str(xcfw / "ios-arm64_x86_64-simulator" / f"{fw_name}.framework" / fw_name),
    ])
    run([
        "lipo", "-create",
        str(macos_arm64_lib),
        str(macos_x64_lib),
        "-output",
        str(xcfw / "macos-arm64_x86_64" / f"{fw_name}.framework" / "Versions" / "A" / fw_name),
    ])

    out_zip = out_dir / f"{fw_name}.xcframework.zip"
    if out_zip.exists():
        out_zip.unlink()
    run(["zip", "-r", "-y", str(out_zip), f"{fw_name}.xcframework"], cwd=xc_work)
    sha256 = hashlib.sha256(out_zip.read_bytes()).hexdigest()
    print(f"Built {out_zip.name} (sha256={sha256})", flush=True)
    return out_zip, sha256


def main():
    repo_root = Path(__file__).resolve().parent.parent
    work = repo_root / "build_mpvkit"
    downloads = work / "downloads"
    out_dir = repo_root / "dist"
    out_dir.mkdir(parents=True, exist_ok=True)

    davs2_src = prepare_davs2_source(work)
    ffmpeg_src = prepare_ffmpeg_source(work, downloads)
    mpv_src = prepare_mpv_source(repo_root, work, downloads)

    deps_map = {}
    built_mpv = {}
    for t in TARGETS:
        sdk_path = get_sdk_path(t["sdk"])
        deps_prefix = prepare_deps(work, downloads, t["plat"], t["arch"], sdk_path)
        build_davs2(t, davs2_src, deps_prefix, sdk_path, work)
        build_ffmpeg(t, ffmpeg_src, deps_prefix, sdk_path, work)
        deps_map[t["name"]] = deps_prefix
        built_mpv[t["name"]] = build_target(t, mpv_src, deps_prefix, sdk_path, work)

    checksums = []

    # 1. Repack Libmpv.xcframework
    _, mpv_sha = repack_xcframework(
        "Libmpv",
        BASE_XCFRAMEWORK_URL,
        built_mpv["ios-arm64"] / "lib" / "libmpv.a",
        built_mpv["ios-sim-arm64"] / "lib" / "libmpv.a",
        built_mpv["ios-sim-x86_64"] / "lib" / "libmpv.a",
        built_mpv["macos-arm64"] / "lib" / "libmpv.a",
        built_mpv["macos-x86_64"] / "lib" / "libmpv.a",
        work,
        downloads,
        out_dir,
    )
    (out_dir / "Libmpv.xcframework.checksum.txt").write_text(mpv_sha + "\n", encoding="utf-8")
    checksums.append(f"Libmpv.xcframework.zip  {mpv_sha}")

    # Verify Libmpv binaries
    xc_mpv = work / "xc_repack" / "Libmpv" / "Libmpv.xcframework"
    for label, bin_p in [
        ("ios-arm64", xc_mpv / "ios-arm64" / "Libmpv.framework" / "Libmpv"),
        ("ios-sim", xc_mpv / "ios-arm64_x86_64-simulator" / "Libmpv.framework" / "Libmpv"),
        ("macos", xc_mpv / "macos-arm64_x86_64" / "Libmpv.framework" / "Versions" / "A" / "Libmpv"),
    ]:
        raw = bin_p.read_bytes()
        assert b"instant subtitle switch" in raw, f"{label} missing instant subtitle switch!"
        assert b"0.42.0" in raw, f"{label} missing mpv 0.42.0 version string!"
        assert b"ad_orender" in raw, f"{label} missing ad_orender!"
        print(f"[verified] {label}: mpv 0.42.0 + instant sub + ad_orender ({len(raw)} bytes)", flush=True)

    # 2. Repack all 7 GPL FFmpeg XCFrameworks (Libavcodec includes merged libdavs2.a)
    for fw_name, lib_file in FFMPEG_LIBS:
        _, sha = repack_xcframework(
            fw_name,
            f"{MPVKIT_RELEASE}/{fw_name}.xcframework.zip",
            deps_map["ios-arm64"] / "lib" / lib_file,
            deps_map["ios-sim-arm64"] / "lib" / lib_file,
            deps_map["ios-sim-x86_64"] / "lib" / lib_file,
            deps_map["macos-arm64"] / "lib" / lib_file,
            deps_map["macos-x86_64"] / "lib" / lib_file,
            work,
            downloads,
            out_dir,
        )
        checksums.append(f"{fw_name}.xcframework.zip  {sha}")

    # Verify libdavs2 + libuavs3d present in Libavcodec
    avc_ios = work / "xc_repack" / "Libavcodec" / "Libavcodec.xcframework" / "ios-arm64" / "Libavcodec.framework" / "Libavcodec"
    avc_raw = avc_ios.read_bytes()
    assert b"davs2_decoder_open" in avc_raw, "Libavcodec ios-arm64 missing davs2_decoder_open!"
    assert b"uavs3d" in avc_raw, "Libavcodec ios-arm64 missing uavs3d!"
    print("[verified] Libavcodec ios-arm64: libdavs2 (AVS2) + libuavs3d (AVS3) present!", flush=True)

    (out_dir / "checksums.txt").write_text("\n".join(checksums) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
