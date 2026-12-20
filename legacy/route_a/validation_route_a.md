# Route A validation

Date: 2026-07-05

## Online check

- `wuhgit/CustomPinyinDictionary` uses a similar Gboard custom-phrase route for a
  million-scale dictionary. Its public issue tracker reports real CPU, memory,
  and latency risks at that scale.
- Its pinned Gboard issue explains that this route is closer to Gboard custom
  phrases than to the native `dict_3_3` Chinese dictionary. The trade-off is
  persistence and easy root install versus rigid matching and extra resource
  pressure.
- This project therefore builds staged packages instead of a full
  `base + ext + tencent` import. Full import would be about 1.86M words, or up
  to about 3.72M personal-dictionary rows after full-pinyin plus initials.

## Phone environment check

- Device is connected over ADB as `<device_serial>`.
- Root works through KernelSU: `uid=0(root) ... context=u:r:ksu:s0`.
- Gboard package is `com.google.android.inputmethod.latin`.
- Gboard version is `17.4.3.909935335-beta-arm64-v8a`.
- Gboard UID is `10389`, shown on disk as `u0_a389`.
- Current DB path:
  `/data/user/0/com.google.android.inputmethod.latin/databases/PersonalDictionary.db`
- Current DB schema:
  `entry(_id INTEGER PRIMARY KEY, word TEXT, shortcut TEXT, locale TEXT)`
- Current DB local integrity check after pull: `ok`.
- Current DB row count before generated package merge: `17181`.
- Android image does not expose a usable `sqlite3`; SQLite checks are run on the
  pulled local copy.

## Generated packages

### Stage 1: personal learned words

- Local zip:
  `tools/rime_gboard_bridge/out/rime_gboard_bridge_route_a-v20260705-190259.zip`
- Phone copy:
  `/sdcard/Download/rime_gboard_bridge_route_a-v20260705-190259.zip`
- Sources:
  - `custom_phrase.txt`
  - three `sync/<device_id>/rime_ice.userdb.txt` snapshots
- Unique words: `32716`
- Requested Gboard rows: `65373`
- Inserted rows over current DB: `48467`
- Final package DB rows: `65648`
- Package DB integrity: `ok`
- Verified rows:
  - `国家电网`: `guojiadianwang`, `gjdw`
  - `哈卑鄙`: `habeibi`, `hbb`

### Stage 2: personal learned words plus base high-weight top slice

- Local zip:
  `tools/rime_gboard_bridge/out/rime_gboard_bridge_route_a-v20260705-190303.zip`
- Phone copy:
  `/sdcard/Download/rime_gboard_bridge_route_a-v20260705-190303.zip`
- Sources:
  - Stage 1 sources
  - `cn_dicts/base.dict.yaml`
- Limit: `50000` words, sorted by source priority then descending Rime weight.
- Requested Gboard rows: `99941`
- Inserted rows over current DB: `83035`
- Final package DB rows: `100216`
- Package DB integrity: `ok`
- Verified rows:
  - `国家电网`: `guojiadianwang`, `gjdw`
  - `哈卑鄙`: `habeibi`, `hbb`

## Next test order

Install Stage 1 first, force-stop or switch to Gboard, then test:

- `hbb` -> `哈卑鄙`
- `habeibi` -> `哈卑鄙`
- `gjdw` -> `国家电网`
- `guojiadianwang` -> `国家电网`

If Stage 1 is responsive, install Stage 2 and compare CPU, startup delay,
candidate noise, and typing latency.

## 2026-07-05 KSU install failure check

The first KSU install attempt reported failure in the UI, but KSU sulog showed
that the DB write path did finish:

- original DB backed up to
  `/data/adb/rime_gboard_bridge/backups/20260705-190623-user0`
- old DB and sidecars removed
- payload DB written with `dd`
- owner, mode, and SELinux context restored
- Gboard force-stopped after install

The pulled post-install DB had:

- integrity: `ok`
- row count: `100216`
- verified rows:
  - `国家电网`: `guojiadianwang`, `gjdw`
  - `哈卑鄙`: `habeibi`, `hbb`

Root cause: the generated module used `SKIPUNZIP=1`, but `customize.sh` only
extracted `payload/*`. KSU expected `module.prop` in the module update
directory after the script completed, so it left
`/data/adb/modules/rime_gboard_bridge_route_a` with only an `update` marker and
reported module install failure.

Fix: `customize.sh` now extracts `module.prop` into `$MODPATH` before running
install/restore logic.

Fixed packages pushed to the phone:

- Stage 1:
  `/sdcard/Download/rime_gboard_bridge_route_a-v20260705-190929.zip`
- Stage 2:
  `/sdcard/Download/rime_gboard_bridge_route_a-v20260705-190934.zip`

## 2026-07-05 mixed ASCII/CJK learned-word cleanup

Observed odd Gboard personal dictionary entries such as `Go程` and
`QSAZD曾荣获`.

Cause:

- Rime sync snapshots contain learned words whose second column mixes ASCII and
  CJK, for example:
  - `Q S A Z D ceng rong huo` -> `QSAZD曾荣获`
  - `a san zuo Z shui wan de wa` -> `阿三做Z谁玩的哇`
- The Route A builder correctly read the second column as the learned word, but
  pypinyin ignores the ASCII part while generating shortcuts. That made entries
  such as `cengronghuo` -> `QSAZD曾荣获`.
- Three mixed-script rows were already present in the base Gboard DB and were
  being preserved by the merge step.

Fix:

- Default source parsing now filters words that contain both ASCII letters or
  digits and CJK characters.
- `--allow-mixed-script` can be used to keep those words intentionally.
- The DB merge step now also prunes existing mixed ASCII/CJK rows from the base
  DB when mixed-script filtering is active.

Clean Stage 2 package:

- Local zip:
  `tools/rime_gboard_bridge/out/rime_gboard_bridge_route_a-v20260705-192138.zip`
- Phone copy:
  `/sdcard/Download/rime_gboard_bridge_route_a-v20260705-192138.zip`
- DB integrity: `ok`
- DB rows: `100213`
- Mixed ASCII/CJK word rows: `0`
- Verified rows:
  - `国家电网`: `guojiadianwang`, `gjdw`
  - `哈卑鄙`: `habeibi`, `hbb`
