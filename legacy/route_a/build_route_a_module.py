#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import shutil
import sqlite3
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path

from pypinyin import Style, lazy_pinyin


PACKAGE = "com.google.android.inputmethod.latin"
LOCALE = "zh-CN"
MODULE_ID = "rime_gboard_bridge_route_a"


@dataclass(frozen=True)
class RimeEntry:
    word: str
    rime_code: str
    source: str
    weight: int = 0
    source_priority: int = 0


def has_cjk(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


def has_ascii_alnum(text: str) -> bool:
    return any(("a" <= ch.lower() <= "z") or ("0" <= ch <= "9") for ch in text)


def clean_shortcut(text: str) -> str:
    text = text.lower()
    return "".join(re.findall(r"[a-z0-9]+", text))


def full_pinyin(word: str) -> str:
    return clean_shortcut("".join(lazy_pinyin(word, errors="ignore", strict=False)))


def initials(word: str) -> str:
    return clean_shortcut(
        "".join(lazy_pinyin(word, style=Style.FIRST_LETTER, errors="ignore", strict=False))
    )


def parse_weight(line: str) -> int:
    parts = line.split("\t")
    for part in reversed(parts):
        part = part.strip()
        if part.isdigit():
            return int(part)
        match = re.search(r"(?:^|\s)c=(\d+)", part)
        if match:
            return int(match.group(1))
    return 0


def parse_rime_line(line: str, source_priority: int) -> RimeEntry | None:
    if not line.strip() or line.startswith("#"):
        return None
    parts = line.split("\t")
    first = parts[0].strip() if parts else ""
    second = parts[1].strip() if len(parts) >= 2 else ""
    if has_cjk(first):
        return RimeEntry(
            word=first,
            rime_code=second,
            source="",
            weight=parse_weight(line),
            source_priority=source_priority,
        )
    if second and has_cjk(second):
        return RimeEntry(
            word=second,
            rime_code=first,
            source="",
            weight=parse_weight(line),
            source_priority=source_priority,
        )
    return None


def is_probably_yaml_header(line: str) -> bool:
    if not line.strip():
        return True
    if line.startswith("#"):
        return True
    if ":" in line and "\t" not in line:
        return True
    return False


def parse_rime_source(
    path: Path, limit: int | None, source_priority: int, allow_mixed_script: bool
) -> tuple[list[RimeEntry], dict[str, int]]:
    entries: list[RimeEntry] = []
    stats = {
        "lines": 0,
        "comments": 0,
        "empty": 0,
        "yaml_header": 0,
        "bad_columns": 0,
        "non_cjk": 0,
        "mixed_script": 0,
        "too_long": 0,
    }
    seen_words: set[str] = set()
    in_yaml_body = not path.name.endswith((".yaml", ".yml"))
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        stats["lines"] += 1
        if not line.strip():
            stats["empty"] += 1
            continue
        if line.startswith("#"):
            stats["comments"] += 1
            continue
        if not in_yaml_body:
            if line.strip() == "...":
                in_yaml_body = True
            else:
                stats["yaml_header"] += 1
            continue
        if is_probably_yaml_header(line):
            stats["yaml_header"] += 1
            continue
        parsed = parse_rime_line(line, source_priority)
        if not parsed:
            stats["bad_columns"] += 1
            continue
        word = parsed.word
        if not has_cjk(word):
            stats["non_cjk"] += 1
            continue
        if not allow_mixed_script and has_ascii_alnum(word):
            stats["mixed_script"] += 1
            continue
        if len(word) > 32:
            stats["too_long"] += 1
            continue
        if word in seen_words:
            continue
        seen_words.add(word)
        entries.append(
            RimeEntry(
                word=word,
                rime_code=parsed.rime_code,
                source=str(path),
                weight=parsed.weight,
                source_priority=source_priority,
            )
        )
        if limit is not None and len(entries) >= limit:
            break
    return entries, stats


def parse_rime_sources(
    paths: list[Path],
    limit: int | None,
    sort_by_weight: bool = False,
    allow_mixed_script: bool = False,
) -> tuple[list[RimeEntry], dict]:
    all_entries: list[RimeEntry] = []
    seen: set[str] = set()
    source_stats = {}
    sortable_entries: list[RimeEntry] = []
    for source_priority, path in enumerate(paths):
        remaining = None if sort_by_weight or limit is None else max(0, limit - len(all_entries))
        if remaining == 0:
            break
        entries, stats = parse_rime_source(
            path, remaining, source_priority, allow_mixed_script
        )
        kept = 0
        for entry in entries:
            if entry.word in seen:
                continue
            seen.add(entry.word)
            if sort_by_weight:
                sortable_entries.append(entry)
            else:
                all_entries.append(entry)
            kept += 1
            if limit is not None and len(all_entries) >= limit:
                break
        stats["kept_unique_words"] = kept
        source_stats[str(path)] = stats
    if sort_by_weight:
        sortable_entries.sort(key=lambda entry: (entry.source_priority, -entry.weight, entry.word))
        all_entries = sortable_entries[:limit] if limit is not None else sortable_entries
    return all_entries, {
        "source_count": len(paths),
        "unique_words": len(all_entries),
        "sort_by_weight": sort_by_weight,
        "allow_mixed_script": allow_mixed_script,
        "sources": source_stats,
    }


def build_shortcut_rows(entries: list[RimeEntry]) -> tuple[list[tuple[str, str, str]], dict[str, int]]:
    rows: list[tuple[str, str, str]] = []
    stats = {
        "words": 0,
        "full_shortcuts": 0,
        "initial_shortcuts": 0,
        "duplicate_shortcuts": 0,
        "no_shortcut": 0,
    }
    seen: set[tuple[str, str, str]] = set()
    for entry in entries:
        stats["words"] += 1
        candidates = []
        fp = full_pinyin(entry.word)
        ini = initials(entry.word)
        if fp:
            candidates.append(("full", fp))
        if ini:
            candidates.append(("initial", ini))
        if not candidates:
            stats["no_shortcut"] += 1
        for kind, shortcut in candidates:
            row = (entry.word, shortcut, LOCALE)
            if row in seen:
                stats["duplicate_shortcuts"] += 1
                continue
            seen.add(row)
            rows.append(row)
            if kind == "full":
                stats["full_shortcuts"] += 1
            else:
                stats["initial_shortcuts"] += 1
    return rows, stats


def merge_db(
    base_db: Path, out_db: Path, rows: list[tuple[str, str, str]], allow_mixed_script: bool
) -> dict[str, int | str]:
    shutil.copy2(base_db, out_db)
    con = sqlite3.connect(out_db)
    cur = con.cursor()
    schema = cur.execute(
        "select sql from sqlite_master where type='table' and name='entry'"
    ).fetchone()
    if not schema:
        raise RuntimeError("entry table not found in Gboard DB")
    before = cur.execute("select count(*) from entry").fetchone()[0]
    pruned_existing_mixed_script = 0
    if not allow_mixed_script:
        mixed_ids = [
            row_id
            for row_id, word in cur.execute("select _id, word from entry")
            if has_cjk(word or "") and has_ascii_alnum(word or "")
        ]
        pruned_existing_mixed_script = len(mixed_ids)
        if mixed_ids:
            cur.executemany("delete from entry where _id = ?", [(row_id,) for row_id in mixed_ids])
    existing = {
        (word, shortcut, locale)
        for word, shortcut, locale in cur.execute("select word, shortcut, locale from entry")
    }
    to_insert = [row for row in rows if row not in existing]
    cur.executemany(
        "insert into entry(word, shortcut, locale) values (?, ?, ?)",
        to_insert,
    )
    con.commit()
    integrity = cur.execute("pragma integrity_check").fetchone()[0]
    after = cur.execute("select count(*) from entry").fetchone()[0]
    con.close()
    return {
        "before": before,
        "pruned_existing_mixed_script": pruned_existing_mixed_script,
        "requested_rows": len(rows),
        "inserted": len(to_insert),
        "after": after,
        "integrity_check": integrity,
    }


CUSTOMIZE_SH = r"""SKIPUNZIP=1
ASH_STANDALONE=1

MOD_ID="rime_gboard_bridge_route_a"
PKG="com.google.android.inputmethod.latin"
BACKUP_ROOT="/data/adb/rime_gboard_bridge/backups"
MODPATH="${MODPATH:-/data/adb/modules_update/$MOD_ID}"

print_msg() {
  ui_print "$@"
}

choose_restore() {
  print_msg " "
  print_msg "Choose action:"
  print_msg "  Volume Up   install/update"
  print_msg "  Volume Down restore latest backup"
  print_msg " "
  timeout 7 /system/bin/getevent -lqc 1 2>&1 > "$TMPDIR/events"
  if grep -q 'KEY_VOLUMEDOWN *DOWN' "$TMPDIR/events"; then
    return 0
  fi
  return 1
}

current_user_id() {
  local id
  id=$(am get-current-user 2>/dev/null)
  if [ -z "$id" ] || [ ! -d "/data/user/$id" ]; then
    id=0
  fi
  echo "$id"
}

pkg_uid() {
  local user_id="$1"
  local uid
  uid=$(pm list packages -U --user "$user_id" "$PKG" 2>/dev/null | sed -n 's/.*uid:\([0-9][0-9]*\).*/\1/p' | head -n 1)
  if [ -z "$uid" ]; then
    uid=$(dumpsys package "$PKG" 2>/dev/null | sed -n 's/.*userId=\([0-9][0-9]*\).*/\1/p' | head -n 1)
  fi
  echo "$uid"
}

fix_db_attrs() {
  local db="$1"
  local uid="$2"
  chown "$uid:$uid" "$db"
  chmod 660 "$db"
  restorecon "$db" 2>/dev/null || true
}

install_db() {
  local user_id uid data_dir db backup_dir now
  user_id=$(current_user_id)
  uid=$(pkg_uid "$user_id")
  if [ -z "$uid" ]; then
    abort "Gboard package uid not found"
  fi
  data_dir="/data/user/$user_id/$PKG"
  db="$data_dir/databases/PersonalDictionary.db"
  if [ ! -f "$db" ]; then
    abort "Gboard PersonalDictionary.db not found: $db"
  fi
  unzip -o "$ZIPFILE" 'payload/*' -d "$TMPDIR" >&2
  if [ ! -f "$TMPDIR/payload/PersonalDictionary.db" ]; then
    abort "payload DB not found"
  fi
  now=$(date +%Y%m%d-%H%M%S)
  backup_dir="$BACKUP_ROOT/$now-user$user_id"
  mkdir -p "$backup_dir"
  cp -p "$db" "$backup_dir/PersonalDictionary.db"
  for suffix in -journal -wal -shm; do
    [ -f "$db$suffix" ] && cp -p "$db$suffix" "$backup_dir/PersonalDictionary.db$suffix"
  done
  am force-stop "$PKG" 2>/dev/null || true
  rm -f "$db-journal" "$db-wal" "$db-shm"
  rm -f "$db"
  dd if="$TMPDIR/payload/PersonalDictionary.db" of="$db" bs=1048576 conv=fsync >&2
  fix_db_attrs "$db" "$uid"
  rm -f "$db-journal" "$db-wal" "$db-shm"
  am force-stop "$PKG" 2>/dev/null || true
  print_msg "Installed merged PersonalDictionary.db"
  print_msg "Backup: $backup_dir"
}

restore_latest() {
  local user_id uid data_dir db latest
  user_id=$(current_user_id)
  uid=$(pkg_uid "$user_id")
  data_dir="/data/user/$user_id/$PKG"
  db="$data_dir/databases/PersonalDictionary.db"
  latest=$(ls -dt "$BACKUP_ROOT"/*-user"$user_id" 2>/dev/null | head -n 1)
  if [ -z "$latest" ] || [ ! -f "$latest/PersonalDictionary.db" ]; then
    abort "No backup found for user $user_id"
  fi
  am force-stop "$PKG" 2>/dev/null || true
  rm -f "$db" "$db-journal" "$db-wal" "$db-shm"
  dd if="$latest/PersonalDictionary.db" of="$db" bs=1048576 conv=fsync >&2
  fix_db_attrs "$db" "$uid"
  for suffix in -journal -wal -shm; do
    [ -f "$latest/PersonalDictionary.db$suffix" ] && cp -p "$latest/PersonalDictionary.db$suffix" "$db$suffix"
  done
  restorecon "$db"* 2>/dev/null || true
  am force-stop "$PKG" 2>/dev/null || true
  print_msg "Restored backup: $latest"
}

print_msg "Rime Gboard Bridge Route A"
mkdir -p "$MODPATH"
unzip -o "$ZIPFILE" module.prop -d "$MODPATH" >&2
if choose_restore; then
  restore_latest
else
  install_db
fi
"""


def write_module(out_dir: Path, merged_db: Path, manifest: dict) -> Path:
    module_dir = out_dir / "module"
    payload_dir = module_dir / "payload"
    meta_dir = module_dir / "META-INF" / "com" / "google" / "android"
    if module_dir.exists():
        shutil.rmtree(module_dir)
    payload_dir.mkdir(parents=True)
    meta_dir.mkdir(parents=True)
    shutil.copy2(merged_db, payload_dir / "PersonalDictionary.db")
    (payload_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (module_dir / "customize.sh").write_text(CUSTOMIZE_SH, encoding="utf-8", newline="\n")
    (module_dir / "module.prop").write_text(
        "\n".join(
            [
                f"id={MODULE_ID}",
                "name=Rime Gboard Bridge Route A",
                f"version={manifest['version']}",
                f"versionCode={manifest['version_code']}",
                "author=Codex",
                "description=Merge Rime userdb words into Gboard PersonalDictionary.db",
                "",
            ]
        ),
        encoding="utf-8",
        newline="\n",
    )
    # Minimal update-binary wrapper for Magisk/KernelSU module installers.
    update_binary = """#!/sbin/sh
OUTFD=$2
ZIPFILE=$3
ui_print() { echo -e "ui_print $1\nui_print" > /proc/self/fd/$OUTFD; }
require_new_magisk() { :; }
. /data/adb/magisk/util_functions.sh
install_module
exit 0
"""
    (meta_dir / "update-binary").write_text(update_binary, encoding="utf-8", newline="\n")
    (meta_dir / "updater-script").write_text("#MAGISK\n", encoding="utf-8", newline="\n")
    zip_path = out_dir / f"{MODULE_ID}-{manifest['version']}.zip"
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file in module_dir.rglob("*"):
            if file.is_file():
                zf.write(file, file.relative_to(module_dir).as_posix())
    return zip_path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rime-userdb", type=Path, help="Backward-compatible single source")
    parser.add_argument("--rime-source", action="append", type=Path, default=[])
    parser.add_argument("--gboard-db", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument(
        "--sort-by-weight",
        action="store_true",
        help="Sort words by source order, then descending Rime/userdb weight before applying --limit",
    )
    parser.add_argument(
        "--allow-mixed-script",
        action="store_true",
        help="Keep words that mix ASCII letters/digits with CJK, such as Go程. Default filters them.",
    )
    parser.add_argument("--extra-word", action="append", default=[])
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    version_code = int(time.strftime("%Y%m%d%H%M%S"))
    version = time.strftime("v%Y%m%d-%H%M%S")
    work_dir = args.out_dir / f"build-{version}"
    work_dir.mkdir()

    sources = list(args.rime_source)
    if args.rime_userdb:
        sources.append(args.rime_userdb)
    if not sources:
        raise SystemExit("at least one --rime-source is required")
    entries, parse_stats = parse_rime_sources(
        sources, args.limit, args.sort_by_weight, args.allow_mixed_script
    )
    existing_words = {entry.word for entry in entries}
    extra_entries = []
    for word in args.extra_word:
        word = word.strip()
        if word and word not in existing_words and has_cjk(word):
            extra_entries.append(
                RimeEntry(word=word, rime_code="", source="--extra-word", source_priority=-1)
            )
            existing_words.add(word)
    entries = extra_entries + entries
    rows, shortcut_stats = build_shortcut_rows(entries)
    merged_db = work_dir / "PersonalDictionary.db"
    db_stats = merge_db(args.gboard_db, merged_db, rows, args.allow_mixed_script)
    manifest = {
        "version": version,
        "version_code": version_code,
        "package": PACKAGE,
        "locale": LOCALE,
        "rime_sources": [str(p) for p in sources],
        "base_gboard_db": str(args.gboard_db),
        "limit": args.limit,
        "sort_by_weight": args.sort_by_weight,
        "allow_mixed_script": args.allow_mixed_script,
        "extra_words": args.extra_word,
        "parse_stats": parse_stats,
        "shortcut_stats": shortcut_stats,
        "db_stats": db_stats,
    }
    (work_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    zip_path = write_module(args.out_dir, merged_db, manifest)
    print(json.dumps({"zip": str(zip_path), "manifest": manifest}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
