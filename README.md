# gboard-rime

给 Android 端 GBoard 拼音输入法外挂自定义大词库的 LSPosed 实验模块。

当前状态：可在 Root + LSPosed 设备上编译安装并运行，但仍属于命令行折腾阶段的原型，没有图形界面，也没有独立的离线词库编译器。

## 为什么要做这个

把 Rime（比如雾凇拼音）这类几万条规模的中文词库导入 GBoard，常见有两种做法，各有一个硬伤：

1. **走 GBoard 自带个人字典**：底层走的是快捷短语通道，输入时预编辑区会变成逐字母空格（例如 `h a m u z h a n g s h i n a`），而且不支持正常拼音简拼和模糊音。
2. **直接覆盖 GBoard 内部用户词典文件**：能走原生拼音解码，但切换输入法或后台触发保存时，GBoard 会把内存里几 KB 的学习增量写回磁盘，把十几 MB 的大词库直接覆盖清空。

这个模块针对第二个问题做了运行时拦截，让外部大词库走 GBoard 原生拼音解码层，同时防止后台覆盖。

## 模块实际做了什么

核心实现在 `lsposed_module/java/com/rime/gboard/GBoardHook.java`，只钩住三个未混淆的原生接口：

1. **双词典挂载**：GBoard 加载自身用户词典成功后，顺手把同目录下的 `rime_dict_3_3` 作为只读词典追加挂到同一拼音通道，原生自学习库继续保留。
2. **落盘保护**：GBoard 准备写回 `user_dict_3_3` 时，如果磁盘上已有超过 1 MB 的词库文件，就跳过写入，避免被几 KB 的空库覆写。
3. **一次性词表注流**：如果 GBoard 目录里放了 `custom_words.tsv`（每行 `词条<Tab>空格分隔拼音`），模块会起一个后台线程把词条批量写入词典，并生成 `custom_words.tsv.done` 避免重复导入。

## 环境要求

- 已 Root 的 Android 12+ 设备（minSdk 31），已安装并启用 LSPosed
- 目标应用：GBoard 简体中文拼音（实测基于 17.8.4）
- 本地编译环境：Python 3.10+、JDK 17+、Android SDK（含 build-tools 和 android-34 平台包）

## 编译与安装

### 1. 编译模块 APK

脚本会自动从 `ANDROID_HOME` / `ANDROID_SDK_ROOT` 和 `JAVA_HOME` 找工具链，首次运行若没有密钥会自动生成本地调试密钥 `lsposed_module/rime-hook.keystore`（已加入 `.gitignore`）：

```powershell
python lsposed_module/build_module.py
```

如果环境变量没配好，可以手动指定路径：

```powershell
python lsposed_module/build_module.py --sdk <Android_SDK路径> --jdk <JDK路径>
```

产物输出到 `lsposed_module/out/gboard-rime-hook.apk`。

### 2. 安装模块并推送词库

连接手机并开启 USB 调试后运行：

```powershell
# 同时安装模块 APK 和预编译好的二进制词库
python tools/deploy_and_test.py --dict <你的词库文件路径>

# 额外推送自定义 TSV 词表（可选）
python tools/deploy_and_test.py --dict <你的词库文件路径> --tsv <custom_words.tsv路径>

# 只安装 APK，不推词库
python tools/deploy_and_test.py --no-dict
```

脚本会自动查询手机上 GBoard 数据目录的真实属主并设好权限。

### 3. 手动启用模块

打开手机上的 **LSPosed Manager**：

1. 进入「模块」，启用 **GBoard Rime Hook**。
2. 在作用域里勾选 **GBoard**（`com.google.android.inputmethod.latin`）。
3. 强行停止 GBoard 后重新调出键盘：

```powershell
adb shell am force-stop com.google.android.inputmethod.latin
```

## 已知限制

- **没有离线词库编译器**：本项目不包含把 Rime YAML/TSV 直接编成 GBoard 二进制格式（`rime_dict_3_3`）的独立工具。你目前需要现成的二进制词库文件，或者使用 `tools/compile_dict_frida_v2.py` 借手机上运行中的 GBoard 进程生成（该脚本依赖特定版本的混淆类名，换版本可能失效）。
- **TSV 异步注流未区分词典实例**：模块在词典访问器构造时触发导入，尚未按中文拼音实例做严格过滤，后续重构时需要补上。
- **尚未跨版本回归**：只在 GBoard 17.8.4 上做过验证，其他版本如果改了原生签名可能失效。

## 目录结构

| 路径 | 说明 |
| --- | --- |
| `lsposed_module/` | LSPosed 模块源码、清单、依赖库和打包脚本 |
| `tools/` | ADB 部署脚本、Frida 在线编词库脚本、词典结构解析脚本 |
| `docs/` | 逆向记录和早期设计方案（`PLAN.md`、`PLAN_lsposed.md`、实测记录） |
| `research/` | 词典结构参考源码，以及本地词库样本（大文件已忽略，不入库） |
| `legacy/` | 早期改写个人字典数据库的路线 A 方案与旧同步脚本，留作参考 |
