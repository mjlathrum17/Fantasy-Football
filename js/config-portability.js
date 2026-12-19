/* js/config-portability.js
 * Full standalone JSON export/import backup & restore for Dynasty Draft Tool state.
 */
(function (global) {
  'use strict';

  const DEFAULT_PREFIXES = ['ff_tool_', 'dynasty_', 'pff_'];

  function collectLocalStorageSnapshot(prefixes) {
    const allowed = Array.isArray(prefixes) && prefixes.length > 0 ? prefixes : DEFAULT_PREFIXES;
    const data = {};

    for (let i = 0; i < localStorage.length; i += 1) {
      const key = localStorage.key(i);
      if (!key) continue;
      const matches = allowed.some((prefix) => key.startsWith(prefix));
      if (!matches) continue;

      const raw = localStorage.getItem(key);
      try {
        data[key] = JSON.parse(raw);
      } catch (_err) {
        data[key] = raw;
      }
    }

    return {
      schemaVersion: 1,
      exportedAt: new Date().toISOString(),
      app: 'Dynasty Draft Tool (FF Tool)',
      storage: data
    };
  }

  function exportConfigJson(filename, prefixes) {
    const payload = collectLocalStorageSnapshot(prefixes);
    const jsonString = JSON.stringify(payload, null, 2);
    const blob = new Blob([jsonString], { type: 'application/json' });
    const url = URL.createObjectURL(blob);

    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = filename || `ff-tool-config-${new Date().toISOString().slice(0, 10)}.json`;
    document.body.appendChild(anchor);
    anchor.click();
    document.body.removeChild(anchor);
    URL.revokeObjectURL(url);

    return payload;
  }

  function importConfigFromObject(payload, options) {
    const opts = options || {};
    const overwrite = opts.overwrite !== false;

    if (!payload || typeof payload !== 'object' || !payload.storage || typeof payload.storage !== 'object') {
      throw new Error('Invalid config backup JSON: missing "storage" object.');
    }

    let restoredCount = 0;
    Object.entries(payload.storage).forEach(([key, value]) => {
      if (!overwrite && localStorage.getItem(key) !== null) {
        return;
      }
      const serialized = typeof value === 'string' ? value : JSON.stringify(value);
      localStorage.setItem(key, serialized);
      restoredCount += 1;
    });

    return { restoredCount, exportedAt: payload.exportedAt || null };
  }

  function attachFileInputImporter(fileInputEl, onComplete) {
    if (!fileInputEl) return;
    fileInputEl.addEventListener('change', async (event) => {
      const file = event.target.files && event.target.files[0];
      if (!file) return;
      try {
        const text = await file.text();
        const parsed = JSON.parse(text);
        const result = importConfigFromObject(parsed, { overwrite: true });
        if (typeof onComplete === 'function') {
          onComplete(null, result);
        }
      } catch (err) {
        if (typeof onComplete === 'function') {
          onComplete(err, null);
        }
      } finally {
        fileInputEl.value = '';
      }
    });
  }

  global.ConfigPortability = {
    collectLocalStorageSnapshot,
    exportConfigJson,
    importConfigFromObject,
    attachFileInputImporter
  };
})(window);
