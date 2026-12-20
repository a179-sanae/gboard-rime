/* Frida probe for Gboard's Mozc shortcuts importer. */
'use strict';

let lastImportId = null;
let lastImportBytes = 0;
let lastRows = 0;
let lastError = null;

function log(msg) {
  console.log('[gboard-shortcuts-importer] ' + msg);
}

function isInterestingWord(word) {
  const s = String(word);
  return s.indexOf('哈卑鄙') >= 0 ||
    s.indexOf('国家电网') >= 0 ||
    s.indexOf('光') >= 0 ||
    s.indexOf('我澡') >= 0 ||
    s.indexOf('踢狗') >= 0 ||
    s.indexOf('猫标') >= 0 ||
    s.indexOf('哈气儿') >= 0 ||
    s.indexOf('顺飞') >= 0;
}

function useAny(names) {
  let last = null;
  for (let i = 0; i < names.length; i++) {
    try {
      return Java.use(names[i]);
    } catch (e) {
      last = e;
    }
  }
  throw last;
}

function currentApp() {
  const ActivityThread = Java.use('android.app.ActivityThread');
  const app = ActivityThread.currentApplication();
  if (app === null) throw new Error('currentApplication is null');
  return app;
}

function getLogk() {
  const Loga = useAny(['oga', 'Loga']);
  const Logk = useAny(['ogk', 'Logk']);
  let singleton = null;
  try {
    singleton = Logk.b.value;
  } catch (e) {
    singleton = null;
  }
  if (singleton !== null && singleton !== undefined) return Java.cast(singleton, Logk);
  return Java.cast(Loga.$new(currentApp()).ht(), Logk);
}

function makeRow(word, shortcut, locale, pos) {
  const JString = Java.use('java.lang.String');
  const Integer = Java.use('java.lang.Integer');
  return Java.array('java.lang.Object', [
    JString.$new(word),
    Integer.valueOf(255),
    JString.$new(locale || 'zh_CN'),
    JString.$new(shortcut),
    JString.$new(pos || '')
  ]);
}

function hookMethod(clazz, methodName, overloadArgs, cb) {
  try {
    const m = clazz[methodName].overload.apply(clazz[methodName], overloadArgs);
    m.implementation = cb(m);
    log('hooked ' + clazz.$className + '.' + methodName);
  } catch (e) {
    log('hook failed ' + clazz.$className + '.' + methodName + ': ' + e);
  }
}

Java.perform(function () {
  log('script loaded');

  try {
    const Logk = useAny(['ogk', 'Logk']);
    hookMethod(Logk, 'd', ['[Ljava.lang.Object;'], function (orig) {
      return function (row) {
        lastRows += 1;
        let word = '?';
        let shortcut = '?';
        let locale = '?';
        try {
          word = String(row[0]);
          locale = String(row[2]);
          shortcut = String(row[3]);
        } catch (e) {}
        if (lastRows <= 20 || isInterestingWord(word)) {
          log('Logk.d row#' + lastRows + ' word=' + word + ' shortcut=' + shortcut + ' locale=' + locale);
        }
        return orig.call(this, row);
      };
    });
    hookMethod(Logk, 'c', [], function (orig) {
      return function () {
        log('Logk.c scheduling import');
        return orig.call(this);
      };
    });
  } catch (e) {
    log('Logk hook setup failed: ' + e);
  }

  try {
    const Logj = useAny(['ogj', 'Logj']);
    hookMethod(Logj, 'run', [], function (orig) {
      return function () {
        log('Logj.run begin');
        const ret = orig.call(this);
        log('Logj.run end');
        return ret;
      };
    });
  } catch (e) {
    log('Logj hook setup failed: ' + e);
  }

  try {
    const Lokh = useAny(['okh', 'Lokh']);
    hookMethod(Lokh, 'a', ['java.lang.String', 'java.lang.String'], function (orig) {
      return function (id, data) {
        lastImportId = String(id);
        lastImportBytes = String(data).length;
        log('Lokh.a import id=' + id + ' chars=' + lastImportBytes);
        const preview = String(data).split('\n').slice(0, 4).join(' | ');
        log('Lokh.a preview ' + preview);
        return orig.call(this, id, data);
      };
    });
  } catch (e) {
    log('Lokh hook setup failed: ' + e);
  }
});

rpc.exports = {
  status: function () {
    return Java.performNow(function () {
      let hasLogk = false;
      try {
        const Logk = useAny(['ogk', 'Logk']);
        hasLogk = Logk.b.value !== null && Logk.b.value !== undefined;
      } catch (e) {}
      return {
        hasLogk: hasLogk,
        lastImportId: lastImportId,
        lastImportBytes: lastImportBytes,
        lastRows: lastRows,
        lastError: lastError
      };
    });
  },
  injectstage0: function () {
    return Java.performNow(function () {
      lastError = null;
      lastRows = 0;
      const importer = getLogk();
      const rows = [
        ['哈卑鄙', 'habeibi'], ['哈卑鄙', 'hbb'],
        ['国家电网', 'guojiadianwang'], ['国家电网', 'gjdw'],
        ['光遇', 'guangyu'], ['光遇', 'gy'],
        ['光·遇', 'guangyu'], ['光·遇', 'gy'],
        ['我澡', 'wozao'], ['我澡', 'wz'],
        ['踢狗', 'tigou'], ['踢狗', 'tg']
      ];
      try {
        importer.g.overload().call(importer);
        for (let i = 0; i < rows.length; i++) {
          importer.d.overload('[Ljava.lang.Object;').call(importer, makeRow(rows[i][0], rows[i][1], 'zh_CN', ''));
        }
        importer.c.overload().call(importer);
        return { ok: true, rows: rows.length };
      } catch (e) {
        lastError = String(e && e.stack ? e.stack : e);
        return { ok: false, error: lastError };
      }
    });
  },
  triggerprovider: function () {
    return Java.performNow(function () {
      lastError = null;
      lastRows = 0;
      try {
        const Admo = useAny(['admo', 'Admo']);
        const manager = Admo.B(currentApp());
        const importer = getLogk();
        manager.o.overload('ydl').call(manager, importer);
        manager.z.overload().call(manager);
        return { ok: true };
      } catch (e) {
        lastError = String(e && e.stack ? e.stack : e);
        return { ok: false, error: lastError };
      }
    });
  },
  triggerproviderraw: function () {
    return Java.performNow(function () {
      lastError = null;
      lastRows = 0;
      try {
        const Ydx = useAny(['ydx', 'Ydx']);
        const manager = Ydx.$new(currentApp());
        const importer = getLogk();
        manager.o.overload('ydl').call(manager, importer);
        manager.z.overload().call(manager);
        return { ok: true };
      } catch (e) {
        lastError = String(e && e.stack ? e.stack : e);
        return { ok: false, error: lastError };
      }
    });
  }
};
