import argparse
import os
import shutil
import subprocess
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def find_sdk(explicit: str | None) -> Path:
    candidates = [
        explicit,
        os.environ.get("ANDROID_HOME"),
        os.environ.get("ANDROID_SDK_ROOT"),
        str(Path.home() / "AppData/Local/Android/Sdk"),
        str(Path.home() / "Android/Sdk"),
        str(Path.home() / "Library/Android/sdk"),
    ]
    for item in candidates:
        if item and Path(item).is_dir():
            return Path(item)
    raise FileNotFoundError(
        "Android SDK not found. Set ANDROID_HOME or pass --sdk <path>."
    )


def find_build_tools(sdk: Path) -> Path:
    bt_root = sdk / "build-tools"
    if not bt_root.is_dir():
        raise FileNotFoundError(f"build-tools directory missing under {sdk}")
    versions = sorted([p for p in bt_root.iterdir() if p.is_dir()], reverse=True)
    if not versions:
        raise FileNotFoundError(f"No build-tools versions found under {bt_root}")
    return versions[0]


def find_platform_jar(sdk: Path) -> Path:
    platforms_root = sdk / "platforms"
    preferred = platforms_root / "android-34" / "android.jar"
    if preferred.is_file():
        return preferred
    jars = sorted(platforms_root.glob("android-*/android.jar"), reverse=True)
    if jars:
        return jars[0]
    raise FileNotFoundError(f"No android.jar found under {platforms_root}")


def find_tool(name: str, dirs: list[Path]) -> str:
    exts = (".exe", ".bat", ".cmd", "") if os.name == "nt" else ("",)
    for d in dirs:
        for ext in exts:
            candidate = d / f"{name}{ext}"
            if candidate.is_file():
                return str(candidate)
    found = shutil.which(name)
    if found:
        return found
    raise FileNotFoundError(f"Tool not found: {name}")


def find_jdk_bin(explicit: str | None) -> list[Path]:
    dirs: list[Path] = []
    if explicit:
        p = Path(explicit)
        dirs.append(p / "bin" if (p / "bin").is_dir() else p)
    java_home = os.environ.get("JAVA_HOME")
    if java_home:
        dirs.append(Path(java_home) / "bin")
    if os.name == "nt":
        for root in (
            Path(r"C:\Program Files\Microsoft"),
            Path(r"C:\Program Files\Java"),
            Path(r"C:\Program Files\Eclipse Adoptium"),
        ):
            if root.is_dir():
                for jdk in sorted(root.glob("jdk*"), reverse=True):
                    if (jdk / "bin").is_dir():
                        dirs.append(jdk / "bin")
    return dirs


def run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    print("RUN:", " ".join(cmd))
    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if res.returncode != 0:
        if res.stdout:
            print("STDOUT:\n", res.stdout)
        if res.stderr:
            print("STDERR:\n", res.stderr)
        raise RuntimeError(f"Command failed with code {res.returncode}")
    if res.stdout.strip():
        print(res.stdout.strip()[:500])
    return res


def build(sdk_arg: str | None, jdk_arg: str | None, keystore_arg: str | None, keep_build: bool) -> None:
    sdk = find_sdk(sdk_arg)
    bt = find_build_tools(sdk)
    platform_jar = find_platform_jar(sdk)
    jdk_bins = find_jdk_bin(jdk_arg)

    javac = find_tool("javac", jdk_bins)
    keytool = find_tool("keytool", jdk_bins)
    aapt = find_tool("aapt", [bt])
    d8 = find_tool("d8", [bt])
    zipalign = find_tool("zipalign", [bt])
    apksigner = find_tool("apksigner", [bt])

    xposed_jar = HERE / "libs" / "xposed-api.jar"
    out_dir = HERE / "out"
    build_dir = out_dir / "build"
    apk_final = out_dir / "gboard-rime-hook.apk"
    keystore = Path(keystore_arg) if keystore_arg else HERE / "rime-hook.keystore"

    if build_dir.exists():
        shutil.rmtree(build_dir)
    build_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Package manifest and resources
    base_apk = build_dir / "base.apk"
    run([
        aapt, "package", "-f",
        "-M", str(HERE / "AndroidManifest.xml"),
        "-S", str(HERE / "res"),
        "-I", str(platform_jar),
        "-F", str(base_apk),
    ])

    # 2. Compile Java sources
    classes_dir = build_dir / "classes"
    classes_dir.mkdir(parents=True, exist_ok=True)
    java_files = [str(p) for p in sorted((HERE / "java").rglob("*.java"))]
    cp_sep = ";" if os.name == "nt" else ":"
    run([
        javac, "-source", "1.8", "-target", "1.8", "-encoding", "UTF-8", "-nowarn",
        "-bootclasspath", str(platform_jar),
        "-classpath", f"{platform_jar}{cp_sep}{xposed_jar}",
        "-d", str(classes_dir),
        *java_files,
    ])

    # 3. Convert .class to classes.dex
    class_files = [str(p) for p in sorted(classes_dir.rglob("*.class"))]
    run([d8, "--lib", str(platform_jar), "--min-api", "31", "--output", str(build_dir), *class_files])
    dex_path = build_dir / "classes.dex"

    # 4. Assemble unsigned APK
    unsigned_apk = build_dir / "unsigned.apk"
    shutil.copy2(base_apk, unsigned_apk)
    with zipfile.ZipFile(unsigned_apk, "a", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(dex_path, "classes.dex")
        xposed_init = HERE / "assets" / "xposed_init"
        if xposed_init.is_file():
            zf.write(xposed_init, "assets/xposed_init")

    # 5. Align
    aligned_apk = build_dir / "aligned.apk"
    run([zipalign, "-f", "4", str(unsigned_apk), str(aligned_apk)])

    # 6. Sign (generate a local debug keystore if none exists)
    if not keystore.is_file():
        run([
            keytool, "-genkeypair", "-v",
            "-keystore", str(keystore),
            "-alias", "rimehook",
            "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000",
            "-storepass", "android", "-keypass", "android",
            "-dname", "CN=rime-hook, OU=rime, O=rime, L=local, ST=local, C=CN",
        ])

    run([
        apksigner, "sign",
        "--ks", str(keystore),
        "--ks-pass", "pass:android",
        "--key-pass", "pass:android",
        "--out", str(apk_final),
        str(aligned_apk),
    ])

    # 7. Verify
    run([apksigner, "verify", "--print-certs", str(apk_final)])
    print(f"Built APK: {apk_final} ({apk_final.stat().st_size} bytes)")

    if not keep_build:
        shutil.rmtree(build_dir, ignore_errors=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the GBoard Rime LSPosed module APK.")
    parser.add_argument("--sdk", help="Android SDK path (defaults to ANDROID_HOME / ANDROID_SDK_ROOT)")
    parser.add_argument("--jdk", help="JDK home path (defaults to JAVA_HOME / PATH)")
    parser.add_argument("--keystore", help="Keystore path (defaults to lsposed_module/rime-hook.keystore)")
    parser.add_argument("--keep-build", action="store_true", help="Keep intermediate out/build files")
    args = parser.parse_args()
    build(args.sdk, args.jdk, args.keystore, args.keep_build)


if __name__ == "__main__":
    main()
