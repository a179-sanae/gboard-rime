# Iflytek user dictionary probe 2026-07-06

## Device/app

- Device: `<device_serial>`
- Package: `com.iflytek.inputmethod`
- Version: `14.1.22` / `versionCode=15627`
- Data dir: `/data/user/0/com.iflytek.inputmethod`
- Old local module source: `F:\workspace\apktool\iflytek_userdict_xposed`
- Installed helper package: `io.github.codex.iflytek.userdictxposed`

## Local dictionary files

Pulled from `/data/user/0/com.iflytek.inputmethod/files`:

| file | size |
| --- | ---: |
| `user_dict.dic` | 543,196 bytes |
| `user_dict.dic.backup` | 544,112 bytes |
| `hot_dict.dic` | 300,438 bytes |
| `user_dict.dic.mb` | 4,096 bytes |
| `user_dict.dic.mb.crc` | 4,096 bytes |

SQLite files:

- `databases/user_phrase.db`: 69,632 bytes, 52 rows in `new_userphrase_table`
- `databases/customphrase.db`: 24,576 bytes, 0 rows in `tb_customphrase`

Conclusion: the real pinyin user dictionary path is the binary `user_dict.dic`, not the SQLite custom phrase databases.

## Format observations

`user_dict.dic` begins with:

```text
adpt:usr
...
sym
...
adpt:info
...
adpt:words
...
md5
```

The file is a proprietary binary adaptive/user dictionary container with an embedded `md5` footer. Adjacent `.mb` and `.crc` files likely cache metadata/checksums.

The exported text header seen by the user:

```text
#词库容量:16384
```

is a product/user dictionary capacity value, not the Java error code. The Java/native error constants found in decompiled smali are:

- `RES_MGR_ERROR_USRDICT_TOP_N_ALL_DIFF = 0x16386`
- `RES_MGR_ERROR_USRDICT_TOO_MUCH_CHANGE = 0x16387`
- `RES_MGR_ERROR_USRDICT_ADD_EXCEED_THRD = 0x16388`

## Why the existing Xposed module does not solve it

Source: `F:\workspace\apktool\iflytek_userdict_xposed`.

The module hooks `app.p64.B(String,int)` and imports `user_words.txt` by calling the original learn-word API one word at a time. Old log evidence:

```text
start external import ... user_words.txt
engine rejected word line=2005 ...
```

So the module reaches the engine, but it still goes through the same native capacity/state checks. It can mirror/append text and soft-handle Java errors, but it does not generate a larger valid `user_dict.dic` or bypass the native dictionary structure.

There is also a path mismatch/history issue:

- old hook dir: `/storage/emulated/0/Android/data/com.iflytek.inputmethod/files/iflytek_userdict_hook`
- current source constant: `/storage/emulated/0/Android/data/io.github.codex.iflytek.userdictxposed/files/iflytek_userdict_hook`

Both dirs exist on the phone, but this is secondary; the larger blocker is the native dictionary limit.

## Recommended next route

Route A: reverse and rebuild `user_dict.dic`.

1. Build a tiny controlled export/import experiment in Iflytek UI with a few unique marker words.
2. Pull before/after `user_dict.dic`, `.backup`, `.mb`, `.crc`.
3. Diff binary structure around `adpt:words` and footer `md5`.
4. Identify entry count, offsets, encoding, and checksum.
5. Write an offline generator for a small valid `user_dict.dic` first.
6. Install by root/KSU module only after the small generated dictionary loads.

Route B: hook native `XFInputResMgr.nativeLoadResource/nativeResSetAssetPath/nativeResSetMem/nativeLearnWord`.

This may bypass path wiring or inject memory, but it still needs the valid binary dictionary format unless we hook much deeper into the candidate engine.

Route C: keep existing module as a logger.

Useful for tracing method names and rejected-word timing, not useful as the final expansion method.

## Current judgement

Local expansion is possible only if we either rebuild the proprietary `.dic` format or hook native load/query logic deeper. Directly enlarging the old module's text import loop will keep hitting the same 16,384-style product limit.
