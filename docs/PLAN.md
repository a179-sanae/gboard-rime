# Rime 词库导入 GBoard 计划

日期: 2026-08-27
设备: <device_serial> (Xiaomi 13 / Android 14, KernelSU root)
目标: 把 PC 本地 Rime 词库导入手机端 GBoard 简体中文(拼音)

## 1. 现状证据

### 1.1 手机端
- GBoard `com.google.android.inputmethod.latin` v17.8.4.939743344-beta-arm64-v8a (versionCode 175894550)
- **当前默认 IME 是 iflytek,不是 GBoard** —— 测试前必须切到 GBoard 中文拼音
- KernelSU root 可用(`su -c id` → uid=0, u:r:ksu:s0)
- 当前已装的 KSU 模块(与 GBoard 相关):
  - `rime_gboard_bridge_route_a` —— 7 月自建的 Route A 模块,已生效:手机 `PersonalDictionary.db` 现有 **100,215 条**(zh-CN 100,213 + 空 locale 2),内容与 `Chillspace/.../rime_gboard_bridge/out/build-v20260706-115856` 一致(哈基米/hjm、啊/a 等)
  - `gboard-dict-3` —— entr0pia 模块,替换 `files/user_dict_3_3`(58k 词,`光·遇` 测试词)
- 手机数据目录实测:
  - `files/shortcuts_dict_3_3` 6,927,824 B(mtime 2026-07-06,Route A 重建后)
  - `files/user_dict_3_3` 4,936 B + `user_dict_3_3.bak`(6,248 B,root 所有,7-05 实验残留)
  - `databases/PersonalDictionary.db` 2,916,352 B(712 页,拷贝需 force-stop 否则截断损坏)
- APK 内静态中文词库: `res/iZX.dict` 6,190,716 B,魔数 `FD 37 7A 58`(GBoard 编译词库格式,非文本)

### 1.2 PC Rime 词库(AppData/Roaming/Rime,Weasel 用户目录)
| 来源 | 规模 | 说明 |
|---|---|---|
| `custom_phrase.txt` | 45 条 | 个人自定义短语(词/编码/权重),最高优先级 |
| `rime_ice.userdb` | LevelDB,1.7MB | 已学会的词+频率,需 plyvel 或 Weasel 导出 |
| `cn_dicts/base.dict.yaml` | 536,030 | rime-ice 基础词库 |
| `cn_dicts/ext.dict.yaml` | 332,985 | 扩展 |
| `cn_dicts/tencent.dict.yaml` | 982,121 | 腾讯词向量 |
| `cn_dicts/41448.dict.yaml` | 45,904 | 国标词 |
| `cn_dicts/8105.dict.yaml` | 8,535 | 8105 规范 |
合计约 190 万词 —— 全量直灌不现实(旧实验: 1.86M 词 → 最多 3.72M shortcut 行,会拖垮 GBoard)。

### 1.3 旧工作(原 Chillspace/.../tools/rime_gboard_bridge,2026-08-27 已并入本目录 `rime_gboard_bridge/`)
2026-07-05/06 完整实验,结论:
- ✅ **已验证通路**: provider `user_dict.db`(表 `words(_id,word,frequency,locale,appid,shortcut)`,appid=10389)→ GBoard `ShortcutsDataManager`(obf `ydx`)→ Mozc `importUserDictionary("__auto_imported_android_shortcuts_dictionary", text)`,12 个 stage0 词约 5 分钟后出现在候选中
- ❌ `user_dict_3_3` 学习通路: add-count 接受但召回弱,不可靠
- ❌ 重复行≠加权(Mozc 去重); frequency 列在 raw provider 通路被忽略
- ❌ 空格分音节 shortcut(`ti gou`)会被过滤;紧凑全拼和 `ti'gou` 生效
- ⚠️ `mih` writer persist 是整体覆盖,不是追加
- ⚠️ root shell 直写 app 数据会被 SELinux 拒;Frida 进程内写可行(frider-server 16.5.9 在 `out/frida/`)
- 工具: `build_route_a_module.py`(Rime→PersonalDictionary.db→KSU zip)、`build_provider_userdict_db.py`、frida 脚本若干

### 1.4 官方导入格式(本次新证据,来自已装 17.8.4 反编译源码)
反编译: `extract/--no-res/`(jadx,86 errors)
- `defpackage/anor.java` = `PersonalDictionaryImporter`:
  - 接受 MIME `application/zip`(zip 内任意条目按字典文本解析)或 `text/plain`(纯文本直接导入!)
  - 第 1 行: `# Gboard Dictionary version:2`
  - 第 2 行: `# Gboard Dictionary format:shortcut,word,language_tag` 或 `...,pos_tag`(必须精确匹配,否则 error 5)
  - 数据行: tab 分隔 `shortcut\tword\tlanguage_tag[\tpos_tag]`;无 tab 的行跳过;空 word 跳过
  - **注意: legacy 无版本头文件默认 locale 是 ja-JP,中文必须用 version:2**
- `defpackage/anog.java` = 导出器,确认导出行格式 `shortcut\tword\tlocale\tpos_tag\n`,头部即上述两行
- `defpackage/annz.java` = DB helper v2: `entry(_id,word,shortcut,locale)` + `ja_ext(_id,pos_tag)` 表
- `defpackage/adcb.java` 等: 数据 id 常量 `*_contacts_dict_3_3 / *_user_dict_3_3 / *_shortcut_dict_3_3`(zh_tw 注音版;拼音版在 ple 等价类)

## 2. 路线选择

| 路线 | 机制 | 优点 | 缺点 | 结论 |
|---|---|---|---|---|
| A 官方 zip 导入 | 生成 `dictionary.txt`(v2 格式)→ GBoard 设置→个人字典→导入 | 官方通路、无需 root/Frida、可纯文本导入、格式已 100% 确认 | 无频率权重、大词库需控制规模、重复导入同文件可能需重启 | **主路线(推荐)** |
| B provider+Frida 触发 | 写 `user_dict.db` appid=10389 + Frida 触发 import | 7 月已验证 | 需要 Frida、同样无权重 | A 的后备/自动化触发器 |
| C 替换 `user_dict_3_3` | 魔改 Mozc 用户词典二进制 | 原生拼音体验(简拼/双拼) | 格式不透明、整体替换、已有 gboard-dict-3 在位 | 保留(gboard-dict-3 已提供 58k) |
| D 巨量自定义短语模块 | wuhgit 式 1.5M 条 | 覆盖广 | 重建 CPU 高、体验像短语表 | 不采用 |

推荐: **路线 A 为主**,保留 C(gboard-dict-3 已在装)补原生拼音;B 作为 A 导入失败时的触发通路。

## 3. 执行步骤(分阶段)

### Stage -1 —— 前置检查:gboard-dict-3 原生层召回(先做,2 分钟)
1. 切 GBoard 中文拼音,输入 `guangyu` / `guang'yu`,看 `光·遇` 是否出现、排第几
2. 7 月记录 entr0pia 58k 在 17.4.3-beta 上召回失败(issue: 删旧文件重装后才有);现在 GBoard 已升 17.8.4,需重新验证
3. 判断: 若原生层召回正常 → 常用词覆盖已有底,Stage 2 base 精选可以保守(30k 起步);若仍不召回 → 原生层失效,Stage 2 要更激进且考虑重刷 gboard-dict-3 模块(删旧 user_dict_3_3 再装)
4. 记录结果到 `notes/`

### Stage 0 —— 冒烟包(20-50 条)
1. 生成 `dictionary.txt`:
   - 来源: `custom_phrase.txt`(45 条,词/编码/权重全带)+ 3-5 个 sentinel 词(如 `猫标/maobiao`、`miao'biao`)
   - shortcut 规则: 紧凑全拼 + 首字母缩写两条(例: `国家电网→guojiadianwang` + `gjdw`);过滤中英混排词(旧经验)
   - locale 固定 `zh-CN`;pos_tag 留空
   - 头部两行严格按 1.4 格式
2. 打成 zip(条目名 `dictionary.txt`)存 `out/stage0/PersonalDictionary.zip`;同时保留纯文本版验证 text/plain 通路
3. 安装前备份: `PersonalDictionary.db`(+wal/shm)、`shortcuts_dict_3_3`、`user_dict_3_3`(force-stop 后拷)
4. 手机: 切 GBoard 中文拼音 IME → 设置→字典→个人字典→简体中文→导入 zip
5. 验证(通过标准):
   - `PersonalDictionary.db` 行数 +N;`shortcuts_dict_3_3` mtime/大小变化
   - 输入 `maobiao` 出 `猫标`;`hjm` 出 `哈基米`;个人字典设置页不崩
   - GBoard CPU 重建后回落
6. 失败时回滚: 恢复备份的 db + 词典文件,删 wal/shm,force-stop

### Stage 1 —— 个人词库包(custom_phrase + userdb)
1. 读 `rime_ice.userdb`: 装 `plyvel` 或 Weasel 内导出 userdb.txt,取词+权重
2. 合并: custom_phrase(权重最高)+ userdb 高频词,去重(按 word+shortcut+locale),生成 Stage 0 同款 `dictionary.txt`
3. 规模目标: ≤ 5k 行(个人词量级);先小后大
4. 导入 + 同 Stage 0 验证

### Stage 2 —— 精选基础词包(可选,视效果)
1. 从 `base.dict.yaml`(536k)按权重取 top 30k-60k(排除已有 10 万 Route A 行覆盖的)
2. 生成 ≤ 120k shortcut 行,导入后观察: GBoard 启动、设置页、重建 CPU
3. 若候选质量/CPU 异常,退回 Stage 1

### 收尾
- 把最终 `dictionary.txt` + 构建脚本 + 备份归档到本目录 `out/`
- 决定是否卸载 `rime_gboard_bridge_route_a` 模块(与官方导入会合并/覆盖同一张 entry 表,需先定策略: 保留=共存,卸载=只留官方导入的)
- 更新 `notes/` 实验记录

## 4. 风险与假设
- 假设 GBoard 设置页"导入"对 `text/plain` 也开放(源码支持;若 UI 只给 zip 就用 zip)
- 权重/排序: 官方通路无 frequency 列,排序只能靠规模控制 + shortcut 精确度(旧实验: 小高优包排序更好)
- 重复导入同一 zip 可能需重启 GBoard(NatoBoram 报告)
- `PersonalDictionary.db` 拷贝必须 force-stop 后做(已踩坑: 边写边拷 → 713.97 页损坏)
- userdb 是 LevelDB,需 plyvel(未装)或 Weasel 导出
- 当前 IME 是 iflytek,验证前需切 GBoard;验证后是否切回由用户定
- 拼音分节: GBoard 对生僻全拼串会退化成逐字母分节,稀有词建议同时给紧凑全拼+首字母两种 shortcut

## 5. 目录约定(本目录)
```
gboard-rime/
  apk/      base.apk, split_brella_feature_split.apk (17.8.4)
  extract/  jadx 反编译源码 (--no-res/) + iZX.dict 样本
  data/     PD.db(手机 PersonalDictionary.db 快照, 100215 条)
  out/      各 stage 的 dictionary.txt / zip / 备份
  notes/    实验记录
  tools/    rime-android-adb-bridge.ps1(手机 Rime 同步,原 Chillspace tools/)
  rime_gboard_bridge/   7 月旧项目(原 Chillspace 下,8-27 并入): 构建脚本、frida 脚本、文档、out/ 全部产物
  PLAN.md   本文件
```

## 6. 已确认决定(2026-08-27 用户拍板)
1. **词库范围**: 个人词 + base 精选 —— custom_phrase(45)+ userdb 学会的词 + base.dict.yaml 按权重 top 30k-60k
2. **旧模块**: `rime_gboard_bridge_route_a`(10 万条)**先保留**,导入验证通过后再决定是否卸载
3. **默认 IME**: 验证阶段切 GBoard 中文拼音,验证完切回 iflytek
