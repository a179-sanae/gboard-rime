#!/usr/bin/env python3
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import subprocess
import time
from pathlib import Path

import frida


PACKAGE = "com.google.android.inputmethod.latin"
LAUNCHER = "com.google.android.libraries.inputmethod.launcher.LauncherActivity"


JS = r"""
'use strict';

function toJavaStringArray(items) {
  const JString = Java.use('java.lang.String');
  return Java.array('java.lang.String', items.map(function (s) { return JString.$new(String(s)); }));
}

rpc.exports = {
  deletefiles: function (paths) {
    return new Promise(function (resolve) {
      Java.perform(function () {
        const File = Java.use('java.io.File');
        const out = [];
        for (let i = 0; i < paths.length; i++) {
          const path = String(paths[i]);
          try {
            const f = File.$new(path);
            const existed = f.exists();
            const deleted = existed ? f.delete() : false;
            out.push({ path: path, existed: existed, deleted: deleted });
          } catch (e) {
            out.push({ path: path, error: String(e) });
          }
        }
        resolve(out);
      });
    });
  },
  writechunk: function (path, b64, append) {
    return new Promise(function (resolve) {
      Java.perform(function () {
        try {
          const Base64 = Java.use('android.util.Base64');
          const FileOutputStream = Java.use('java.io.FileOutputStream');
          const bytes = Base64.decode(String(b64), 0);
          const fos = FileOutputStream.$new(String(path), !!append);
          fos.write(bytes);
          fos.close();
          resolve({ ok: true, written: bytes.length });
        } catch (e) {
          resolve({ ok: false, error: String(e) });
        }
      });
    });
  },
  statsha256: function (path) {
    return new Promise(function (resolve) {
      Java.perform(function () {
        try {
          const File = Java.use('java.io.File');
          const FileInputStream = Java.use('java.io.FileInputStream');
          const MessageDigest = Java.use('java.security.MessageDigest');
          const f = File.$new(String(path));
          if (!f.exists()) {
            resolve({ ok: false, exists: false, path: String(path) });
            return;
          }
          const md = MessageDigest.getInstance('SHA-256');
          const fis = FileInputStream.$new(f);
          const buf = Java.array('byte', Array(65536).fill(0));
          while (true) {
            const n = fis.read(buf);
            if (n <= 0) break;
            md.update(buf, 0, n);
          }
          fis.close();
          const digest = md.digest();
          let hex = '';
          for (let i = 0; i < digest.length; i++) {
            let v = digest[i];
            if (v < 0) v += 256;
            hex += ('0' + v.toString(16)).slice(-2);
          }
          resolve({ ok: true, exists: true, path: String(path), length: f.length(), sha256: hex });
        } catch (e) {
          resolve({ ok: false, error: String(e), path: String(path) });
        }
      });
    });
  }
};
"""


def run_adb(args: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["adb", *args], check=check, text=True, capture_output=True)


def ensure_process(package: str, launcher: str | None, start_adb: list[str], force_stop_before: bool) -> int:
    if force_stop_before:
        run_adb(["shell", "am", "force-stop", package], check=False)
        time.sleep(1.0)

    commands: list[list[str]] = []
    for item in start_adb:
        commands.append(item.split())
    if launcher:
        commands.extend(
            [
                ["shell", "monkey", "-p", package, "1"],
                ["shell", "am", "start", "-n", f"{package}/{launcher}"],
            ]
        )
    commands.append(["shell", "pidof", package])

    for command in commands:
        run_adb(command, check=False)
        time.sleep(1.5)
        pid = pidof(package)
        if pid:
            return pid
    raise RuntimeError(f"could not start or find {package}")


def pidof(package: str) -> int | None:
    proc = run_adb(["shell", "pidof", package], check=False)
    text = (proc.stdout or "").strip()
    if not text:
        return None
    return int(text.split()[0])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--local", type=Path)
    parser.add_argument("--remote")
    parser.add_argument(
        "--delete",
        action="append",
        default=[],
        help="Remote path to delete before and after writing. Repeatable.",
    )
    parser.add_argument("--chunk-size", type=int, default=65536)
    parser.add_argument("--no-force-stop-before", action="store_true")
    parser.add_argument("--no-force-stop-after", action="store_true")
    parser.add_argument("--delete-only", action="store_true")
    parser.add_argument("--package", default=PACKAGE)
    parser.add_argument("--launcher", default=LAUNCHER)
    parser.add_argument("--pid", type=int, help="Attach to an already running target process by PID.")
    parser.add_argument(
        "--start-adb",
        action="append",
        default=[],
        help="ADB command used to start or wake the target process, e.g. \"shell content query --uri ...\".",
    )
    args = parser.parse_args()

    if not args.delete_only and (args.local is None or not args.remote):
        raise SystemExit("--local and --remote are required unless --delete-only is used")
    data = b"" if args.local is None else args.local.read_bytes()
    local_sha = hashlib.sha256(data).hexdigest() if data else None
    launcher = args.launcher if args.launcher else None
    if args.pid:
        pid = args.pid
    else:
        pid = ensure_process(args.package, launcher, args.start_adb, force_stop_before=not args.no_force_stop_before)

    dev = frida.get_usb_device(timeout=10)
    sess = dev.attach(pid)
    script = sess.create_script(JS)
    script.load()

    delete_paths = list(args.delete)
    if args.delete_only:
        delete_before = script.exports_sync.deletefiles(delete_paths)
        written = 0
        stat = None
        delete_after = []
    else:
        delete_before = script.exports_sync.deletefiles(delete_paths + [args.remote])
        written = 0
        first = True
        for offset in range(0, len(data), args.chunk_size):
            chunk = data[offset : offset + args.chunk_size]
            result = script.exports_sync.writechunk(
                args.remote,
                base64.b64encode(chunk).decode("ascii"),
                not first,
            )
            if not result.get("ok"):
                raise RuntimeError(f"write failed at offset {offset}: {result}")
            first = False
            written += int(result["written"])

        stat = script.exports_sync.statsha256(args.remote)
        delete_after = script.exports_sync.deletefiles(delete_paths)
    sess.detach()

    if not args.no_force_stop_after:
      run_adb(["shell", "am", "force-stop", args.package], check=False)

    ok = True if args.delete_only else (
        stat.get("ok") and int(stat.get("length", -1)) == len(data) and stat.get("sha256") == local_sha
    )
    print(
        json.dumps(
            {
                "ok": bool(ok),
                "pid": pid,
                "remote": args.remote,
                "local_bytes": len(data),
                "written": written,
                "local_sha256": local_sha,
                "remote_stat": stat,
                "delete_before": delete_before,
                "delete_after": delete_after,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
