package com.rime.gboard;

import de.robv.android.xposed.IXposedHookLoadPackage;
import de.robv.android.xposed.XC_MethodHook;
import de.robv.android.xposed.XposedBridge;
import de.robv.android.xposed.XposedHelpers;
import de.robv.android.xposed.callbacks.XC_LoadPackage.LoadPackageParam;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileDescriptor;
import java.io.FileReader;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/**
 * GBoard Rime native pinyin dictionary hook.
 *
 * 1. 动态双词典挂载: DataManagerImpl.nativeEnrollMutableDictFd 挂载 rime_dict_3_3
 * 2. 实时词条注入: MutableDictionaryAccessorImpl 实例化时, 动态加载 custom_words.tsv 并通过 nativeAddCount/nativeInsertOrUpdate 注入
 * 3. 持久化保护: 防止 nativePersist 覆盖大的只读外挂库
 */
public class GBoardHook implements IXposedHookLoadPackage {
    private static final String TAG = "GBoardRime";
    private static final String TARGET = "com.google.android.inputmethod.latin";
    private static final String DM  = "com.google.android.apps.inputmethod.libs.hmm.DataManagerImpl";
    private static final String ACC = "com.google.android.apps.inputmethod.libs.hmm.MutableDictionaryAccessorImpl";
    private static final String RIME_PATH = "/data/user/0/" + TARGET + "/files/rime_dict_3_3";
    private static final String TSV_PATH = "/data/user/0/" + TARGET + "/files/custom_words.tsv";
    private static final long PROTECT_MIN_BYTES = 1024L * 1024L;

    private static class WordItem {
        String val;
        String[] tokens;
        WordItem(String val, String[] tokens) {
            this.val = val;
            this.tokens = tokens;
        }
    }

    private static List<WordItem> loadWords() {
        List<WordItem> list = new ArrayList<>();
        File tsv = new File(TSV_PATH);
        if (tsv.exists() && tsv.canRead()) {
            try (BufferedReader br = new BufferedReader(new FileReader(tsv))) {
                String line;
                while ((line = br.readLine()) != null) {
                    line = line.trim();
                    if (line.isEmpty() || line.startsWith("#")) continue;
                    String[] parts = line.split("\t");
                    if (parts.length >= 2) {
                        String word = parts[0].trim();
                        String[] pinyins = parts[1].trim().split("\\s+");
                        list.add(new WordItem(word, pinyins));
                    }
                }
                XposedBridge.log(TAG + ": loaded " + list.size() + " words from " + TSV_PATH);
            } catch (Throwable t) {
                XposedBridge.log(TAG + ": failed to read " + TSV_PATH + ": " + t);
            }
        }
        
        // 内置保底测试词
        if (list.isEmpty()) {
            list.add(new WordItem("哈姆张施娜", new String[]{"ha", "mu", "zhang", "shi", "na"}));
            list.add(new WordItem("量子速读狗", new String[]{"liang", "zi", "su", "du", "gou"}));
            list.add(new WordItem("伏羲极光鸟", new String[]{"fu", "xi", "ji", "guang", "niao"}));
            list.add(new WordItem("反引力雾凇", new String[]{"fan", "yin", "li", "wu", "song"}));
            list.add(new WordItem("魔婆万粹山", new String[]{"mo", "po", "wan", "cui", "shan"}));
            list.add(new WordItem("哈卑鄙", new String[]{"ha", "bei", "bi"}));
        }
        return list;
    }

    @Override
    public void handleLoadPackage(LoadPackageParam lpp) throws Throwable {
        if (!TARGET.equals(lpp.packageName)) {
            return;
        }
        XposedBridge.log(TAG + ": handleLoadPackage in " + lpp.processName);
        final ClassLoader cl = lpp.classLoader;

        hookDualDictInjection(cl);
        hookAccessorInsertion(cl);
        hookPersistProtection(cl);
    }

    // ===== 1. 加载期双词典挂载 =====
    private static void hookDualDictInjection(ClassLoader cl) {
        try {
            final Class<?> dm = XposedHelpers.findClass(DM, cl);
            XposedHelpers.findAndHookMethod(dm, "nativeEnrollMutableDictFd",
                    long.class, String.class, int.class,
                    FileDescriptor.class, int.class, int.class, int.class,
                    new XC_MethodHook() {
                        @Override
                        protected void afterHookedMethod(MethodHookParam param) throws Throwable {
                            try {
                                if (!Boolean.TRUE.equals(param.getResult())) return;
                                String key = (String) param.args[1];
                                int dataId = (int) param.args[2];
                                if (key == null || !key.contains("user_dict")) return;
                                
                                long handle = (long) param.args[0];
                                File rime = new File(RIME_PATH);
                                if (!rime.exists() || rime.length() < 1000) {
                                    XposedBridge.log(TAG + ": rime_dict_3_3 missing/small, skip injection");
                                    return;
                                }
                                Boolean ok = (Boolean) XposedHelpers.callStaticMethod(
                                        dm, "nativeEnrollDataFile", handle, "rime_dict_3_3", dataId, RIME_PATH);
                                XposedBridge.log(TAG + ": enrolled rime_dict_3_3 (" + rime.length()
                                        + "B) under dataId=" + dataId + " ok=" + ok);
                            } catch (Throwable t) {
                                XposedBridge.log(TAG + ": rime injection failed: " + t);
                            }
                        }
                    });
            XposedBridge.log(TAG + ": [1] hooked DataManagerImpl.nativeEnrollMutableDictFd");
        } catch (Throwable t) {
            XposedBridge.log(TAG + ": [1] hook failed: " + t);
        }
    }

    // ===== 2. 异步实时注入 TSV (仅一次) =====
    private static void hookAccessorInsertion(ClassLoader cl) {
        try {
            final Class<?> acc = XposedHelpers.findClass(ACC, cl);
            XposedHelpers.findAndHookConstructor(acc, long.class, new XC_MethodHook() {
                @Override
                protected void afterHookedMethod(final MethodHookParam param) throws Throwable {
                    final long handle = (long) param.args[0];
                    if (handle == 0) return;
                    
                    File tsv = new File(TSV_PATH);
                    if (!tsv.exists()) return;
                    
                    final File marker = new File(TSV_PATH + ".done");
                    if (marker.exists()) return; // Already injected
                    
                    XposedBridge.log(TAG + ": [2] Starting async TSV injection into handle=" + handle);
                    new Thread(new Runnable() {
                        @Override
                        public void run() {
                            try {
                                BufferedReader br = new BufferedReader(new FileReader(TSV_PATH));
                                String line;
                                int count = 0;
                                while ((line = br.readLine()) != null) {
                                    String[] parts = line.split("\t");
                                    if (parts.length >= 2) {
                                        String val = parts[0];
                                        String[] tokens = parts[1].split(" ");
                                        int[] langIds = new int[tokens.length];
                                        Arrays.fill(langIds, 23); // Chinese Pinyin token ID

                                        XposedHelpers.callStaticMethod(
                                                acc, "nativeInsertOrUpdate",
                                                handle, tokens, langIds, val, 255, false, true);
                                        count++;
                                    }
                                }
                                br.close();
                                marker.createNewFile(); // Mark as done
                                XposedBridge.log(TAG + ": [2] Successfully injected " + count + " words asynchronously!");
                                
                                // Request persist
                                XposedHelpers.callStaticMethod(acc, "nativePersist", handle, "user_dict_3_3");
                            } catch (Throwable t) {
                                XposedBridge.log(TAG + ": [2] async injection failed: " + t);
                            }
                        }
                    }).start();
                }
            });
            XposedBridge.log(TAG + ": [2] hooked MutableDictionaryAccessorImpl constructor for async injection");
        } catch (Throwable t) {
            XposedBridge.log(TAG + ": [2] hookAccessorInsertion failed: " + t);
        }
    }

    // ===== 3. 落盘期防覆盖 =====
    private static void hookPersistProtection(ClassLoader cl) {
        try {
            final Class<?> acc = XposedHelpers.findClass(ACC, cl);
            XposedHelpers.findAndHookMethod(acc, "nativePersist", long.class, String.class,
                    new XC_MethodHook() {
                        @Override
                        protected void beforeHookedMethod(MethodHookParam param) throws Throwable {
                            try {
                                String path = (String) param.args[1];
                                if (path == null || !path.contains("user_dict_3_3")) return;
                                File real = path.endsWith("_tmp")
                                        ? new File(path.substring(0, path.length() - 4))
                                        : new File(path);
                                if (real.exists() && real.length() > PROTECT_MIN_BYTES) {
                                    XposedBridge.log(TAG + ": [3] protect " + real.length() + "B "
                                            + real.getName() + " from being overwritten");
                                    param.setResult(true);
                                }
                            } catch (Throwable t) {
                                XposedBridge.log(TAG + ": [3] persist hook: " + t);
                            }
                        }
                    });
            XposedBridge.log(TAG + ": [3] hooked MutableDictionaryAccessorImpl.nativePersist");
        } catch (Throwable t) {
            XposedBridge.log(TAG + ": [3] hook failed: " + t);
        }
    }
}
