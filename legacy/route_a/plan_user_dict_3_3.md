# Gboard user_dict_3_3 Route Plan

Date: 2026-07-05

## Conclusion

`user_dict_3_3` is worth exploring, but it should be treated as a staged
research route, not as a direct replacement for Route A yet.

The practical target is:

1. Use root/KernelSU only to install or extract the binary file.
2. Generate the binary through an existing input-method importer first.
3. Keep word count conservative, starting around 50k entries.
4. Keep Route A as the rollback path until `user_dict_3_3` survives reboot and
   several days of use.

## What user_dict_3_3 gives us

Compared with Gboard personal dictionary entries, `user_dict_3_3` behaves more
like the real Chinese user dictionary:

- full pinyin, initials, mixed prefix matching, and shuangpin matching are done
  by Gboard itself;
- one word does not need one full-pinyin row plus one initials row;
- candidate behavior is closer to native Gboard Chinese input;
- the file lives at:

```text
/data/user/0/com.google.android.inputmethod.latin/files/user_dict_3_3
```

Confirmed on this phone:

```text
Gboard: 17.4.3.909935335-beta-arm64-v8a
root: KernelSU works
current user_dict_3_3: 6248 bytes
current shortcuts_dict_3_3: 6930776 bytes
```

The current tiny `user_dict_3_3` means the installed Route A result is separate
from the `user_dict_3_3` route.

## Evidence

Public projects and discussions show the same pattern.

- `entr0pia/gboard_dict_3` ships a Magisk module that replaces
  `user_dict_3_3`. It claims 58,053 entries, shuangpin support, simplified and
  traditional support, and uses `光·遇` as the test word.
- Its install script backs up and replaces
  `/data/data/com.google.android.inputmethod.latin/files/user_dict_3_3`, fixes
  owner/mode, and force-stops Gboard.
- Its issue #3 says initials/shuangpin are Gboard optimized queries over
  `user_dict_3_3`, not custom shortcuts inside the dictionary.
- Its issue #5 says candidate ordering/frequency problems are hard because the
  `user_dict_3` data structure is unknown.
- `entr0pia/corpus-of-gboard_dict_3` provides:
  - `user-dictionary.txt`: 58,053 entries, standard Google Pinyin dictionary,
    below an 89,400 upper bound mentioned there.
  - `Gboard词库.zip`: Gboard personal dictionary import, full pinyin only.
  - `user-dictionary-mm.txt`: 773,926 entries, requires modified Google Pinyin,
    and is explicitly warned to lose/clear dictionaries.
- `wuhgit/CustomPinyinDictionary#21` states that real Gboard Chinese dictionary
  type is `dict_3_3` / `user_dict_3_3`, but warns about an approximate 500k
  limit and dictionary clearing. It also says text import is the currently known
  generation route for `dict_3_3`.
- `NZJ-Jimmy/GboardDictionary` says `user_dict_3_3` supports initials and
  shuangpin, but needs root, is hard to make, and needs Google Pinyin.
- A V2EX thread reports that Gboard may not write new learned words to
  `user_dict_3_3` immediately; writes can lag until later or until learning is
  toggled.
- Bilibili search found tutorials for Gboard/Google Pinyin dictionary import,
  but available metadata did not show a public binary writer.

Local binary evidence:

```text
current phone user_dict_3_3:
  size 6248
  contains VariableValueLengthTrie / DATrie / DA-TRIE

entr0pia user_dict_3_3:
  size 12202512
  contains VariableValueLengthTrie / DATrie / DA-TRIE
```

This is not SQLite. It is not the old simple AOSP `UserDict` file either.

## Feasibility

### A. Replacing an existing binary

Feasibility: high.

This is what `entr0pia/gboard_dict_3` already does. For our phone, the installer
needs to:

1. locate Gboard UID;
2. back up the current file;
3. copy the new `user_dict_3_3`;
4. set owner/group to Gboard UID;
5. set mode `0600`;
6. restore SELinux context if needed;
7. force-stop Gboard.

This route proves installation mechanics only. It does not prove we can generate
our own Rime-based binary.

### B. Use old/modified Google Pinyin as a binary generator

Feasibility: medium, best first real route.

The public trail repeatedly points here:

1. Convert Rime words to Google Pinyin text dictionary format.
2. Import that text into Google Pinyin or a known modified Google Pinyin build.
3. Let the input method generate its `user_dict_3_3`.
4. Extract the generated file with root.
5. Package that binary for Gboard through KernelSU/Magisk.

This route avoids reverse engineering the DA-TRIE writer. Its risk is operational:
finding a compatible old/modified Google Pinyin build, isolating it safely, and
confirming the generated file is accepted by current Gboard.

### C. Reverse-engineer and write user_dict_3_3 directly

Feasibility: low for now.

AOSP PinyinIME source documents an old `UserDict` class with lemma arrays,
offsets, scores, sync lists, and an import function for UTF-16LE text. Current
Gboard files instead contain `VariableValueLengthTrie`, `DATrie`, and
`DA-TRIE`. That means AOSP source is useful for concepts and constraints, but
not enough to write the current binary safely.

Direct writer work would need:

1. identify the exact serialized trie format;
2. decode header fields and value encoding;
3. map pinyin IDs, phrase strings, scores, and timestamps;
4. write a minimal 1-word binary and make Gboard accept it;
5. scale after fuzz-safe validation.

This is research work, not the next practical step.

## Recommended staged plan

### Phase 0: Backup and baseline

- Pull current Gboard files:
  - `files/user_dict_3_3`
  - `files/shortcuts_dict_3_3`
  - `databases/PersonalDictionary.db` if present
- Record size, owner, mode, SELinux context.
- Keep the current clean Route A zip as rollback:

```text
tools/rime_gboard_bridge/out/rime_gboard_bridge_route_a-v20260705-192138.zip
```

### Phase 1: Prove binary replacement on this phone

- Install a known-good existing `user_dict_3_3`, preferably entr0pia's 58k
  dictionary.
- Test:
  - `guangyu` -> `光·遇`
  - initials if applicable
  - shuangpin if enabled
- Reboot and retest.
- Check whether file size remains around 12 MB and is not reverted/cleared.

Pass condition: known binary survives install, force-stop, and reboot.

### Phase 2: Build a tiny custom generator experiment

Use Google Pinyin as generator with a tiny list:

```text
ha bei bi,哈卑鄙,100
guo jia dian wang,国家电网,100
guang yu,光遇,100
```

Exact text format must be confirmed against the generator. The AOSP code parses
actual imported entries as pinyin, phrase, frequency, last-modified-time style
records, while public docs/examples vary.

Steps:

1. install Google Pinyin in an isolated test profile or temporarily on phone;
2. import the tiny list;
3. extract its generated `user_dict_3_3`;
4. install that file into Gboard;
5. test full pinyin, initials, and shuangpin.

Pass condition: our own tiny words work through `habeibi` and `hbb` without
PersonalDictionary shortcuts.

### Phase 3: Scale to a curated Rime subset

Initial scale:

- personal Rime userdb snapshots;
- custom phrase;
- high-weight `base.dict.yaml`;
- no `ext` or Tencent mega dictionary at first;
- target 30k to 60k words.

Hard limits:

- keep far below the reported 500k clearing risk;
- avoid the 773k `mm` path unless intentionally stress-testing;
- filter mixed ASCII/CJK words by default;
- keep single-character and very low-quality entries out to reduce candidate
  pollution.

Pass condition: no severe candidate pollution, no file clearing after reboot,
and no obvious Gboard latency increase.

### Phase 4: Package as our own KernelSU module

Reuse the installer shape from Route A, but target:

```text
/data/user/0/com.google.android.inputmethod.latin/files/user_dict_3_3
```

Module behavior:

- backup current `user_dict_3_3`;
- install generated binary;
- set owner/mode/context;
- force-stop Gboard;
- offer restore on reinstall;
- never touch Route A `PersonalDictionary.db` unless explicitly requested.

### Phase 5: Long-run validation

Validate over several sessions:

- after force-stop;
- after reboot;
- after one day;
- after toggling Gboard learning/personalization;
- after adding a few new learned words.

Watch:

- file size;
- whether words disappear;
- whether Gboard clears the file;
- candidate ordering for common short inputs;
- nine-key single-character pollution if nine-key is used.

## Risks and decisions

- Full Rime base/ext/tencent is too large for this route. It belongs in Rime or
  Fcitx5, not Gboard `user_dict_3_3`.
- `user_dict_3_3` improves matching model, but it does not give us precise
  per-word candidate ranking control.
- Modified input method APKs are privacy-sensitive. Use them as an offline
  generator only, preferably with network disabled, then uninstall.
- Route A is still useful for quick, controlled custom phrases. `user_dict_3_3`
  should replace it only after the generator route is proven.

## Next action

Do Phase 1 first: build a KernelSU-compatible test module around the known
entr0pia 58k `user_dict_3_3`, install it, and verify `光·遇` plus reboot
survival. If that passes, move to Phase 2 and use Google Pinyin as a tiny binary
generator.

## 2026-07-05 Update: entr0pia 58k Failed On Current Gboard

The old entr0pia 58k binary installed to the expected path but did not affect
candidate output after reboot on this phone.

Observed state:

```text
Gboard: 17.4.3.909935335-beta-arm64-v8a
entr0pia user_dict_3_3 size: 12202512
old phone blank user_dict_3_3 size: 6248
entr0pia test word in corpus: 光·遇 -> guang yu
result after reboot: 光·遇 not offered
```

The important binary-header difference:

```text
current Gboard blank user_dict_3_3:
  offset 0x0c = 2

entr0pia 2022 user_dict_3_3:
  offset 0x0c = 1
```

Current Gboard also loads Chinese resources from:

```text
files/superpacks/hmmdictionary/zh_CN_2026040702/
```

and contains resources such as:

```text
pinyin_mutable_dictionary_accessor_setting_scheme
pinyin_system_dictionary
pinyin_token_v_3
pinyin_reverse_initial_token_expansion_v_3
shortcuts_mutable_dictionary_accessor_setting_scheme
```

Revised conclusion:

- Replacing with entr0pia's old `user_dict_3_3` is not a useful route on this
  Gboard build.
- Using old Google Pinyin as a generator is now suspect, because it likely
  generates the same old v1 binary family.
- The active route should target the current Gboard v2 user dictionary format,
  using Gboard itself as the oracle.

## Revised Route: Current-Gboard user_dict_3_3 v2

### Route V2-A: Gboard self-generation diff

Goal: learn the v2 binary by forcing current Gboard to create a small user
dictionary, then comparing before/after files.

Steps:

1. Keep Route A and entr0pia modules disabled.
2. Back up the current clean `user_dict_3_3`.
3. In Gboard Chinese Pinyin, repeatedly input and commit a unique test word,
   for example `卡德洛姆` or another word absent from the system dictionary.
4. Trigger Gboard learning flush:
   - toggle learning/personalization if available;
   - force-stop and reopen Gboard;
   - wait/reboot if needed.
5. Pull the new `user_dict_3_3`.
6. Binary-diff old/new:
   - header fields;
   - appended trie/value blocks;
   - changed offsets/counts;
   - whether the word appears via UTF-8, UTF-16, token IDs, or compressed IDs.
7. Repeat with two and three controlled words to identify record boundaries.

Pass condition: one known learned Chinese word can be correlated to a stable
binary delta in current Gboard's own v2 file.

### Route V2-B: Use Gboard import path as generator

Goal: make current Gboard generate v2 dictionaries from importable personal
dictionary data.

Steps:

1. Create a tiny Gboard import zip with one Chinese word and shortcut.
2. Import through Gboard settings.
3. Observe which files change:
   - `PersonalDictionary.db`
   - `shortcuts_dict_3_3`
   - `user_dict_3_3`
   - `files/superpacks/.../shortcuts_*`
4. If `user_dict_3_3` changes, use this as a generator.
5. If only `shortcuts_dict_3_3` changes, this is Route A-like behavior and not
   enough for true pinyin dictionary matching.

Pass condition: import changes current v2 `user_dict_3_3`, not only shortcuts.

### Route V2-C: hmmdictionary superpack patch

Goal: patch the current active Chinese dictionary resources directly.

This is the highest-effect path if feasible, because current Gboard logs show it
actively loads `hmmdictionary/zh_CN_2026040702`.

First targets:

```text
pinyin_system_dictionary
pinyin_token_v_3
pinyin_reverse_initial_token_expansion_v_3
pinyin_mutable_dictionary_accessor_setting_scheme
```

Steps:

1. Pull a full copy of `files/superpacks/hmmdictionary/zh_CN_2026040702`.
2. Identify file formats and magic headers.
3. Check whether entries are FST/trie/protobuf/plain token tables.
4. Search for known words from built-in candidates.
5. Attempt read-only decoding before any patching.

Pass condition: we can decode enough of the active pinyin dictionary to add or
modify one word safely.

### Recommended Next Step

Start with V2-A. It is the least speculative route because it uses the installed
Gboard version as the generator and oracle. V2-B can run in parallel as a quick
check. V2-C is the deeper research route if v2 `user_dict_3_3` proves too opaque.

## 2026-07-05 Update: Accessor Scheme Evidence

A later source-code pass changed the technical center of gravity. Current Gboard
still has a `user_dict_3_3` file, but the file is not the whole contract. It is
enrolled through the HMM mutable dictionary layer and must match the accessor
setting scheme used by the active pinyin engine.

This update supersedes the older "start with V2-A only" recommendation above.

Key evidence from reverse-engineered Gboard source:

- `dxu.java` is the Simplified Chinese pinyin HMM factory. It declares the
  mutable dictionary files:
  `system_optional_dict_3_3`, `contacts_dict_3_3`, `user_dict_3_3`,
  `shortcuts_dict_3_3`.
- The same class maps the pinyin mutable accessors to:
  `pinyin_mutable_dictionary_accessor_setting_scheme`,
  `shortcuts_mutable_dictionary_accessor_setting_scheme`, and
  `pinyin_mutable_dictionary_accessor_setting_scheme_secondary`.
- `dxu.P()` creates `user_dictionary_accessor_for_ime` over `H(3)`, where
  `H(3)` is `user_dict_3_3` when user dictionaries are enabled.
- `dij.F()` opens the local file with `openFileInput(str)` and calls
  `DataManagerImpl.nativeEnrollMutableDictFd(...)`. This is the real enrollment
  gate for a local `user_dict_3_3`.
- `dij.u()` falls back to `nativeEnrollEmptyMutableDict(...)` when file
  enrollment fails. This means a bad replaced file can silently leave Gboard
  running with an empty mutable dictionary.
- `dij.x()` has a migration path around
  `nativeShouldMigrateUserDictionary(...)` and temp files
  `user_dict_3_3.migration_tmp` / `user_dict_3_3.migration_new`.
- `dio.b()` persists mutable dictionaries by writing `user_dict_3_3_tmp`, moving
  the old file to `user_dict_3_3_bak`, then renaming the temp file into place.
  If the native dictionary size is zero, it deletes the target file.
- `AbstractHmmChineseDecodeProcessor.aa()` inserts learned Chinese words through
  `MutableDictionaryAccessorInterfaceImpl.c(tokens, languageIds, value,
  isFullMatch)`, not by writing the binary file directly.
- `MutableDictionaryAccessorInterfaceImpl` exposes native entry points that are
  better hook targets than the binary format itself:
  `nativeInsertOrUpdate`, `nativeAddCount`, `nativeDecreaseCount`,
  `nativePersist`, `nativeNewEmptyDictionary`, `nativeExportAllEntries`, and
  `nativeGetDictionarySize`.
- `lennylxx/gboard` is an independent macOS IME that runs Gboard's native HMM
  engine. Its `hmm_enroll.c` documents practical enrollment of data schemes,
  mutable dictionaries, and mutable dictionary accessor setting schemes. It
  confirms the same scheme names used by `dxu.java`.

Revised interpretation:

- The old entr0pia binary likely failed because current Gboard accepted the
  path but did not enroll it as a valid mutable dictionary under the current
  accessor scheme/version.
- Direct file replacement is now a diagnostic operation only. The durable route
  is to make Gboard's own native mutable accessor create or persist the file.
- Patching the hmmdictionary superpack is still possible, but it is a deeper
  route. The immediate target is the mutable accessor, because it already knows
  how to write the current `user_dict_3_3` format.

### Route V2-D: Mutable Accessor Insertion

Goal: use current Gboard's own HMM native layer as the writer for our Rime words.

Candidate implementations:

1. LSPosed/Xposed hook inside Gboard:
   - wait until `dxu.l(context).P()` or `AbstractHmmChineseDecodeProcessor.t()`
     returns a non-null accessor;
   - call `nativeInsertOrUpdate(...)` or wrapper method `c(...)`;
   - call `nativePersist(...)` through the same path used by `dio.b()`;
   - force refresh with `nativeRefreshData()` or let Gboard reload naturally.
2. Frida proof-of-concept:
   - attach to Gboard;
   - observe calls to `nativeEnrollMutableDictFd`,
     `nativeCreateMutableDictionaryAccessor`, and `nativePersist`;
   - inject one controlled word only after the accessor exists.
3. In-process patched APK or helper class:
   - technically cleanest for experiments;
   - higher install/signature risk and more intrusive than LSPosed.

Minimal pass condition:

```text
Insert one controlled word, e.g. 哈卑鄙:
  tokens: ["ha", "bei", "bi"] or the token array observed from Gboard itself
  value: 哈卑鄙
  persist target: /data/user/0/com.google.android.inputmethod.latin/files/user_dict_3_3

Then verify:
  user_dict_3_3 size changes
  file header remains current v2 family
  habeibi offers 哈卑鄙
  hbb or prefix matching works without PersonalDictionary.db shortcuts
  result survives force-stop and reboot
```

Revised next action:

1. Capture Gboard logs while loading Chinese pinyin and after replacing a bad
   `user_dict_3_3`, looking specifically for `Failed to enroll local dictionary`
   and migration messages.
2. Learn one unique word manually in current Gboard, then pull
   `user_dict_3_3`, `user_dict_3_3_tmp`, `user_dict_3_3_bak`,
   `user_dict_3_3.migration_tmp`, and `user_dict_3_3.migration_new`.
3. If manual learning changes the file, diff before/after and use that as the
   oracle for token/value encoding.
4. If manual learning is delayed or opaque, build a tiny LSPosed/Frida
   experiment to call the mutable accessor directly.

## MutableDictionaryAccessor Write Plan

Date: 2026-07-05

Online/code research did not find an existing public project that batch-writes
Gboard Chinese words through `MutableDictionaryAccessorInterfaceImpl`. The
available evidence still makes this the best current route because it avoids
writing the binary format ourselves and uses Gboard's own native writer.

### Source-backed facts

- Xposed/LSPosed modules run inside the target app process when the app package
  is in scope. This lets a module use the target app's `ClassLoader`, objects,
  and already-loaded native libraries.
- `XposedHelpers.callMethod` and `callStaticMethod` resolve methods with
  `findMethodBestMatch`; LSPosed/Xposed sets reflected methods accessible
  internally. This is enough for private Java wrappers such as
  `MutableDictionaryAccessorInterfaceImpl.c(...)` or native public methods such
  as `nativePersist(...)`, as long as we have a live accessor object.
- Frida can observe Java calls and JNI `RegisterNatives`. This is useful before
  building a persistent module, especially because Gboard's native HMM methods
  are registered rather than conveniently exported as stable symbols.
- `MutableDictionaryAccessorInterface$Entry` confirms the native entry shape:
  `String[] tokens`, `int[] languageIds`, `String value`, `int count`,
  `boolean isFullMatch`, plus a final metadata/int field.
- `die.l()` creates a `dim` with:
  - `a`: committed text/value;
  - `b`: token strings;
  - `c`: language/token ids;
  - `d`: token types;
  - `e`: full-match flag.
- `AbstractHmmChineseDecodeProcessor.aa()` calls
  `accessor.c(l.b, l.c, l.a, l.e)`, and wrapper `c(...)` calls native
  `nativeAddCount(...)` with count `1`.

### Working hypothesis

For a direct insertion POC, the minimum viable Chinese entry is probably:

```text
tokens: ["ha", "bei", "bi"]
languageIds: [0, 0, 0] first; if rejected, observe real ids from Gboard
value: "哈卑鄙"
count/score: 1 for add-count route, or 10/100 for insert-or-update route
isFullMatch: true
```

The key unknown is `languageIds`. Some Gboard paths accept `0` ids for raw
English text. Chinese converted text may expect non-zero ids from Gboard's token
dictionary. Therefore the first experiment should observe real `dim`/Entry
arguments from Gboard before bulk insertion.

### Phase M0: Baseline and safety

1. Keep Route A, entr0pia, and other Gboard dictionary modules disabled.
2. Back up:
   - `/data/user/0/com.google.android.inputmethod.latin/files/user_dict_3_3`
   - `user_dict_3_3_tmp`
   - `user_dict_3_3_bak`
   - `user_dict_3_3.migration_tmp`
   - `user_dict_3_3.migration_new`
3. Record Gboard version, file size, mode, owner, SELinux label, and active
   input subtype.
4. Clear `logcat`, start Gboard Chinese pinyin, and capture HMM logs.

### Phase M1: Frida observation

Goal: learn the real runtime arguments without modifying persistent state.

Hooks:

1. `com.google.android.apps.inputmethod.libs.hmm.EngineFactory.nativeCreateMutableDictionaryAccessor`
   - log `engineId`, `userId`, `dataId`;
   - confirm calls for `user_dictionary_accessor_for_ime` and `user_dict_3_3`.
2. `defpackage.dxu.P()`
   - log when the pinyin IME accessor becomes available;
   - keep a weak reference to the returned accessor for a manual one-shot call.
3. `com.google.android.apps.inputmethod.libs.hmm.MutableDictionaryAccessorInterfaceImpl.c(...)`
   - log `tokens`, `languageIds`, `value`, `isFullMatch`;
   - type and commit several known Chinese candidates manually.
4. `nativeInsertOrUpdate(...)`, `nativeAddCount(...)`, and `nativePersist(...)`
   - log return values and target file path.
5. `DataManagerImpl.nativeEnrollMutableDictFd(...)`
   - log whether current `user_dict_3_3` enrolls successfully at startup.

Pass condition:

```text
We can observe at least one normal Gboard-learned Chinese word with
tokens/value/languageIds, and we know which accessor object writes it.
```

### Phase M2: Frida one-word injection

Goal: prove the write path before building a module.

Procedure:

1. After `dxu.P()` returns a live accessor, call the same Java wrapper or native
   method with one test word.
2. Prefer wrapper order:
   - `accessor.c(tokens, ids, value, true)` first;
   - if not enough, call public native
     `nativeInsertOrUpdate(long, String[], int[], String, int, boolean, boolean)`.
3. Trigger persist:
   - if a live `dio` object is available, use its `b()` method;
   - otherwise call `nativePersist(accessor.a, filesDir + "/user_dict_3_3_tmp")`
     and reproduce `dio.b()` rename logic only after backup.
4. Force-stop/reopen Gboard and test candidates.

Pass condition:

```text
habeibi -> 哈卑鄙 appears without PersonalDictionary.db shortcut rows,
and the result survives force-stop.
```

### Phase M3: LSPosed persistent injector

Goal: turn the proven injection into a repeatable module.

Module behavior:

1. Scope only `com.google.android.inputmethod.latin`.
2. Hook `dxu.P()` or `AbstractHmmChineseDecodeProcessor.t(Context)`.
3. Once a live accessor appears, start a background worker exactly once per
   Gboard data version.
4. Read a compact asset dictionary, initially 100-500 words.
5. Insert entries in small batches, e.g. 50-200 words per tick.
6. Persist after each batch or every few batches.
7. Write a marker file under Gboard files dir or module private dir containing:
   dictionary hash, Gboard version, inserted count, last error.
8. Never touch `PersonalDictionary.db` in this route.

Rollback:

- Disable LSPosed module scope and reboot.
- Restore backed-up `user_dict_3_3`.
- If Gboard clears the file, let it recreate an empty mutable dict, then retry
  with a smaller batch.

### Phase M4: Scale rules

Start tiny and scale only after survival checks:

```text
10 words -> 100 words -> 1k -> 10k -> 30k-60k curated words
```

Keep out:

- mixed ASCII/CJK words unless explicitly whitelisted;
- single characters;
- low-quality Tencent/ext bulk entries;
- very long phrases;
- duplicates already common in Gboard system dictionary.

### Recommended implementation order

1. Frida observe accessor/enroll/persist.
2. Frida inject one word.
3. Pull and diff `user_dict_3_3`.
4. Build LSPosed one-word module.
5. Expand to a 100-word Rime subset.
6. Only then design the Rime-to-Gboard batch converter for this route.
