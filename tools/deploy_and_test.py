import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_APK = ROOT / "lsposed_module" / "out" / "gboard-rime-hook.apk"
DEFAULT_DICT = ROOT / "research" / "entr0pia_user_dict_3_3"
PKG = "com.google.android.inputmethod.latin"
HOOK_PKG = "com.rime.gboard"


def run_adb(args: list[str], serial: str | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    cmd = ["adb"]
    if serial:
        cmd += ["-s", serial]
    cmd += args
    print("ADB:", " ".join(cmd))
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.stdout.strip():
        print(res.stdout.strip())
    if res.stderr.strip():
        print("STDERR:", res.stderr.strip())
    if check and res.returncode != 0:
        raise RuntimeError(f"adb failed with exit code {res.returncode}")
    return res


def run_su(sh_cmd: str, serial: str | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    return run_adb(["shell", "su", "0", "-c", sh_cmd], serial=serial, check=check)


def get_gboard_owner(serial: str | None) -> str:
    app_dir = f"/data/user/0/{PKG}"
    res = run_su(f"stat -c '%u:%g' {app_dir}", serial=serial)
    owner = res.stdout.strip().splitlines()[-1].strip()
    if ":" not in owner:
        raise RuntimeError(f"Failed to resolve owner for {app_dir}: {owner!r}")
    return owner


def deploy(apk: Path, dict_src: Path | None, tsv_src: Path | None, serial: str | None) -> None:
    if not apk.is_file():
        raise FileNotFoundError(f"APK not found: {apk}. Run lsposed_module/build_module.py first.")

    res = run_adb(["devices"], serial=serial)
    online = [line for line in res.stdout.splitlines()[1:] if "\tdevice" in line]
    if not online:
        raise RuntimeError("No authorized Android device connected.")

    print("\n[1/4] Installing LSPosed module APK")
    run_adb(["install", "-r", "-d", str(apk)], serial=serial)

    print("\n[2/4] Stopping GBoard and resolving app UID/GID")
    run_adb(["shell", "am", "force-stop", PKG], serial=serial)
    owner = get_gboard_owner(serial)
    print(f"GBoard owner: {owner}")

    app_files = f"/data/user/0/{PKG}/files"

    if dict_src:
        if not dict_src.is_file():
            raise FileNotFoundError(f"Dictionary file not found: {dict_src}")
        print(f"\n[3/4] Pushing dictionary -> {app_files}/rime_dict_3_3")
        run_adb(["push", str(dict_src), "/data/local/tmp/rime_dict_3_3"], serial=serial)
        run_su(
            f"mkdir -p {app_files} && "
            f"cp /data/local/tmp/rime_dict_3_3 {app_files}/rime_dict_3_3 && "
            f"chown {owner} {app_files}/rime_dict_3_3 && "
            f"chmod 660 {app_files}/rime_dict_3_3 && "
            f"rm -f /data/local/tmp/rime_dict_3_3 && "
            f"ls -la {app_files}/rime_dict_3_3",
            serial=serial,
        )
    else:
        print("\n[3/4] Skipping binary dictionary push (use --dict to push one)")

    if tsv_src:
        if not tsv_src.is_file():
            raise FileNotFoundError(f"TSV file not found: {tsv_src}")
        print(f"\n[3b/4] Pushing custom words TSV -> {app_files}/custom_words.tsv")
        run_adb(["push", str(tsv_src), "/data/local/tmp/custom_words.tsv"], serial=serial)
        run_su(
            f"cp /data/local/tmp/custom_words.tsv {app_files}/custom_words.tsv && "
            f"rm -f {app_files}/custom_words.tsv.done && "
            f"chown {owner} {app_files}/custom_words.tsv && "
            f"chmod 660 {app_files}/custom_words.tsv && "
            f"rm -f /data/local/tmp/custom_words.tsv",
            serial=serial,
        )

    print("\n[4/4] Next manual step")
    print(f"Open LSPosed Manager -> Modules -> enable '{HOOK_PKG}' and check GBoard ({PKG}) in scope.")
    print(f"Then restart GBoard: adb shell am force-stop {PKG}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Install the GBoard Rime hook APK and push dictionary files.")
    parser.add_argument("--apk", type=Path, default=DEFAULT_APK, help="Path to gboard-rime-hook.apk")
    parser.add_argument(
        "--dict",
        type=Path,
        default=DEFAULT_DICT if DEFAULT_DICT.is_file() else None,
        help="Path to binary HMM dictionary file to install as rime_dict_3_3",
    )
    parser.add_argument("--no-dict", action="store_true", help="Do not push binary dictionary")
    parser.add_argument("--tsv", type=Path, help="Optional custom_words.tsv (word<TAB>space-separated pinyin)")
    parser.add_argument("-s", "--serial", help="ADB device serial")
    args = parser.parse_args()
    try:
        deploy(args.apk, None if args.no_dict else args.dict, args.tsv, args.serial)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
