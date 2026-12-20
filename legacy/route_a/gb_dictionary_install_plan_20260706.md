# Gboard Dictionary Install Plan

Date: 2026-07-06

## Short Conclusion

Update 2026-07-06 12:25: the earlier "write
`PersonalDictionary.db`, then let Gboard rebuild `shortcuts_dict_3_3`" path is
not sufficient on this phone. Local testing showed that Gboard's shortcuts
importer reads `android.provider.UserDictionary.Words` through
`ShortcutsDataManager` and then calls Mozc
`importUserDictionary("__auto_imported_android_shortcuts_dictionary", text)`.
It does not necessarily rewrite `shortcuts_dict_3_3` on disk.

For the current Xiaomi 13 / Android 14 / KernelSU / Gboard
`17.4.3.909935335-beta-arm64-v8a`, the most promising route is now:

```text
Rime selected words
-> Android UserDictionary provider rows with appid=Gboard appId
-> Gboard ShortcutsDataManager / raw ydx import
-> Mozc importUserDictionary("__auto_imported_android_shortcuts_dictionary")
```

This has been proven through Frida to reach the Mozc importer. Candidate recall
still needs UI verification.

Direct `user_dict_3_3` replacement remains useful historical evidence, but it
is not the main path for this phone because local tests showed learned/add-count
entries are accepted without reliable strong recall.

## Public Evidence Checked

- `entr0pia/gboard_dict_3`
  - Repo: https://github.com/entr0pia/gboard_dict_3
  - Ships a Magisk module that directly replaces
    `/data/data/com.google.android.inputmethod.latin/files/user_dict_3_3`.
  - Claims 58,053 entries and uses `光·遇` as a test word.
  - `customize.sh` backs up `user_dict_3_3`, copies the bundled file, fixes
    owner/mode, and force-stops Gboard.
  - Issue #1 includes a case where `guangyu` did not produce the expected word
    until the old local file was deleted and the module was reinstalled.
  - Issue #3 says initials/shuangpin behavior is Gboard's optimized query over
    `user_dict_3_3`, not a shortcut table stored in the file.

- `wuhgit/CustomPinyinDictionary`
  - Repo: https://github.com/wuhgit/CustomPinyinDictionary
  - Current Gboard module is closer to custom phrases / personal dictionary
    behavior than a true Chinese pinyin dictionary.
  - Issue #21 says true Gboard Chinese dictionary is `dict_3_3`, usually
    `user_dict_3_3`, but warns about an approximate 500,000-entry capacity
    limit and clearing behavior.
  - Issue #34 says high CPU still exists on newer Gboard because Gboard
    repeatedly generates a `dict_3_3`-style index for huge custom phrase data.
  - README says the Gboard module is final around `v20260101` and recommends
    rooted users consider command-line/manual installation.

- `studyzy/imewlconverter` issue #111
  - URL: https://github.com/studyzy/imewlconverter/issues/111
  - Describes the root route of copying out
    `PersonalDictionary.db`, editing it on PC, copying it back, and deleting
    `PersonalDictionary.db-shm` / `PersonalDictionary.db-wal`.
  - Reports include both success and failure modes: settings page crash after
    bad copy, a `dd` workaround, and a comment that after roughly 160k imported
    entries only early entries seemed effective.

- `NatoBoram/PersonalDictionary`
  - Repo: https://github.com/NatoBoram/PersonalDictionary
  - Documents Gboard import ZIP format v2:
    `shortcut<TAB>word<TAB>language_tag<TAB>pos_tag`.
  - Warns that importing the same dictionary twice can break Gboard until
    reboot.

- `velviagris/rime_to_gboard`
  - Repo: https://github.com/velviagris/rime_to_gboard
  - Converts Rime `*.userdb.txt` snapshots into Gboard
    `PersonalDictionary.zip`.
  - This supports the PersonalDictionary route, but it is still shortcut based.

## Local Evidence

Device facts:

```text
adb device: <device_serial>
device: Xiaomi 13 / fuxi / Android 14
root: KernelSU
Gboard: com.google.android.inputmethod.latin
version: 17.4.3.909935335-beta-arm64-v8a
```

Known-good local backup:

```text
tools/rime_gboard_bridge/out/gboard_backup_20260705-220840/shortcuts_dict_3_3
size: 6930776
sha256: 429e09bf6599ab87902c5e5959cad171a64e2026d200b46dbbd5c85b4f5a1841
```

Known-good probe snapshot:

```text
tools/rime_gboard_bridge/out/gboard_probe_20260706-110503/PersonalDictionary.db
entry rows: 100216
contains:
  哈卑鄙 / habeibi / zh-CN
  哈卑鄙 / hbb / zh-CN
  广域 / guangyu / zh-CN
  广域 / gy / zh-CN

tools/rime_gboard_bridge/out/gboard_probe_20260706-110503/user_dict_3_3
size: 4936
sha256: 0ea8e268c0df5eda42b898067c7b3d353c9c95eda0c79186719173b1ff90fcf5
```

Frida / reverse-engineering observations:

- Current Gboard registers both `user_dict_3_3` and `shortcuts_dict_3_3`.
- `user_dict_3_3` add-count path:
  - `Accessor.c(tokens=[wo,zao], ids=[16,16], value=我澡, full=true) -> true`
  - `Accessor.c(tokens=[ti,gou], ids=[16,16], value=踢狗, full=true) -> true`
- User reported `wozao` still did not recall `我澡` after repeated commits.
- Conclusion: on this version, `user_dict_3_3` learning accepts events but is
  not a reliable strong custom-word recall layer.
- `shortcuts_dict_3_3` writer path through `mih` can insert entries in memory,
  but `mih.g(); mih.d(...); mih.c()` persists a fresh tiny dictionary and
  overwrites the existing 6.9 MB file.
- Direct root shell writes into Gboard app data can hit SELinux permission
  denial on this device; Frida inside the Gboard process successfully restored
  `shortcuts_dict_3_3`.

2026-07-06 provider/importer observations:

- `content://user_dictionary/words` is backed by:

```text
/data/user/0/com.android.providers.userdictionary/databases/user_dict.db
CREATE TABLE words (
  _id INTEGER PRIMARY KEY,
  word TEXT,
  frequency INTEGER,
  locale TEXT,
  appid INTEGER,
  shortcut TEXT
)
```

- The provider filters rows by caller appId. Rows written with `appid=0` are
  present in SQLite but invisible to Gboard. Gboard's appId is `10389`
  (`u0_a389`), so route-A/provider rows for Gboard must use `appid=10389`.
- Root shell cannot write provider DB directly:

```text
/system/bin/sh: can't create .../databases/codex_probe.tmp: Permission denied
```

- The generalized Frida file writer can write the provider DB by attaching to
  `android.process.acore`, which hosts `com.android.providers.userdictionary`.
- Current Stage 0 provider DB installed on phone:

```text
tools/rime_gboard_bridge/out/userdictionary_provider_stage0_gboard_appid/user_dict.db
sha256: 8d60b11246c87ce5fc471432dcac9c619e8cdf749f5de33bffb683f0b48f0435
rows: 12
appid: 10389
```

- From inside the Gboard process, `ContentResolver.query()` sees all 12 Stage 0
  provider rows.
- `frida_gboard_shortcuts_importer.js triggerproviderraw()` constructs plain
  `ydx`/`ShortcutsDataManager`, registers `Logk`, and imports only the provider
  rows. Confirmed log:

```text
Logk.d row#1 word=哈卑鄙 shortcut=habeibi locale=zh_CN
...
Logk.d row#12 word=踢狗 shortcut=tg locale=zh_CN
Logk.c scheduling import
Lokh.a import id=__auto_imported_android_shortcuts_dictionary chars=248
preview habeibi	哈卑鄙	品詞なし:zh_CN | hbb	哈卑鄙	品詞なし:zh_CN
```

- `admo.B(app).z()` is dangerous for tests because `admo` extends `ydx` and
  then also scans Gboard's internal `PersonalDictionary.db`, causing thousands
  of old Route-A rows to flow into `Logk.d`. Use raw `ydx` for provider-only
  experiments.
- `frequency` in the Android provider row is not used by `Logk.d()`. The
  projection is `word, frequency, locale, shortcut`, but `Logk.d()` reads only
  word, shortcut, locale, and optional fifth-column `pos_tag`. The raw provider
  route therefore cannot improve ranking by changing `frequency`.
- Ranking experiment Stage 0.1 installed:

```text
tools/rime_gboard_bridge/out/userdictionary_provider_stage0_repeat8/user_dict.db
source words: 12
base shortcut rows: 24
repeat: 8
inserted provider rows: 192
sha256: 7da247059cfc235ca3b4dc1578af43db8ac3008a3b2794773829d0dd6a1fb7ed
triggerproviderraw(): Lokh.a chars=4464, lastRows=192
```

  This tests whether duplicate provider/import rows behave like weighting.
  User-side observation: repeat8 did not change candidate ranking. Treat
  duplicate rows as ineffective for ranking; Gboard/Mozc likely deduplicates
  them or ignores duplicates for candidate score.
- Ranking experiment Stage 0.2 installed:

```text
tools/rime_gboard_bridge/stage0_priority_words.tsv
tools/rime_gboard_bridge/out/userdictionary_provider_stage0_priority_full/user_dict.db
source words: 9
shortcut kind: full only
inserted provider rows: 9
sha256: af50a88a06e80ff27f414b507679b1506ddcfb74ca808ca9d33b7c8b2581a339
triggerproviderraw(): Lokh.a chars=239, lastRows=9
```

  This tests whether a small high-priority, low-conflict, full-pinyin-only pack
  ranks better than the broader full+initial smoke pack.

## Route Comparison

### Route 1: Replace `user_dict_3_3`

Effect if it works: best native pinyin behavior, including initials/shuangpin
handled by Gboard.

Current risk:

- Public modules prove older/current-enough devices can work with curated
  58k-scale files.
- Local Gboard 17.4 beta accepted add-count writes but did not recall arbitrary
  rare words.
- Binary format is opaque, and blindly replacing the file can lose personal
  learning.

Verdict: keep as research route, not first production install route.

### Route 2: Generate / install `PersonalDictionary.db`

Effect: strong exact shortcut recall for generated shortcuts.

Generation rule:

```text
国家电网 -> guojiadianwang -> 国家电网
国家电网 -> gjdw          -> 国家电网
哈卑鄙   -> habeibi       -> 哈卑鄙
哈卑鄙   -> hbb           -> 哈卑鄙
```

Current risk:

- Shortcut matching is rigid. Gboard is not doing full pinyin segmentation over
  these rows.
- Too many rows can make Gboard settings slow/crashy or cause only early rows to
  take effect.
- The install mechanism must respect SELinux on this device.

Verdict: primary practical route, with conservative size and verification.

### Route 3: Direct merged `shortcuts_dict_3_3`

Effect: fastest runtime path if we can merge safely.

Current risk:

- File is opaque.
- Empty writer persistence overwrote the existing dictionary during testing.
- Need a reliable export/merge path before this can be safe.

Verdict: advanced route after Route 2 works.

### Route 4: wuhgit-style huge custom phrase module

Effect: broad coverage, easy module install on supported setups.

Current risk:

- Public maintainer explicitly says the Gboard experience is closer to custom
  phrases than true dictionary.
- High CPU/rebuild churn is a known issue.
- Very large Rime `base/ext/tencent` scale is too big for this phone experiment.

Verdict: not suitable for this user goal unless coverage matters more than
candidate quality.

## Recommended Build Strategy

Start small and staged:

1. Stage 0 smoke pack
   - 20-100 entries.
   - Include `哈卑鄙`, `国家电网`, `光遇`, `光·遇`, plus a few personal Rime
     phrases.
   - Verify candidate recall and no Gboard crash.

   Current implementation state: Stage 0 provider DB with appId `10389` is
   installed and raw `ydx` importer has successfully handed the 12 rows to
   Mozc. User later reported that after roughly five minutes the test words did
   appear in Gboard candidates, although some candidates ranked relatively far
   back. This proves the provider -> ShortcutsDataManager -> Mozc importer path
   is effective on the device. Remaining work is ranking/weight tuning and
   staged pack sizing.

2. Stage 1 personal pack
   - `custom_phrase.txt` plus Rime sync `*.userdb.txt`.
   - Filter mixed ASCII/CJK noise such as `Go程` and `QSAZD曾荣获`.
   - Generate full pinyin plus initials rows.

3. Stage 2 curated common pack
   - Add high-weight Rime Ice/base words.
   - Target 30k-60k Chinese words, producing roughly 60k-120k DB rows.
   - Avoid full `base/ext/tencent`; previous parsing found roughly 1.86M words,
     which would become up to 3.72M shortcut rows.

4. Stage 3 optional expansion
   - Increase only after checking:
     - Gboard starts normally.
     - personal dictionary settings page opens.
     - test words recall.
     - `shortcuts_dict_3_3` rebuild finishes without high CPU loop.

## Installer Design

For this phone, build an installer with two independent write backends:

1. PC-side generator
   - Read Rime sources.
   - Deduplicate by `(word, shortcut, locale)`.
   - Preserve or merge current phone `PersonalDictionary.db`.
   - Write SQLite with schema:

```sql
CREATE TABLE entry (
  _id INTEGER PRIMARY KEY,
  word TEXT,
  shortcut TEXT,
  locale TEXT
);
```

2. Phone-side backup
   - Always pull current files first:

```text
/data/user/0/com.google.android.inputmethod.latin/databases/PersonalDictionary.db
/data/user/0/com.google.android.inputmethod.latin/databases/PersonalDictionary.db-wal
/data/user/0/com.google.android.inputmethod.latin/databases/PersonalDictionary.db-shm
/data/user/0/com.google.android.inputmethod.latin/files/shortcuts_dict_3_3
/data/user/0/com.google.android.inputmethod.latin/files/user_dict_3_3
```

3. Write backend A: tested root copy
   - Try only after proving write works on a harmless temp file in the same
     directory.
   - Use `dd`, restore owner/mode/context, delete stale WAL/SHM, force-stop
     Gboard.

4. Write backend B: Gboard-process writer
   - Use Frida to attach to Gboard and write the DB from inside the Gboard
     process with Java `FileOutputStream`.
   - This is the proven method for this phone when root shell direct write is
     blocked by SELinux.

5. Rebuild trigger
   - Force-stop Gboard.
   - Start Gboard / switch to Chinese pinyin.
   - Watch file size/mtime/hash for `shortcuts_dict_3_3`.
   - Verify candidate test words from the UI.

6. Rollback
   - Restore backed-up DB and dictionary files.
   - Remove WAL/SHM sidecars after DB restore.
   - Force-stop Gboard.
   - Verify known-good `shortcuts_dict_3_3` hash when restoring the old state.

## Next Experiment

Do not build a large module next. Build a 20-100 entry smoke pack and install it
through the same final mechanism planned for the real pack.

Pass criteria:

- `PersonalDictionary.db` row count increases by the expected number.
- `shortcuts_dict_3_3` mtime/hash changes after Gboard starts.
- `habeibi` and `hbb` recall `哈卑鄙`.
- `guojiadianwang` and `gjdw` recall `国家电网`.
- Personal dictionary settings page opens without crash.
- Gboard CPU does not stay high after rebuild.

If this passes, build Stage 1 personal pack. If it fails, inspect whether Gboard
rebuilt `shortcuts_dict_3_3`; if not, the blocker is rebuild trigger/accessor
scheme, not pinyin generation.

## 2026-07-06 Pinyin Segmentation Observation

Stage 0.2 full-pinyin-only provider rows improved candidate rank for some test
words.

Observed issue:

- Typing `nihao` is segmented/displayed by Gboard as `ni hao`.
- Typing `tigou` is segmented/displayed as `t i g o u`, not `ti gou`.

Interpretation:

Gboard has a pinyin syllable/language-model segmentation layer before candidate
ranking. If an uncommon full-pinyin string falls back to letter-by-letter
segmentation, imported shortcuts may still match as raw shortcut text, but they
are less likely to behave like native pinyin readings. This can hurt recall,
ranking, correction, and phrase-level composition for rare words.

Next experiment:

- For selected rare words, install duplicate shortcut variants:
  - compact full pinyin, e.g. `tigou`
  - syllable-separated reading, e.g. `ti gou`
  - apostrophe-separated reading, e.g. `ti'gou`
- Compare candidate position and whether Gboard displays the reading as real
  syllables.

If separated readings rank better, the generator should emit syllable-separated
variants for medium/high priority entries instead of relying only on compact
full pinyin.

### Segmentation Experiment Install

Installed provider DB:

```text
tools/rime_gboard_bridge/out/userdictionary_provider_segmentation_20260706_v2/user_dict.db
sha256: ba1f9dc27e626c0502da16729a5a2eba067c44dc926724141f2520b773698408
provider rows for appid=10389: 21
```

The provider rows included compact, space-separated, and apostrophe-separated
shortcuts for:

- `踢狗`
- `猫标`
- `哈气儿`
- `顺飞`

It also preserved the previous compact priority rows:

- `哈卑鄙` -> `habeibi`
- `国家电网` -> `guojiadianwang`
- `光·遇` -> `guangyu`
- `我澡` -> `wozao`
- `踢狗` -> `tigou`
- `小企鹅输入法` -> `xiaoqieshurufa`
- `仓输入法` -> `cangshurufa`
- `雾凇拼音` -> `wusongpinyin`
- `候选邮箱` -> `houxuanyouxiang`

Raw provider import verification:

```text
Logk.d rows seen: 21
Lokh.a import id: __auto_imported_android_shortcuts_dictionary
Mozc import chars: 396
Mozc import lines: 16
```

Actual lines passed into Mozc:

```text
habeibi        哈卑鄙
guojiadianwang 国家电网
guangyu        光·遇
wozao          我澡
tigou          踢狗
xiaoqieshurufa 小企鹅输入法
cangshurufa    仓输入法
wusongpinyin   雾凇拼音
houxuanyouxiang 候选邮箱
ti'gou         踢狗
maobiao        猫标
mao'biao       猫标
haqier         哈气儿
ha'qi'er       哈气儿
shunfei        顺飞
shun'fei       顺飞
```

Important result:

Space-separated shortcuts were visible to the provider reader but filtered
before Mozc import. For this route, `ti gou`, `mao biao`, `ha qi er`,
`ha qier`, and `shun fei` do not become effective Gboard shortcuts. Compact
full pinyin and apostrophe-separated pinyin do become effective.

### Follow-up Judgement

The phone's `shortcuts_dict_3_3` was updated at `2026-07-06 13:39` and reached
about `6.9 MB`, so the provider import/rebuild completed on disk.

User-visible confirmation should be immediate to a few minutes after Gboard
restart, provided the active keyboard is Gboard `简体中文（拼音）`. A good sentinel
is `mao'biao` or `maobiao` -> `猫标`; these strings are not normal Gboard
suggestions and were confirmed in the Mozc import text. If neither appears
after switching to Gboard Chinese Pinyin and restarting Gboard, treat it as UI
not using the rebuilt dictionary or the candidate being suppressed/ranked too
low.

Current system state observed during troubleshooting:

```text
default_input_method = org.fcitx.fcitx5.android/.input.FcitxInputMethodService
Gboard enabled subtype list includes 简体中文（拼音） and Alphabet
```

So user-side tests can be polluted by being in Fcitx or Gboard Alphabet rather
than Gboard Chinese Pinyin.

Web/source-backed judgement:

- `wuhgit/CustomPinyinDictionary#21` explicitly says the Gboard custom phrase
  route is not a real pinyin dictionary. It cannot correctly segment pinyin or
  provide full/initial/mixed matching; it requires exact shortcut strings.
- The same issue identifies real Gboard pinyin dictionary behavior as
  `dict_3_3` / `user_dict_3_3`, inherited from Google Pinyin Input.

Macro conclusion:

Provider/shortcut import cannot make Gboard parse unknown strings like `tigou`
as `ti gou` globally. It only adds exact shortcut triggers. A global fix must
either:

1. use a real `user_dict_3_3`/`dict_3_3` route that the pinyin engine treats as
   native dictionary data, or
2. fix an active-keyboard/state issue if even normal `nihao` is displayed as
   `n i h a o`.

For `nihao -> n i h a o`, first verify active keyboard/subtype and try disabling
Gboard Chinese Pinyin's inline composing option. Web reports show inline
composing can break Chinese pinyin composition in some editors, though that is
an app/editor interaction rather than dictionary installation.
