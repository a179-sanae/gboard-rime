import frida
import sys
import subprocess
import time

JS_CODE = """
'use strict';

rpc.exports = {
  compile: function(tsvPath, outPath) {
    return new Promise(function(resolve) {
      Java.perform(function() {
        try {
          // 1. 获取活跃的 Pinyin Accessor
          const ActivityThread = Java.use('android.app.ActivityThread');
          const app = ActivityThread.currentApplication();
          let PinyinFactory;
          try {
            PinyinFactory = Java.use('ple');
          } catch (e1) {
            PinyinFactory = Java.use('defpackage.dxu');
          }
          const factory = PinyinFactory.f(app);
          const accessor = factory.r();
          
          let handle;
          try {
            const EngineFactory = Java.use('com.google.android.apps.inputmethod.libs.hmm.EngineFactory');
            let factoryHandle = factory.a.value;
            handle = EngineFactory.nativeCreateMutableDictionaryAccessor(factoryHandle, 'user_dictionary_accessor_for_ime', '', '');
          } catch(e) {
            // Fallback to active handle
            handle = accessor.a.value.a();
          }

          const Accessor = Java.use('com.google.android.apps.inputmethod.libs.hmm.MutableDictionaryAccessorImpl');
          const JString = Java.use('java.lang.String');
          const File = Java.use('java.io.File');
          const BufferedReader = Java.use('java.io.BufferedReader');
          const FileReader = Java.use('java.io.FileReader');

          // 2. 清空当前字典 (仅内存操作)
          Accessor.nativeNewEmptyDictionary(handle);

          // 3. 解析 TSV 并批量注入
          let count = 0;
          const reader = BufferedReader.$new(FileReader.$new(File.$new(tsvPath)));
          let line;
          while ((line = reader.readLine()) !== null) {
            let parts = line.split('\\t');
            if (parts.length >= 2) {
              let word = parts[0];
              let pinyins = parts[1].split(' ');
              
              let tokens = Java.array('java.lang.String', pinyins.map(function(s) { return JString.$new(s); }));
              let ids = Java.array('int', pinyins.map(function() { return 23; })); // 23 is token category for Chinese Pinyin
              
              let ok = Accessor.nativeInsertOrUpdate(handle, tokens, ids, JString.$new(word), 255, false, true);
              if (ok) count++;
            }
          }
          reader.close();

          // 4. 持久化到指定路径
          const ok = Accessor.nativePersist(handle, JString.$new(outPath));
          Accessor.nativeClose(handle);
          
          resolve({ok: ok, count: count});
        } catch(e) {
          resolve({ok: false, error: String(e)});
        }
      });
    });
  }
};
"""

def main():
    if len(sys.argv) < 3:
        print("Usage: compile_dict.py <tsv_path_on_device> <out_path_on_device>")
        return
        
    tsv_path = sys.argv[1]
    out_path = sys.argv[2]
    
    subprocess.run(["adb", "shell", "am", "start", "-n", "com.google.android.inputmethod.latin/com.google.android.libraries.inputmethod.launcher.LauncherActivity"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(2)
    
    pid_str = subprocess.check_output(["adb", "shell", "pidof", "com.google.android.inputmethod.latin"]).decode().strip()
    if not pid_str:
        print("GBoard not running!")
        return
    pid = int(pid_str.split()[0])
    
    dev = frida.get_usb_device()
    sess = dev.attach(pid)
    script = sess.create_script(JS_CODE)
    script.load()
    
    print(f"Compiling {tsv_path} to {out_path}...")
    res = script.exports_sync.compile(tsv_path, out_path)
    print("Result:", res)
    sess.detach()

if __name__ == '__main__':
    main()
