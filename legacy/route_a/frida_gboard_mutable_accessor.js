/* Frida probe for Gboard Chinese HMM mutable dictionaries. */
'use strict';

let lastAccessor = null;
let lastAccessorWhen = null;
let lastPersistPath = null;
let userHandle = null;
let shortcutsHandle = null;
let englishShortcutsHandle = null;
let userAccessor = null;
let shortcutsAccessor = null;
let shortcutsWriter = null;

function log(msg) {
  console.log('[gboard-mdict] ' + msg);
}

function shouldLogValue(value) {
  const s = String(value);
  return s.indexOf('哈卑鄙') >= 0 ||
    s.indexOf('我澡') >= 0 ||
    s.indexOf('踢狗') >= 0 ||
    s.indexOf('光') >= 0 ||
    s.indexOf('遇') >= 0;
}

function arrToString(a) {
  if (a === null || a === undefined) return 'null';
  try {
    const out = [];
    const n = a.length;
    for (let i = 0; i < n; i++) out.push(String(a[i]));
    return '[' + out.join(',') + ']';
  } catch (e) {
    return String(a);
  }
}

function jintArrayToString(a) {
  if (a === null || a === undefined) return 'null';
  try {
    const out = [];
    const n = a.length;
    for (let i = 0; i < n; i++) out.push(a[i]);
    return '[' + out.join(',') + ']';
  } catch (e) {
    return String(a);
  }
}

function saveAccessor(accessor, source) {
  if (accessor !== null && accessor !== undefined) {
    lastAccessor = Java.retain(accessor);
    lastAccessorWhen = source;
    try {
      log('captured accessor from ' + source + ' handle=' + getHandle(accessor));
    } catch (e) {
      log('captured accessor from ' + source + ' handle=? ' + e);
    }
  }
}

function getHandle(accessor) {
  try {
    const h = accessor.a.value.a();
    if (h !== undefined) return h;
  } catch (e1) {
    try {
      const h = accessor.a.value;
      if (h !== undefined) return h;
    } catch (e2) {
      return null;
    }
  }
  return null;
}

function makeStringArray(list) {
  const JString = Java.use('java.lang.String');
  return Java.array('java.lang.String', list.map(function (s) { return JString.$new(s); }));
}

function tokenListForMode(mode, word) {
  const m = String(mode || 'habeibi_letters');
  if (m === 'habeibi_initials') return ['h', 'b', 'b'];
  if (m === 'habeibi_syllables') return ['ha', 'bei', 'bi'];
  if (m === 'wizao_letters') return ['w', 'i', 'z', 'a', 'o'];
  if (m === 'wizao_initials') return ['w', 'z'];
  if (m === 'tigou_letters') return ['t', 'i', 'g', 'o', 'u'];
  if (m === 'tigou_initials') return ['t', 'g'];
  if (m.indexOf(',') >= 0) return m.split(',').filter(function (s) { return s.length > 0; });
  if (m.indexOf(' ') >= 0) return m.split(/\s+/).filter(function (s) { return s.length > 0; });
  if (m === 'letters' && word) return String(word).split('');
  return ['h', 'a', 'b', 'e', 'i', 'b', 'i'];
}

function getPinyinFactory() {
  const ActivityThread = Java.use('android.app.ActivityThread');
  const app = ActivityThread.currentApplication();
  if (app === null) throw new Error('currentApplication is null');
  let PinyinFactory;
  try {
    PinyinFactory = Java.use('ple');
  } catch (e1) {
    PinyinFactory = Java.use('defpackage.dxu');
  }
  return PinyinFactory.f(app);
}

function captureAccessorByIndex(index, source) {
  const factory = getPinyinFactory();
  const accessor = factory.Q(index);
  saveAccessor(accessor, source);
  if (index === 3 && accessor !== null && accessor !== undefined) userAccessor = Java.retain(accessor);
  if (index === 4 && accessor !== null && accessor !== undefined) shortcutsAccessor = Java.retain(accessor);
  const handle = getHandle(accessor);
  if (handle !== null && handle !== undefined) {
    if (index === 3) userHandle = handle;
    if (index === 4) shortcutsHandle = handle;
  }
  return { accessor: accessor, handle: handle };
}

function hookMethod(clazz, methodName, overloadArgs, cb) {
  try {
    const m = clazz[methodName].overload.apply(clazz[methodName], overloadArgs);
    m.implementation = cb(m);
    log('hooked ' + clazz.$className + '.' + methodName + '(' + overloadArgs.join(',') + ')');
  } catch (e) {
    log('hook failed ' + clazz.$className + '.' + methodName + ': ' + e);
  }
}

Java.perform(function () {
  log('script loaded');

  try {
    const EngineFactory = Java.use('com.google.android.apps.inputmethod.libs.hmm.EngineFactory');
    hookMethod(
      EngineFactory,
      'nativeCreateMutableDictionaryAccessor',
      ['long', 'java.lang.String', 'java.lang.String', 'java.lang.String'],
      function (orig) {
        return function (factory, engineId, userId, dataId) {
          const ret = orig.call(this, factory, engineId, userId, dataId);
          const engine = String(engineId);
          const data = String(dataId);
          if (engine === 'user_dictionary_accessor_for_ime') userHandle = ret;
          if (engine === 'zh_t_i0_pinyin_shortcuts_dictionary_accessor' || data === 'shortcuts_dict_3_3') shortcutsHandle = ret;
          if (engine === 'en_shortcut_dictionary_accessor' || data === 'shortcuts_dict_3_3_english') englishShortcutsHandle = ret;
          log('nativeCreateMutableDictionaryAccessor engineId=' + engineId +
            ' userId=' + userId + ' dataId=' + dataId + ' -> ' + ret);
          return ret;
        };
      }
    );
  } catch (e) {
    log('EngineFactory hook setup failed: ' + e);
  }

  try {
    const DataManager = Java.use('com.google.android.apps.inputmethod.libs.hmm.DataManagerImpl');
    hookMethod(
      DataManager,
      'nativeEnrollMutableDictFd',
      ['long', 'java.lang.String', 'int', 'java.io.FileDescriptor', 'int', 'int', 'int'],
      function (orig) {
        return function (dm, dataId, type, fd, off, len, flags) {
          const ret = orig.call(this, dm, dataId, type, fd, off, len, flags);
          log('nativeEnrollMutableDictFd dataId=' + dataId + ' type=' + type +
            ' len=' + len + ' flags=' + flags + ' -> ' + ret);
          return ret;
        };
      }
    );
  } catch (e) {
    log('DataManager hook setup failed: ' + e);
  }

  try {
    let Accessor;
    try {
      Accessor = Java.use('com.google.android.apps.inputmethod.libs.hmm.MutableDictionaryAccessorImpl');
    } catch (e1) {
      Accessor = Java.use('com.google.android.apps.inputmethod.libs.hmm.MutableDictionaryAccessorInterfaceImpl');
    }

    hookMethod(
      Accessor,
      'c',
      ['[Ljava.lang.String;', '[I', 'java.lang.String', 'boolean'],
      function (orig) {
        return function (tokens, ids, value, full) {
          saveAccessor(this, 'Accessor.c');
          const ret = orig.call(this, tokens, ids, value, full);
          log('Accessor.c tokens=' + arrToString(tokens) + ' ids=' + jintArrayToString(ids) +
            ' value=' + value + ' full=' + full + ' -> ' + ret);
          return ret;
        };
      }
    );

    hookMethod(
      Accessor,
      'nativeInsertOrUpdate',
      ['long', '[Ljava.lang.String;', '[I', 'java.lang.String', 'int', 'boolean', 'boolean'],
      function (orig) {
        return function (handle, tokens, ids, value, count, full, z2) {
          saveAccessor(this, 'nativeInsertOrUpdate-array');
          const ret = orig.call(this, handle, tokens, ids, value, count, full, z2);
          if (String(handle) === String(userHandle) ||
            String(handle) === String(shortcutsHandle) ||
            shouldLogValue(value)) {
            log('nativeInsertOrUpdate[] handle=' + handle + ' tokens=' + arrToString(tokens) +
              ' ids=' + jintArrayToString(ids) + ' value=' + value + ' count=' + count +
              ' full=' + full + ' z2=' + z2 + ' -> ' + ret);
          }
          return ret;
        };
      }
    );

    hookMethod(
      Accessor,
      'nativeInsertOrUpdate',
      ['long', 'java.lang.String', 'int', 'boolean'],
      function (orig) {
        return function (handle, value, count, full) {
          saveAccessor(this, 'nativeInsertOrUpdate-string');
          const ret = orig.call(this, handle, value, count, full);
          if (String(handle) === String(userHandle) || shouldLogValue(value)) {
            log('nativeInsertOrUpdate string handle=' + handle + ' value=' + value +
              ' count=' + count + ' full=' + full + ' -> ' + ret);
          }
          return ret;
        };
      }
    );

    hookMethod(
      Accessor,
      'nativePersist',
      ['long', 'java.lang.String'],
      function (orig) {
        return function (handle, path) {
          saveAccessor(this, 'nativePersist');
          lastPersistPath = String(path);
          const ret = orig.call(this, handle, path);
          log('nativePersist handle=' + handle + ' path=' + path + ' -> ' + ret);
          return ret;
        };
      }
    );

    hookMethod(
      Accessor,
      'nativeGetDictionarySize',
      ['long'],
      function (orig) {
        return function (handle) {
          const ret = orig.call(this, handle);
          log('nativeGetDictionarySize handle=' + handle + ' -> ' + ret);
          return ret;
        };
      }
    );
  } catch (e) {
    log('Accessor hook setup failed: ' + e);
  }

  try {
    let PinyinFactory;
    try {
      PinyinFactory = Java.use('ple');
    } catch (e1) {
      PinyinFactory = Java.use('defpackage.dxu');
    }
    hookMethod(PinyinFactory, 'r', [], function (orig) {
      return function () {
        const ret = orig.call(this);
        saveAccessor(ret, 'pinyinFactory.r');
        return ret;
      };
    });
  } catch (e) {
    log('pinyin factory hook setup failed: ' + e);
  }
});

rpc.exports = {
  status: function () {
    return {
      hasAccessor: lastAccessor !== null,
      source: lastAccessorWhen,
      lastPersistPath: lastPersistPath,
      userHandle: userHandle === null ? null : String(userHandle),
      shortcutsHandle: shortcutsHandle === null ? null : String(shortcutsHandle),
      englishShortcutsHandle: englishShortcutsHandle === null ? null : String(englishShortcutsHandle),
      hasUserAccessor: userAccessor !== null,
      hasShortcutsAccessor: shortcutsAccessor !== null,
      hasShortcutsWriter: shortcutsWriter !== null
    };
  },
  injecthabeibi: function () {
    return new Promise(function (resolve) {
      Java.perform(function () {
        if (lastAccessor === null) {
          resolve({ ok: false, error: 'no accessor captured yet' });
          return;
        }
        try {
          const JString = Java.use('java.lang.String');
          const tokens = Java.array('java.lang.String', [
            JString.$new('ha'),
            JString.$new('bei'),
            JString.$new('bi')
          ]);
          const ids = Java.array('int', [0, 0, 0]);
          const ok = lastAccessor.c(tokens, ids, JString.$new('哈卑鄙'), true);
          resolve({ ok: !!ok, source: lastAccessorWhen });
        } catch (e) {
          resolve({ ok: false, error: String(e), source: lastAccessorWhen });
        }
      });
    });
  },
  insertuserhabeibi26: function (mode) {
    return new Promise(function (resolve) {
      Java.perform(function () {
        if (userHandle === null) {
          resolve({ ok: false, error: 'no user handle captured' });
          return;
        }
        try {
          const Accessor = Java.use('com.google.android.apps.inputmethod.libs.hmm.MutableDictionaryAccessorImpl');
          const JString = Java.use('java.lang.String');
          let tokenList;
          if (mode === 'letters') {
            tokenList = ['h', 'a', 'b', 'e', 'i', 'b', 'i'];
          } else {
            tokenList = ['ha', 'bei', 'bi'];
          }
          const tokens = Java.array('java.lang.String', tokenList.map(function (s) { return JString.$new(s); }));
          const ids = Java.array('int', tokenList.map(function () { return 26; }));
          const ok = Accessor.nativeInsertOrUpdate(userHandle, tokens, ids, JString.$new('哈卑鄙'), 255, false, true);
          resolve({ ok: !!ok, mode: mode || 'syllables', userHandle: String(userHandle), tokens: tokenList });
        } catch (e) {
          resolve({ ok: false, error: String(e), mode: mode || 'syllables', userHandle: String(userHandle) });
        }
      });
    });
  },
  capturepinyin: function () {
    return new Promise(function (resolve) {
      Java.perform(function () {
        try {
          const factory = getPinyinFactory();
          const accessor = factory.r();
          saveAccessor(accessor, 'rpc.capturepinyin');
          if (accessor !== null && accessor !== undefined) userAccessor = Java.retain(accessor);
          const h = getHandle(accessor);
          if (h !== null && h !== undefined) userHandle = h;
          resolve({ ok: accessor !== null, source: lastAccessorWhen, handle: userHandle });
        } catch (e) {
          resolve({ ok: false, error: String(e) });
        }
      });
    });
  },
  captureshortcuts: function () {
    return new Promise(function (resolve) {
      Java.perform(function () {
        try {
          const captured = captureAccessorByIndex(4, 'rpc.captureshortcuts.Q4');
          if (captured.accessor === null || captured.accessor === undefined) {
            const factory = getPinyinFactory();
            const accessor = factory.P('zh_t_i0_pinyin_shortcuts_dictionary_accessor', 'shortcuts_dict_3_3');
            saveAccessor(accessor, 'rpc.captureshortcuts.P');
            if (accessor !== null && accessor !== undefined) shortcutsAccessor = Java.retain(accessor);
            const h = getHandle(accessor);
            if (h !== null && h !== undefined) shortcutsHandle = h;
            resolve({ ok: accessor !== null, source: lastAccessorWhen, handle: shortcutsHandle, fallback: 'P' });
            return;
          }
          resolve({ ok: true, source: lastAccessorWhen, handle: shortcutsHandle, fallback: null });
        } catch (e) {
          resolve({ ok: false, error: String(e) });
        }
      });
    });
  },
  addshortcutcounttests: function () {
    return new Promise(function (resolve) {
      Java.perform(function () {
        if (shortcutsAccessor === null) {
          resolve({ ok: false, error: 'no shortcuts accessor captured' });
          return;
        }
        try {
          const JString = Java.use('java.lang.String');
          const tests = [
            ['哈卑鄙', 'habeibi_letters', false],
            ['哈卑鄙', 'habeibi_initials', false],
            ['哈卑鄙', 'habeibi_syllables', true],
            ['我澡', 'wizao_letters', false],
            ['我澡', 'wizao_initials', false],
            ['踢狗', 'tigou_letters', false],
            ['踢狗', 'tigou_initials', false]
          ];
          const results = [];
          for (let i = 0; i < tests.length; i++) {
            const word = tests[i][0];
            const mode = tests[i][1];
            const full = tests[i][2];
            const tokenList = tokenListForMode(mode, word);
            const tokens = makeStringArray(tokenList);
            const ids = Java.array('int', tokenList.map(function () { return 26; }));
            const ok = shortcutsAccessor.c(tokens, ids, JString.$new(word), full);
            results.push({ ok: !!ok, word: word, mode: mode, full: full, tokens: tokenList });
          }
          resolve({ ok: results.some(function (r) { return r.ok; }), results: results });
        } catch (e) {
          resolve({ ok: false, error: String(e) });
        }
      });
    });
  },
  mihshortcuttests: function () {
    return new Promise(function (resolve) {
      Java.perform(function () {
        try {
          const factory = getPinyinFactory();
          const MigImpl = Java.use('jal');
          const Writer = Java.use('mih');
          const JString = Java.use('java.lang.String');
          const Integer = Java.use('java.lang.Integer');
          shortcutsWriter = Java.retain(Writer.$new(factory, MigImpl.$new()));
          shortcutsWriter.g();
          const tests = [
            ['哈卑鄙', 'habeibi'],
            ['哈卑鄙', 'hbb'],
            ['我澡', 'wizao'],
            ['我澡', 'wz'],
            ['踢狗', 'tigou'],
            ['踢狗', 'tg']
          ];
          const results = [];
          for (let i = 0; i < tests.length; i++) {
            const word = tests[i][0];
            const shortcut = tests[i][1];
            const row = Java.array('java.lang.Object', [
              JString.$new(word),
              Integer.valueOf(255),
              JString.$new('zh'),
              JString.$new(shortcut)
            ]);
            shortcutsWriter.d(row);
            results.push({ word: word, shortcut: shortcut });
          }
          resolve({ ok: true, inserted: results });
        } catch (e) {
          resolve({ ok: false, error: String(e) });
        }
      });
    });
  },
  mihshortcuttestsandpersist: function () {
    return new Promise(function (resolve) {
      Java.perform(function () {
        try {
          const inserted = [];
          const factory = getPinyinFactory();
          const MigImpl = Java.use('jal');
          const Writer = Java.use('mih');
          const JString = Java.use('java.lang.String');
          const Integer = Java.use('java.lang.Integer');
          shortcutsWriter = Java.retain(Writer.$new(factory, MigImpl.$new()));
          shortcutsWriter.g();
          const tests = [
            ['哈卑鄙', 'habeibi'],
            ['哈卑鄙', 'hbb'],
            ['我澡', 'wizao'],
            ['我澡', 'wz'],
            ['踢狗', 'tigou'],
            ['踢狗', 'tg']
          ];
          for (let i = 0; i < tests.length; i++) {
            const word = tests[i][0];
            const shortcut = tests[i][1];
            const row = Java.array('java.lang.Object', [
              JString.$new(word),
              Integer.valueOf(255),
              JString.$new('zh'),
              JString.$new(shortcut)
            ]);
            shortcutsWriter.d(row);
            inserted.push({ word: word, shortcut: shortcut });
          }
          shortcutsWriter.c();
          resolve({ ok: true, persisted: true, inserted: inserted });
        } catch (e) {
          resolve({ ok: false, error: String(e) });
        }
      });
    });
  },
  insertshortcutword: function (word, mode) {
    return new Promise(function (resolve) {
      Java.perform(function () {
        if (shortcutsHandle === null) {
          resolve({ ok: false, error: 'no shortcuts handle captured' });
          return;
        }
        try {
          const Accessor = Java.use('com.google.android.apps.inputmethod.libs.hmm.MutableDictionaryAccessorImpl');
          const JString = Java.use('java.lang.String');
          const tokenList = tokenListForMode(mode, word);
          const tokens = makeStringArray(tokenList);
          const ids = Java.array('int', tokenList.map(function () { return 26; }));
          const ok = Accessor.nativeInsertOrUpdate(shortcutsHandle, tokens, ids, JString.$new(String(word)), 255, false, true);
          resolve({ ok: !!ok, word: String(word), mode: mode || 'habeibi_letters', shortcutsHandle: String(shortcutsHandle), tokens: tokenList });
        } catch (e) {
          resolve({ ok: false, error: String(e), word: String(word), mode: String(mode), shortcutsHandle: String(shortcutsHandle) });
        }
      });
    });
  },
  insertshortcuttests: function () {
    return new Promise(function (resolve) {
      Java.perform(function () {
        if (shortcutsHandle === null) {
          resolve({ ok: false, error: 'no shortcuts handle captured' });
          return;
        }
        try {
          const Accessor = Java.use('com.google.android.apps.inputmethod.libs.hmm.MutableDictionaryAccessorImpl');
          const JString = Java.use('java.lang.String');
          const tests = [
            ['哈卑鄙', 'habeibi_letters'],
            ['哈卑鄙', 'habeibi_initials'],
            ['我澡', 'wizao_letters'],
            ['我澡', 'wizao_initials'],
            ['踢狗', 'tigou_letters'],
            ['踢狗', 'tigou_initials']
          ];
          const results = [];
          for (let i = 0; i < tests.length; i++) {
            const word = tests[i][0];
            const mode = tests[i][1];
            const tokenList = tokenListForMode(mode, word);
            const tokens = makeStringArray(tokenList);
            const ids = Java.array('int', tokenList.map(function () { return 26; }));
            const ok = Accessor.nativeInsertOrUpdate(shortcutsHandle, tokens, ids, JString.$new(word), 255, false, true);
            results.push({ ok: !!ok, word: word, mode: mode, tokens: tokenList });
          }
          resolve({ ok: results.every(function (r) { return r.ok; }), shortcutsHandle: String(shortcutsHandle), results: results });
        } catch (e) {
          resolve({ ok: false, error: String(e), shortcutsHandle: String(shortcutsHandle) });
        }
      });
    });
  },
  persisttmp: function () {
    return new Promise(function (resolve) {
      Java.perform(function () {
        if (lastAccessor === null) {
          resolve({ ok: false, error: 'no accessor captured yet' });
          return;
        }
        try {
          const ActivityThread = Java.use('android.app.ActivityThread');
          const app = ActivityThread.currentApplication();
          const filesDir = app.getFilesDir().getAbsolutePath().toString();
          const path = filesDir + '/user_dict_3_3_tmp';
          const ok = lastAccessor.nativePersist(getHandle(lastAccessor), path);
          lastPersistPath = path;
          resolve({ ok: !!ok, path: path, source: lastAccessorWhen });
        } catch (e) {
          resolve({ ok: false, error: String(e), source: lastAccessorWhen });
        }
      });
    });
  }
};
