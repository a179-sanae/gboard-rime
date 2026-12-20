# Rime to Gboard Route A

Builds a KernelSU/Magisk install zip that merges Rime `*.userdb.txt` entries into
Gboard `PersonalDictionary.db`.

Route A targets Gboard personal dictionary entries:

```text
entry(word, shortcut, locale)
```

For each Chinese Rime word, the builder creates up to two shortcuts:

```text
full pinyin: guojiadianwang -> 国家电网
initials:    gjdw           -> 国家电网
```

The module installer does not run SQLite on Android. It installs a prebuilt,
merged `PersonalDictionary.db`, after backing up the current DB.

## Build

```powershell
python legacy\route_a\build_route_a_module.py `
  --rime-source path\to\rime_ice.dict.yaml `
  --rime-source path\to\custom_phrase.txt `
  --gboard-db path\to\PersonalDictionary.db `
  --out-dir out
```

Optional:

```powershell
--limit 100
--sort-by-weight
--allow-mixed-script
--extra-word 国家电网
```

Builds a small test module.

`*.dict.yaml`, `custom_phrase.txt`, and Rime sync snapshots such as
`sync\<device_id>\rime_ice.userdb.txt` are accepted. For `userdb.txt`, the
builder reads the learned Chinese word from the second tab-separated column.
By default, mixed ASCII/CJK learned words such as `Go程` and `QSAZD曾荣获`
are filtered because pypinyin ignores the ASCII part when generating shortcuts.
Use `--allow-mixed-script` only when those hybrid words are intentionally wanted.

Suggested staged builds:

```powershell
# Stage 1: personal phrases and learned Rime words only.
python legacy\route_a\build_route_a_module.py `
  --rime-source path\to\Rime\custom_phrase.txt `
  --rime-source path\to\Rime\sync\<device_id>\rime_ice.userdb.txt `
  --gboard-db path\to\PersonalDictionary.db `
  --out-dir out `
  --sort-by-weight

# Stage 2: keep personal sources first, then add high-weight base words.
python legacy\route_a\build_route_a_module.py `
  --rime-source path\to\Rime\custom_phrase.txt `
  --rime-source path\to\Rime\sync\<device_id>\rime_ice.userdb.txt `
  --rime-source path\to\Rime\cn_dicts\base.dict.yaml `
  --gboard-db path\to\PersonalDictionary.db `
  --out-dir out `
  --sort-by-weight `
  --limit 20000
```

## Install Behavior

The generated zip installer:

- force-stops Gboard
- backs up `PersonalDictionary.db` and journal/WAL sidecars
- removes stale `-wal`, `-shm`, and `-journal`
- writes the generated DB with `dd`
- restores owner, mode, and SELinux context
- force-stops Gboard again

Reinstall the same zip and choose restore in the installer to restore the latest
backup created by this module.
