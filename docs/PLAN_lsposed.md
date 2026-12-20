# LSPosed Hook 方案:GBoard 原生拼音词库持久化 + Rime 外挂注入

> 阶段 2 计划。承接 `PLAN.md`(Stage 0 试探)与 `notes/route4_probe_20260827.md`。
> 目标:解决 12.2MB Rime/58k 原生拼音词库被 `SaveDictionaryTask` 截断覆盖为 2.7KB 的问题,实现「自然拼音音节切分 + 简拼 + 动态加权」的稳定原生体验,同时保留 GBoard 自学习。

---

## 0. 已验证的 ground truth(dex 字节级,勿再猜)

### 0.1 真实运行时类名(混淆 vs 非混淆)
| 逻辑类名(log tag) | 真实 dex class 描述符 | 是否混淆 | Hook 安全性 |
|---|---|---|---|
| `MutableDictionaryAccessorImpl` | `Lcom/google/android/apps/inputmethod/libs/hmm/MutableDictionaryAccessorImpl;` | **否**(JNI) | ✅ 稳定 |
| `DataManagerImpl` | `Lcom/google/android/apps/inputmethod/libs/hmm/DataManagerImpl;` | **否**(JNI) | ✅ 稳定 |
| `EngineFactory` | `Lcom/.../hmm/EngineFactory;` | **否**(JNI) | ✅ 稳定 |
| `SaveDictionaryTask` | `Lvvf;`(默认包) | **是** | ⚠️ 随 beta 变 |
| `DictionaryAccessor` | `Lvtz;`(默认包) | **是** | ⚠️ 随 beta 变 |
| `AbstractHmmEngineFactory` | `Lvts;`(默认包) | **是** | ⚠️ 随 beta 变 |

**结论**:只 hook 非混淆 JNI 类(`MutableDictionaryAccessorImpl` / `DataManagerImpl` / `EngineFactory`),不要按 `AbstractHmmEngineFactory` 等 log tag 名找类(会 ClassNotFoundException)。

### 0.2 user_dict 映射(已确认)
- dataId = `3`,key = `user_dictionary_accessor`,file = `user_dict_3_3`
- 词典数组:`b = {new_words, contacts, user, shortcuts}_dictionary_accessor`;dataId 数组 `s = {2,4,3,5}`(user=3,与 `vvf.d={3}` 吻合)
- 文件名数组(子类覆写 `o()`):`{system_optional_dict_3_3, contacts_dict_3_3, user_dict_3_3, shortcuts_dict_3_3}`,`M(3)=user_dict_3_3`

### 0.3 保存链路(截断根因)
`SaveDictionaryTask(vvf).run()`:
```
nativeDuplicateDictionary(handle)          // CoW 复制
nativeCompact(handle, 500000*0.9=450000)   // 紧缩到 ≤450KB ← 12.2MB 在这被砍
vtz.b() → nativePersist(handle, "user_dict_3_3_tmp")  // 写临时文件
Java 层 rename: user_dict_3_3→_bak, _tmp→user_dict_3_3
```
**关键**:被 compact/persist 的是**内存 mutable 词典(仅学习增量,~2.7KB)**,而 12.2MB Rime 库是**另一条 enrolled 只读召回词典**。但两者落盘目标同为 `user_dict_3_3` → 小的覆盖大的。

### 0.4 触发时机
- IME `onDeactivate`(切输入法)→ `vvh.gc()` → `vvf.c(vts, wait=true)` 【实测 16:55 触发,12.2MB→2.7KB】
- 进程 GC / SCREEN_OFF 4h 周期(`vvg`,需进程存活)/ user_history 事件(`vvo`,需 phenotype flag)
- MIUI 灭屏 ~1.3s 后 SIGKILL GBoard 进程 → 内存态学习丢失(实测)

---

## 1. Hook 设计(双保险,全非混淆目标)

### 主方案 B:加载期双词典挂载(核心)
Hook `DataManagerImpl.nativeEnrollMutableDictFd(long dm, String key, int dataId, FileDescriptor fd, int off, int size, int flags)`:
- 当 `dataId == 3` 且原调用成功 → 追加
  `DataManagerImpl.nativeEnrollDataFile(dm, key, 3, "/data/user/0/com.google.android.inputmethod.latin/files/rime_dict_3_3")`
- 效果:Rime 12.2MB 作为**独立只读文件**常驻召回;`user_dict_3_3` 继续当学习库(保留自学习),两者同 dataId 合并解码。

### 保险 A:落盘期防覆盖
Hook `MutableDictionaryAccessorImpl.nativePersist(long handle, String path)`:
- 当 `path.contains("user_dict_3_3")`(含 `_tmp` 后缀)→ 取真实文件(去 `_tmp`)
- 若真实文件存在且 `> 1MB` → `param.setResult(true)` 跳过写入(保护大词库)
- **修正原计划 bug**:不能直接 `new File(path).exists()`(path 是未创建的 `_tmp`)

### 可选 C:防紧缩(双保险叠加时)
Hook `nativeCompact(long, int)`,把 size 上限抬到 64MB,防止内存态被砍。仅当主方案 B 的合并语义不成立时才需要。

---

## 2. 工程结构
```
lsposed_module/
  settings.gradle
  build.gradle                # root, AGP
  gradle.properties
  app/
    build.gradle              # minSdk31 targetSdk34, xposed api 82 compileOnly
    src/main/
      AndroidManifest.xml     # xposedmodule + xposedminversion + xposedscope
      java/com/rime/gboard/GBoardHook.java   # IXposedHookLoadPackage
tools/deploy_and_test.py   # 安装+推词库
```

### AndroidManifest meta-data
```xml
<meta-data android:name="xposedmodule" android:value="true"/>
<meta-data android:name="xposeddescription" android:value="GBoard Rime Native Dict Protector & Injector"/>
<meta-data android:name="xposedminversion" android:value="54"/>
<meta-data android:name="xposedscope">
  <list><item>com.google.android.inputmethod.latin</item></list>
</meta-data>
<meta-data android:name="xposedartifact" android:value="com.rime.gboard"/>
```

---

## 3. 部署步骤
1. `tools/build_and_deploy_hook.py`:
   - `gradle assembleDebug` → `app-debug.apk`
   - `adb install -r` 模块 APK
   - 推 Rime 词库:`adb push entr0pia_user_dict_3_3 → files/rime_dict_3_3`,`su` chown `<gboard_uid>:<gboard_gid>`、chmod 660、chcon `u:object_r:app_data_file:s0`
   - LSPosed 激活 scope(用 LSPosed API 或手动在 Manager 勾选 GBoard)
   - `am force-stop com.google.android.inputmethod.latin` 重启
2. 当前 `user_dict_3_3`(2.7KB 学习态)保留;Rime 12.2MB 放 `rime_dict_3_3`。

---

## 4. 验证计划
1. **召回**:GBoard 中文拼音下 `guangyu → 光·遇`(音节切分)、`zhangshina → 张施娜`、`zsn → 张施娜`(首字母)。
2. **抗落盘冲击**:切讯飞再切回 GBoard;灭屏 60s;`su ls -l files/user_dict_3_3` 与 `files/rime_dict_3_3`。
   - 判定:`rime_dict_3_3` 保持 12,202,512 B 不被清空;召回不掉。
3. **重启存活**:重启手机后再验 `guangyu → 光·遇` 即开即用。
4. **自学习保留**:提交一个新词,切 IME 后再输入,排序应上升(证明 user_dict 学习链路未破坏)。

---

## 5. 风险与回退
- **双 dataId 合并语义未实测**:若 `nativeEnrollDataFile` 与 `nativeEnrollMutableDictFd` 同 dataId 不合并而是覆盖 → 退化为「只保 Rime,丢学习」,仍达成主目标;再考虑方案 C 或独立 dataId。
- **beta 更新混淆**:只依赖非混淆 JNI 类,风险低;`vvf/vtz/vts` 未用作 hook 目标。
- **SELinux**:词库在 GBoard 自有 `files/` 下,`app_data_file` 域,读无碍。
- **回退**:卸载 LSPosed 模块 + force-stop,即回到当前 2.7KB 学习态;Rime 词库文件独立,不污染。
