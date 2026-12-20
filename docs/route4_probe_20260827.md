# 路线 4 试探记录(2026-08-27)

## 结论:路线 4 在 GBoard 17.8.4 上**通了**
7 月"entr0pia 58k 失败"是 17.4.3-beta 版本问题,17.8.4 上原生层召回正常。

## 操作
1. `files/user_dict_3_3` 从 4936B(GBoard 自己写的 v1 家族小文件)刷成 entr0pia 12,202,512B
   - 源: `/data/adb/modules/gboard-dict-3/user_dict_3_3`(sha 6c8aa7a4... 与本地 research/ 副本一致)
   - 方法: `su 0 -c 'cp ...'` 单条命令(多行 -c 会被 KSU su 拆断!)+ chown/chmod/chcon
   - 备份: 本机 `data/user_dict_3_3.current`(4936B 原件)
2. GBoard 冷启动后文件未被覆盖,存活 >30 分钟

## 召回测试结果(AI Studio 读屏)
| 输入 | 期望 | 结果 | 层 |
|---|---|---|---|
| guangyu | 光·遇 | ✅ 第 5 位 | 原生 58k |
| gy | 光·遇 | ❌ 前 6 无(关于/工业/更有...) | 原生层简拼 |
| hamu | 哈姆 | ✅ 第 1 位 | shortcut(7月PD.db) |
| zhangshina | 张施娜 | ✅ 第 1 位 | shortcut(本次新导入) |
| zsn | 张施娜 | ✅ 第 4 位(这是你/张思娜/砸死你/张施娜) | shortcut 首字母 |
| hamuzhangshina | 哈姆张施娜 | ✅ 第 1 位 | shortcut 整串 |

## 关键观察
1. **shortcut 层显示特征**: 输入串按字母加空格显示(`z s n`、`h a m u z h a n g s h i n a`);全拼输入显示为正常分节(`zhang shi na`、`ha mu`)。这是 shortcut 层的已知表现,不影响召回。
2. **重建时机**: 推 `PersonalDictionary.db`(100,215→100,219 行)后,`shortcuts_dict_3_3` 在 GBoard 冷启动约 5 分钟后重建(6,927,824→6,928,976 B, +1152B)。不是立刻的。
3. **导入方法(已验证)**: 本机 sqlite 加行 → `adb push` → `su 0 -c cp` 单条 → chown/chmod/chcon → force-stop → 起 IME 会话。4 个新词全部召回。
4. **持久化风险**: 7 月曾出现 GBoard 学习 flush 把 user_dict_3_3 从 12.2MB 重写回 4936B(<24h)。需监控 mtime/size,必要时重刷。
5. **KSU su 坑**: `adb shell su 0 -c "多行脚本"` 会被拆成「第一行 root + 其余 shell」;必须单条命令或推脚本 `sh /data/local/tmp/x.sh`。
6. **opencli aistudio --image 修复**: utils.js:882 catch 正则加了 `fileChooserOpened|file chooser`,JS 注入兜底生效(备份 utils.js.bak-20260827-1505)。

## 环境
- 默认 IME: 已切 GBoard(com.google.android.inputmethod.latin),完事切回 iflytek
- 测试窗口: com.miui.notes 新笔记
- 截图+判读: `opencli aistudio ask ... --image <png>`

## 产物
- out/PD_stage0_probe.db(100,219 行,含 张施娜/zhangshina/zsn, 哈姆张施娜/hamuzhangshina/hmszn)
- out/screen_*.png 全部测试截图
- out/probe_route4.sh 刷词典脚本
