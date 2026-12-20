#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import time
from pathlib import Path

from build_route_a_module import clean_shortcut, full_pinyin, initials, parse_rime_sources


def build_rows(entries, shortcut_kind: str) -> tuple[list[tuple[str, str, str]], dict[str, int]]:
    rows: list[tuple[str, str, str]] = []
    seen: set[tuple[str, str, str]] = set()
    stats = {
        "words": 0,
        "full_shortcuts": 0,
        "initial_shortcuts": 0,
        "rime_code_shortcuts": 0,
        "duplicate_shortcuts": 0,
        "no_shortcut": 0,
    }
    for entry in entries:
        stats["words"] += 1
        candidates: list[tuple[str, str]] = []
        if shortcut_kind in ("both", "full"):
            fp = full_pinyin(entry.word)
            if fp:
                candidates.append(("full", fp))
        if shortcut_kind in ("both", "initial"):
            ini = initials(entry.word)
            if ini:
                candidates.append(("initial", ini))
        if shortcut_kind == "rime":
            code = clean_shortcut(entry.rime_code)
            if code:
                candidates.append(("rime", code))
        if not candidates:
            stats["no_shortcut"] += 1
        for kind, shortcut in candidates:
            row = (entry.word, shortcut, "")
            if row in seen:
                stats["duplicate_shortcuts"] += 1
                continue
            seen.add(row)
            rows.append(row)
            if kind == "full":
                stats["full_shortcuts"] += 1
            elif kind == "initial":
                stats["initial_shortcuts"] += 1
            elif kind == "rime":
                stats["rime_code_shortcuts"] += 1
    return rows, stats


def build_provider_db(
    template_db: Path,
    out_db: Path,
    sources: list[Path],
    appid: int,
    locale: str,
    frequency: int,
    repeat: int,
    limit: int | None,
    sort_by_weight: bool,
    shortcut_kind: str,
) -> dict:
    out_db.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(template_db, out_db)
    entries, source_stats = parse_rime_sources(sources, limit, sort_by_weight=sort_by_weight)
    rows, shortcut_stats = build_rows(entries, shortcut_kind)

    expanded_rows = []
    for word, shortcut, _ in rows:
        for _i in range(repeat):
            expanded_rows.append((word, frequency, locale, appid, shortcut))

    con = sqlite3.connect(out_db)
    cur = con.cursor()
    schema = cur.execute(
        "select sql from sqlite_master where type='table' and name='words'"
    ).fetchone()
    if not schema:
        raise RuntimeError("words table not found in provider DB")
    before_total = cur.execute("select count(*) from words").fetchone()[0]
    before_appid = cur.execute("select count(*) from words where appid = ?", (appid,)).fetchone()[0]
    cur.execute("delete from words where appid = ?", (appid,))
    cur.executemany(
        "insert into words(word, frequency, locale, appid, shortcut) values (?, ?, ?, ?, ?)",
        expanded_rows,
    )
    con.commit()
    integrity = cur.execute("pragma integrity_check").fetchone()[0]
    after_total = cur.execute("select count(*) from words").fetchone()[0]
    after_appid = cur.execute("select count(*) from words where appid = ?", (appid,)).fetchone()[0]
    con.close()

    return {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "template_db": str(template_db),
        "out_db": str(out_db),
        "appid": appid,
        "locale": locale,
        "frequency": frequency,
        "repeat": repeat,
        "shortcut_kind": shortcut_kind,
        "source_stats": source_stats,
        "shortcut_stats": shortcut_stats,
        "base_rows": len(rows),
        "inserted_rows": len(expanded_rows),
        "before_total": before_total,
        "before_appid": before_appid,
        "after_total": after_total,
        "after_appid": after_appid,
        "integrity_check": integrity,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--template-db", type=Path, required=True)
    parser.add_argument("--out-db", type=Path, required=True)
    parser.add_argument("--source", type=Path, action="append", required=True)
    parser.add_argument("--appid", type=int, required=True)
    parser.add_argument("--locale", default="zh_CN")
    parser.add_argument("--frequency", type=int, default=250)
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--sort-by-weight", action="store_true")
    parser.add_argument("--shortcut-kind", choices=["both", "full", "initial", "rime"], default="both")
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args()

    if args.repeat < 1:
        raise SystemExit("--repeat must be >= 1")
    manifest = build_provider_db(
        template_db=args.template_db,
        out_db=args.out_db,
        sources=args.source,
        appid=args.appid,
        locale=args.locale,
        frequency=args.frequency,
        repeat=args.repeat,
        limit=args.limit,
        sort_by_weight=args.sort_by_weight,
        shortcut_kind=args.shortcut_kind,
    )
    manifest_path = args.manifest or args.out_db.with_suffix(args.out_db.suffix + ".manifest.json")
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
