# Gboard MutableDictionaryAccessor Handoff

Date: 2026-07-05

## Goal

Try writing Gboard Chinese words through Gboard's own
`MutableDictionaryAccessorImpl` instead of replacing `user_dict_3_3` directly.

Target test word:

```text
habeibi -> 哈卑鄙
tokens: ["ha", "bei", "bi"]
ids first attempt: [0, 0, 0]
```

## Device

```text
adb device: <device_serial>
device model: Xiaomi 13 / fuxi / 2211133C
Android: 14 / API 34
ABI: arm64-v8a
root: KernelSU works
Gboard package: com.google.android.inputmethod.latin
Gboard version: 17.4.3.909935335-beta-arm64-v8a
Gboard data: /data/user/0/com.google.android.inputmethod.latin
```

Useful checks:

```powershell
adb devices -l
adb shell su -c id
adb shell pm path com.google.android.inputmethod.latin
adb shell dumpsys package com.google.android.inputmethod.latin | Select-String -Pattern 'versionName|versionCode|primaryCpuAbi'
```

## Frida setup notes

Frida 17.15.3 installed successfully but failed for Java hooks:

```text
ReferenceError: 'Java' is not defined
```

This matches public reports that Frida 17+ separated Java bridges / has Android
Java bridge issues. Downgraded to:

```text
frida==16.5.9
frida-tools==13.7.1
```

Install command used:

```powershell
python -m pip install --force-reinstall "frida-tools==13.7.1" "frida==16.5.9"
```

This creates a Python dependency warning because `websockets` becomes 13.1 while
`langgraph-sdk` / `langsmith` want newer websockets. It did not block Frida.

Downloaded server:

```text
tools/rime_gboard_bridge/out/frida/frida-server-16.5.9-android-arm64
```

Important: `frida-server -D` under `adb shell su 0 -c` can daemonize back into
`shell` context on this KSU setup. That causes attach failures. The working
method is to start frida-server in foreground from a hidden host-side adb
process:

```powershell
adb shell su 0 -c 'pkill -f frida-server || true'
Start-Sleep -Seconds 1
Start-Process -FilePath 'adb' -ArgumentList @('shell','su','0','-c','/data/local/tmp/frida-server') -WindowStyle Hidden
Start-Sleep -Seconds 3
adb shell su 0 -c 'ps -A -o PID,USER,LABEL,ARGS | grep frida-server | grep -v grep'
```

Expected:

```text
root u:r:ksu:s0 frida-server
```

Java bridge sanity test against Settings passed:

```text
typeof Java=object
Java.available=true
2211133C
```

## Current APK reverse engineering

Pulled current APKs to:

```text
tools/rime_gboard_bridge/out/gboard_apk/base.apk
tools/rime_gboard_bridge/out/gboard_apk/split_brella_feature_split.apk
```

Decoded base APK with apktool:

```text
tools/rime_gboard_bridge/out/gboard_apk_dec/base
```

The AdrianAndroid source class names are close but not exact for this installed
Gboard.

Current installed Gboard class names found by `rg` over smali:

```text
MutableDictionaryAccessorInterfaceImpl -> com.google.android.apps.inputmethod.libs.hmm.MutableDictionaryAccessorImpl
dxu equivalent -> ple
dij equivalent -> mgo
dio/mutable accessor persist helper equivalent -> mgv
djq/shortcut writer area -> mih
```

Key files:

```text
tools/rime_gboard_bridge/out/gboard_apk_dec/base/smali_classes2/ple.smali
tools/rime_gboard_bridge/out/gboard_apk_dec/base/smali_classes2/mgo.smali
tools/rime_gboard_bridge/out/gboard_apk_dec/base/smali_classes2/mih.smali
tools/rime_gboard_bridge/out/gboard_apk_dec/base/smali_classes2/mgv.smali
tools/rime_gboard_bridge/out/gboard_apk_dec/base/smali_classes2/com/google/android/apps/inputmethod/libs/hmm/MutableDictionaryAccessorImpl.smali
```

Important `ple.smali` facts:

```text
ple.f(Context) -> singleton pinyin factory
ple.r() -> MutableDictionaryAccessorImpl for user_dictionary_accessor_for_ime
ple has pinyin_mutable_dictionary_accessor_setting_scheme strings
ple has user_dictionary_accessor_for_ime at around lines 2937 and 2964
```

Important accessor facts from current APK:

```text
class: com.google.android.apps.inputmethod.libs.hmm.MutableDictionaryAccessorImpl
field: public final a:Lxrw;
handle: accessor.a.value.a() in Frida

public final c(String[] tokens, int[] ids, String value, boolean full) -> nativeAddCount(..., count=1)
public static native nativeInsertOrUpdate(long, String[], int[], String, int, boolean, boolean)
public static native nativePersist(long, String path)
public static native nativeGetDictionarySize(long)
```

## Frida script

Script path:

```text
tools/rime_gboard_bridge/frida_gboard_mutable_accessor.js
```

Current status:

- hooks `EngineFactory.nativeCreateMutableDictionaryAccessor`
- hooks `DataManagerImpl.nativeEnrollMutableDictFd`
- hooks `MutableDictionaryAccessorImpl.c`
- hooks array/string `nativeInsertOrUpdate`
- hooks `nativePersist`
- hooks `nativeGetDictionarySize`
- now patched to try `ple.r()` instead of `defpackage.dxu.P()`
- RPC includes:
  - `status()`
  - `capturepinyin()`
  - `injecthabeibi()`
  - `persisttmp()`

Last run before the latest patch:

```text
hooked EngineFactory nativeCreateMutableDictionaryAccessor
hooked DataManagerImpl nativeEnrollMutableDictFd
hooked MutableDictionaryAccessorImpl.c
hooked nativeInsertOrUpdate array/string
hooked nativePersist
hooked nativeGetDictionarySize
dxu hook failed because defpackage.dxu not found
STATUS hasAccessor=false
```

The script was then patched to:

```javascript
PinyinFactory = Java.use('ple')
PinyinFactory.f(app).r()
```

Need to rerun after this patch.

## 2026-07-05 later observations

`capturepinyin()` after patch worked:

```text
nativeEnrollMutableDictFd dataId=user_dict_3_3 type=23 len=12202512 flags=0 -> true
nativeEnrollMutableDictFd dataId=shortcuts_dict_3_3 type=24 len=6930776 flags=4 -> true
captured accessor from rpc.capturepinyin
CAPTURE ok=true
```

This means the old 12 MB `user_dict_3_3` is currently enrolling successfully
under this Gboard build, even though earlier UI testing did not show the
expected `光·遇` candidate. The remaining issue may be candidate path/subtype,
not just file enrollment.

Tried direct wrapper insertion:

```text
accessor.c(tokens=["ha","bei","bi"], ids=[0,0,0], value="哈卑鄙", full=true) -> false
```

So Chinese ids cannot be blindly zero for this route.

Manual observation window caused a large flood from the shortcuts dictionary:

```text
nativeCreateMutableDictionaryAccessor
  engineId=zh_t_i0_pinyin_shortcuts_dictionary_accessor
  dataId=shortcuts_dict_3_3

nativeCreateMutableDictionaryAccessor
  engineId=en_shortcut_dictionary_accessor
  dataId=shortcuts_dict_3_3_english

nativeInsertOrUpdate[] handle=<shortcuts handle>
  tokens=[c,h,e,n,g]
  ids=[26,26,26,26,26]
  value=Go程
  count=255
  full=false
  z2=true
  -> true
```

This flood also included `QSAZD曾荣获` and many common Chinese phrases. It is
very likely Gboard was rebuilding `shortcuts_dict_3_3` from
`PersonalDictionary.db` / Route A style entries. This explains where the polluted
mixed ASCII/CJK entries are coming from.

The flood destroyed the Frida script after huge output. Next script revision
should:

- store handles from `nativeCreateMutableDictionaryAccessor`;
- distinguish user handle vs shortcuts handle;
- avoid logging every shortcuts insertion;
- log only `Accessor.c`, user-handle insertions, and values containing test
  strings such as `哈卑鄙`;
- try direct static `nativeInsertOrUpdate` on the user handle.

Potential next injection attempts:

```text
User handle from nativeCreateMutableDictionaryAccessor:
  engineId=user_dictionary_accessor_for_ime
  userId=
  dataId=

Try public nativeInsertOrUpdate on that handle:
  tokens=["ha","bei","bi"], ids=[26,26,26], value="哈卑鄙", count=255, full=false, z2=true
  tokens=["h","a","b","e","i","b","i"], ids=[26...], value="哈卑鄙", count=255, full=false, z2=true
```

Do not persist until a candidate effect is observed.

## Commands to continue

Ensure Gboard process:

```powershell
adb shell am start -n com.google.android.inputmethod.latin/com.google.android.libraries.inputmethod.launcher.LauncherActivity
adb shell pidof com.google.android.inputmethod.latin
```

Run Frida script and capture accessor:

```powershell
@'
import frida, time, pathlib, subprocess
pid = int(subprocess.check_output(['adb','shell','pidof','com.google.android.inputmethod.latin'], text=True).strip().split()[0])
code = pathlib.Path(r'tools\rime_gboard_bridge\frida_gboard_mutable_accessor.js').read_text(encoding='utf-8')
dev = frida.get_usb_device(timeout=5)
sess = dev.attach(pid)
script = sess.create_script(code)
script.on('message', lambda msg, data: print('MESSAGE', msg, flush=True))
script.load()
time.sleep(2)
print('STATUS0', script.exports_sync.status(), flush=True)
print('CAPTURE', script.exports_sync.capturepinyin(), flush=True)
print('STATUS1', script.exports_sync.status(), flush=True)
# Injection should only be attempted after capturepinyin has ok=true.
# print('INJECT', script.exports_sync.injecthabeibi(), flush=True)
# print('PERSISTTMP', script.exports_sync.persisttmp(), flush=True)
time.sleep(2)
sess.detach()
'@ | python -
```

If `capturepinyin()` works, next safe test:

1. Back up current `user_dict_3_3`.
2. Call `injecthabeibi()`.
3. Observe return value and hooks.
4. Avoid manual rename from tmp to real file until `nativePersist` result is
   understood.

Backup command:

```powershell
$stamp = Get-Date -Format yyyyMMdd-HHmmss
New-Item -ItemType Directory -Force -Path "tools\rime_gboard_bridge\out\gboard_backup_$stamp" | Out-Null
adb shell su 0 -c 'ls -lZ /data/user/0/com.google.android.inputmethod.latin/files/user_dict_3_3* 2>/dev/null || true'
adb pull /data/user/0/com.google.android.inputmethod.latin/files/user_dict_3_3 "tools\rime_gboard_bridge\out\gboard_backup_$stamp\user_dict_3_3"
```

## Current caveats

- System IME was switched to Gboard during the experiment:

```powershell
adb shell ime set com.google.android.inputmethod.latin/com.android.inputmethod.latin.LatinIME
```

Previous current IME seen earlier was Fcitx5:

```text
org.fcitx.fcitx5.android/.input.FcitxInputMethodService
```

Restore if needed:

```powershell
adb shell ime set org.fcitx.fcitx5.android/.input.FcitxInputMethodService
```

- We have not yet proven `ids=[0,0,0]` works for Chinese.
- We have not yet persisted to real `user_dict_3_3`; only planned tmp persist.
- Do not re-enable Route A/entr0pia while testing this path.

## 2026-07-06 provider-backed shortcuts importer breakthrough

New files:

```text
tools/rime_gboard_bridge/frida_gboard_shortcuts_importer.js
tools/rime_gboard_bridge/out/userdictionary_provider_stage0_gboard_appid/user_dict.db
```

`frida_write_gboard_file.py` was generalized with:

```text
--package
--launcher
--start-adb
--pid
```

This lets the same in-process writer attach to `android.process.acore`, which
hosts `com.android.providers.userdictionary`.

Provider DB facts:

```text
path: /data/user/0/com.android.providers.userdictionary/databases/user_dict.db
table: words(_id, word, frequency, locale, appid, shortcut)
Gboard appId: 10389
```

Rows with `appid=0` are invisible to Gboard. Rows with `appid=10389` are visible
from inside the Gboard process:

```text
哈卑鄙 / habeibi
哈卑鄙 / hbb
国家电网 / guojiadianwang
国家电网 / gjdw
光遇 / guangyu
光遇 / gy
光·遇 / guangyu
光·遇 / gy
我澡 / wozao
我澡 / wz
踢狗 / tigou
踢狗 / tg
```

The raw provider-only importer path works:

```text
frida_gboard_shortcuts_importer.js -> triggerproviderraw()
constructs ydx(app)
registers Logk via manager.o(Logk)
calls manager.z()
Logk receives 12 rows
Logk.c schedules import
Lokh.a("__auto_imported_android_shortcuts_dictionary", text) receives 248 chars
```

Important distinction:

- `triggerproviderraw()` using plain `ydx` imports only provider rows.
- `admo.B(app).z()` imports provider rows and then scans Gboard's internal
  `PersonalDictionary.db`; on the current phone this started feeding thousands
  of old Route-A rows into `Logk.d`. Avoid `admo` for clean Stage 0 testing.

Current phone state after this test:

```text
provider user_dict.db installed with 12 Stage 0 rows, appid=10389
Gboard shortcuts_dict_3_3 remained on the known-good 6.9 MB path earlier
Gboard process was force-stopped after the accidental admo broad import
raw ydx import was then run successfully
```

Next step:

```text
Set Gboard as IME, open a text field, test hbb/habeibi/wozao/tigou/guojiadianwang.
If candidates appear, package the provider DB writer/import trigger.
If candidates do not appear, the importer reaches Mozc but the active Chinese
decoder/candidate surface is not consuming this auto-imported dictionary.
```

User verification:

```text
After waiting about five minutes, Stage 0 words appeared in Gboard candidates.
Some candidates ranked relatively far back.
```

Interpretation:

```text
The provider-backed importer path works end-to-end. Candidate delay/ranking is
now the main problem. Current rows use frequency=250 and empty pos_tag, which
serializes as 品詞なし:zh_CN. Next experiments should compare frequency=255,
pos_tag values, insertion order, and a small high-priority-only pack before any
large import.
```

Correction after code reading:

```text
frequency is ignored by Logk.d() for the raw provider route. ydx projects
word, frequency, locale, shortcut, but Logk.d() reads word, shortcut, locale and
optional fifth-column pos_tag. Raw provider rows have no pos_tag column, so the
serialized Mozc import line uses 品詞なし:zh_CN.
```

Stage 0.1 ranking experiment installed and triggered:

```text
script: tools/rime_gboard_bridge/build_provider_userdict_db.py
db: tools/rime_gboard_bridge/out/userdictionary_provider_stage0_repeat8/user_dict.db
appid: 10389
source words: 12
base shortcut rows: 24
repeat: 8
inserted rows: 192
sha256: 7da247059cfc235ca3b4dc1578af43db8ac3008a3b2794773829d0dd6a1fb7ed
trigger: frida_gboard_shortcuts_importer.js triggerproviderraw()
result: Logk.d lastRows=192; Lokh.a chars=4464; no script error
```

Next user check:

```text
After the same several-minute delay, compare candidate rank for hbb/habeibi,
wozao/wz, tigou/tg, guojiadianwang/gjdw, and the extra Stage 0 words such as
houxuanyouxiang/yhc? (generated shortcut is houxuanyouxiang and hxyx for 候选邮箱).
If duplicate rows improve rank, repeat can become a tunable weight. If not, use
selection/order and smaller high-priority packs instead.
```

User result:

```text
repeat8 did not change candidate ranking.
```

Interpretation:

```text
Duplicate provider/import rows are not a useful weighting mechanism. Mozc/Gboard
likely deduplicates repeated entries or ranking ignores repeated import lines.
Next ranking levers are smaller high-priority packs, conflict reduction, and
possibly pos_tag/direct importer experiments.
```

Stage 0.2 ranking experiment installed and triggered:

```text
word list: tools/rime_gboard_bridge/stage0_priority_words.tsv
db: tools/rime_gboard_bridge/out/userdictionary_provider_stage0_priority_full/user_dict.db
appid: 10389
source words: 9
shortcut kind: full only
inserted rows: 9
sha256: af50a88a06e80ff27f414b507679b1506ddcfb74ca808ca9d33b7c8b2581a339
trigger: frida_gboard_shortcuts_importer.js triggerproviderraw()
result: Logk.d lastRows=9; Lokh.a chars=239; no script error
```

Test after several-minute refresh delay:

```text
habeibi -> 哈卑鄙
guojiadianwang -> 国家电网
guangyu -> 光·遇
wozao -> 我澡
tigou -> 踢狗
xiaoqieshurufa -> 小企鹅输入法
cangshurufa -> 仓输入法
wusongpinyin -> 雾凇拼音
houxuanyouxiang -> 候选邮箱
```

## 2026-07-05 shortcuts writer experiment

User suggested using `shortcuts_dict_3_3`, and manually committed rare words
such as `我澡` and `踢狗`.

Confirmed from smali:

```text
ple.u: system_optional_dict_3_3, contacts_dict_3_3, user_dict_3_3, shortcuts_dict_3_3
ple.x: zh_t_i0_pinyin_new_words_dictionary_accessor,
       zh_t_i0_pinyin_contacts_dictionary_accessor,
       zh_t_i0_pinyin_user_dictionary_accessor,
       zh_t_i0_pinyin_shortcuts_dictionary_accessor,
       zh_t_i0_pinyin_user_dictionary_accessor
mgo.Q(I) is 1-based, so Q(4) creates the shortcuts accessor.
```

Direct JS calls to public static
`MutableDictionaryAccessorImpl.nativeInsertOrUpdate(long, ...)` failed at first
because Gboard native handles are 64-bit negative integers and Frida/JS rounded
them. Example: hook printed `-5476376645145138000`, status showed
`-5476376645145138240`. Passing the rounded handle makes native return `false`.

Direct `shortcutsAccessor.c(tokens, ids, word, full)` also returned `false` for
all tested entries. That path calls nativeAddCount and is not the shortcuts
writer path.

The working path is Gboard's own shortcuts writer:

```text
mih writer + jal mig implementation
mih.g() -> new mgv(factory, 4) -> Q(4) shortcuts accessor
mih.d([word, frequency, locale, shortcut]) -> jal builds Entry
jal lowercases shortcut and calls mgw.a(shortcut)
ids are filled with 26
mih.d() calls nativeInsertOrUpdate(handle, tokens, ids, word, count, full, z2)
```

In-memory `mih.d()` tests succeeded:

```text
habeibi -> 哈卑鄙 -> true
hbb     -> 哈卑鄙 -> true
wizao   -> 我澡   -> true
wz      -> 我澡   -> true
tigou   -> 踢狗   -> true
tg      -> 踢狗   -> true
```

Important failure/risk: calling `mih.g(); mih.d(...); mih.c()` persists a new
small shortcuts dictionary, not an append-only modification of the existing
6.9 MB `shortcuts_dict_3_3`. It produced:

```text
nativeGetDictionarySize -> 9
nativePersist path=/data/user/0/com.google.android.inputmethod.latin/files/shortcuts_dict_3_3_tmp -> true
nativeEnrollMutableDictFd dataId=shortcuts_dict_3_3 type=24 len=9912 flags=4 -> true
```

User reported candidates/shortcuts were gone after this. The original
`shortcuts_dict_3_3` backup had already been made:

```text
local backup:
tools/rime_gboard_bridge/out/gboard_backup_20260705-220840/shortcuts_dict_3_3
size: 6930776
sha256: 429e09bf6599ab87902c5e5959cad171a64e2026d200b46dbbd5c85b4f5a1841
```

Root shell could list app files but could not write them because SELinux denied
direct writes:

```text
/system/bin/sh: can't create /data/user/0/.../files/shortcuts_dict_3_3: Permission denied
```

Successful rollback method: attach Frida to Gboard and write the backup from
inside the Gboard process with Java `FileOutputStream`, chunked over RPC. Gboard
process SHA256 after restore:

```text
length: 6930776
sha256: 429e09bf6599ab87902c5e5959cad171a64e2026d200b46dbbd5c85b4f5a1841
```

Next technical direction:

- Do not call `mih.g()` on an empty writer and then `mih.c()` as the final
  import path; it replaces the whole shortcuts dictionary.
- If using `shortcuts_dict_3_3`, either start from exported existing entries
  and merge before persist, or rely on Gboard's PersonalDictionary rebuild path
  to regenerate the full file.
- Investigate private native export methods on `MutableDictionaryAccessorImpl`:
  `nativeExportAllEntries` / `nativeExportAllModifiedEntries`. If callable via
  reflection/Frida, export existing shortcuts entries, append Rime-derived
  entries, then persist the merged dictionary.
- Keep backup/restore RPC handy before any further persist experiment.

## 2026-07-06 Gboard learning / user_dict_3_3 observations

User later manually committed more rare words and asked why `wozao` still does
not suggest `我澡` after committing it three times.

Current observed facts:

```text
default IME was com.iflytek.inputmethod/.FlyIME at first.
Switched temporarily to Gboard for diagnostics:
com.google.android.inputmethod.latin/com.android.inputmethod.latin.LatinIME
```

File state after user commits:

```text
shortcuts_dict_3_3         6930776 bytes, mtime 2026-07-06 11:10
shortcuts_dict_3_3_english    2792 bytes, mtime 2026-07-06 11:10
user_dict_3_3                4936 bytes, mtime 2026-07-06 10:44
```

`PersonalDictionary.db` snapshot:

```text
entry table rows: 100216
schema: _id, word, shortcut, locale
recent rows are Route-A style pairs, e.g.
  利用网络 / liyongwangluo
  利用网络 / lywl
```

`PersonalDictionary.db` contains `哈卑鄙` and `广域` pairs:

```text
哈卑鄙 -> habeibi, hbb
广域   -> guangyu, gy
```

It does not contain:

```text
我澡
踢狗
```

So manual Gboard commit learning is not inserted into
`PersonalDictionary.db`.

Live Frida observation while user committed rare words through Gboard Chinese
pinyin:

```text
createAccessor engine=user_dictionary_accessor_for_ime data=user_dict_3_3
createAccessor engine=en_user_dictionary_accessor data=user_dict_3_3_english
Accessor.c tokens=[wo,zao] ids=[16,16] value=我澡 full=true -> true
Accessor.c tokens=[ti,gou] ids=[16,16] value=踢狗 full=true -> true
```

This is the exact learning path:

```text
MutableDictionaryAccessorImpl.c(tokens, ids, value, full)
-> nativeAddCount(...)
tokens are pinyin syllables, not letters.
ids are 16 for each syllable.
full is true.
```

Earlier manual injection failed with `[0,0,0]` and `[26,26,...]`. Later
manual injection with `ids=16` and `full=true` returned true for:

```text
哈卑鄙: [ha, bei, bi]
我澡:   [wo, zao]
踢狗:   [ti, gou]
```

But user reported `wozao` still did not produce `我澡`. This implies
`user_dict_3_3` is a weak learning/adaptation layer, not a strong candidate
injection dictionary. It can accept add-count events, but that alone does not
guarantee arbitrary new phrases become recallable candidates.

Additional evidence:

```text
user_dict_3_3 file mtime did not update after live commit/add-count events.
trainingcachev3.db tables were empty.
nativeExportAllEntries/nativeExportAllModifiedEntries on user accessor returned
empty/null while native size/count could be nonzero.
```

The current best interpretation:

- Gboard records manual commits through `user_dict_3_3` with syllable tokens and
  id 16.
- This path probably boosts/ranks entries that the decoder already knows how to
  produce, or stores non-exportable adaptation state.
- It is not equivalent to Rime `userdb` and should not be used as the main Rime
  import route if the goal is strong recall of arbitrary custom words.
- Strong recall still points back to `PersonalDictionary.db` ->
  `shortcuts_dict_3_3`, or to a merged full shortcuts dictionary.

Important nuance:

`shortcuts_dict_3_3` is dangerous to persist by starting from an empty
`mih.g()` writer because it replaces the whole file. A safer route is either:

1. Manipulate `PersonalDictionary.db` and trigger Gboard's own shortcuts rebuild.
2. Export or reconstruct existing shortcuts entries, merge Rime-derived entries,
   then persist the merged shortcuts dictionary.
