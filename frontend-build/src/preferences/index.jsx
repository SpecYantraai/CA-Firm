import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { preferencesApi } from '../api';
import { useAuthStore } from '../store';

const PreferencesContext = createContext(null);

const PREF_VERSION = 'v1';
const STORAGE_PREFIX = 'sp:prefs';
const FALLBACK_MEMORY = new Map();
const CLEAR_ON_LOGOUT = (import.meta.env.VITE_CLEAR_PREFS_ON_LOGOUT || 'false').toLowerCase() === 'true';

function nowIso() {
  return new Date().toISOString();
}

function makeScopedKey(scope, name) {
  if (scope.type === 'global') return `${PREF_VERSION}.global.${name}`;
  if (scope.type === 'page') return `${PREF_VERSION}.page.${scope.page}.${name}`;
  if (scope.type === 'engagement') return `${PREF_VERSION}.eng.${scope.engagementId}.${name}`;
  return `${PREF_VERSION}.global.${name}`;
}

function parseJson(value, fallback) {
  try {
    const parsed = JSON.parse(value);
    return parsed && typeof parsed === 'object' ? parsed : fallback;
  } catch {
    return fallback;
  }
}

function storageKey(userId, session = false) {
  return `${STORAGE_PREFIX}:${PREF_VERSION}:u:${userId}:${session ? 'session' : 'local'}`;
}

function canUseStorage(storageObj) {
  if (!storageObj) return false;
  try {
    const k = '__sp_test__';
    storageObj.setItem(k, '1');
    storageObj.removeItem(k);
    return true;
  } catch {
    return false;
  }
}

function readStorage(userId, session = false) {
  const key = storageKey(userId, session);
  const storageObj = session ? window.sessionStorage : window.localStorage;
  if (!canUseStorage(storageObj)) {
    return FALLBACK_MEMORY.get(key) || {};
  }
  const raw = storageObj.getItem(key);
  if (!raw) return {};
  return parseJson(raw, {});
}

function writeStorage(userId, data, session = false) {
  const key = storageKey(userId, session);
  const storageObj = session ? window.sessionStorage : window.localStorage;
  if (!canUseStorage(storageObj)) {
    FALLBACK_MEMORY.set(key, data);
    return;
  }
  try {
    storageObj.setItem(key, JSON.stringify(data));
  } catch {
    FALLBACK_MEMORY.set(key, data);
  }
}

function migrateLegacy(userId, localState, sessionState) {
  const migratedKey = `${STORAGE_PREFIX}:${PREF_VERSION}:u:${userId}:migrated`;
  if (window.localStorage.getItem(migratedKey)) return { localState, sessionState };

  const localNext = { ...localState };
  const sessionNext = { ...sessionState };

  const mode = window.localStorage.getItem('sp-theme-mode');
  if (mode) {
    localNext[`${PREF_VERSION}.global.theme.mode`] = { value: mode, updated_at: nowIso(), sync: true };
  }

  const ui = parseJson(window.localStorage.getItem('specentra_ui') || '{}', {});
  if (typeof ui?.state?.sidebarCollapsed === 'boolean') {
    localNext[`${PREF_VERSION}.global.layout.sidebarCollapsed`] = {
      value: ui.state.sidebarCollapsed,
      updated_at: nowIso(),
      sync: true,
    };
  }

  const prefs = parseJson(window.localStorage.getItem('specentra_prefs') || '{}', {});
  if (prefs?.state && typeof prefs.state === 'object') {
    const p = prefs.state;
    const migrateFields = [
      ['density', p.density],
      ['dateFormat', p.dateFormat],
      ['numberFormat', p.numberFormat],
      ['defaultLanding', p.defaultLanding],
      ['notify', p.notify],
    ];
    for (const [name, value] of migrateFields) {
      if (value === undefined) continue;
      localNext[`${PREF_VERSION}.global.account.${name}`] = { value, updated_at: nowIso(), sync: true };
    }
  }

  const panelKeys = ['specentra:panel:sidebar', 'specentra:panel:account-nav', 'specentra:panel:settings-nav'];
  for (const oldKey of panelKeys) {
    const raw = window.localStorage.getItem(oldKey);
    if (!raw) continue;
    const n = Number(raw);
    if (Number.isNaN(n)) continue;
    localNext[`${PREF_VERSION}.global.layout.panel.${oldKey.split(':').pop()}`] = { value: n, updated_at: nowIso(), sync: false };
  }

  for (let i = 0; i < window.localStorage.length; i += 1) {
    const key = window.localStorage.key(i);
    if (!key) continue;
    if (!key.startsWith('specentra:tree-ui:')) continue;
    const value = parseJson(window.localStorage.getItem(key) || '{}', {});
    localNext[`${PREF_VERSION}.global.legacy.${key.replace(/[:]/g, '.')}`] = { value, updated_at: nowIso(), sync: false };
  }

  for (let i = 0; i < window.sessionStorage.length; i += 1) {
    const key = window.sessionStorage.key(i);
    if (!key) continue;
    if (!key.startsWith('specentra:tree-session:')) continue;
    const value = parseJson(window.sessionStorage.getItem(key) || '{}', {});
    sessionNext[`${PREF_VERSION}.global.legacy.${key.replace(/[:]/g, '.')}`] = { value, updated_at: nowIso(), sync: false };
  }

  writeStorage(userId, localNext, false);
  writeStorage(userId, sessionNext, true);
  window.localStorage.setItem(migratedKey, '1');
  return { localState: localNext, sessionState: sessionNext };
}

export function clearUserPreferenceStorage(userId) {
  if (!userId) return;
  try {
    window.localStorage.removeItem(storageKey(userId, false));
    window.sessionStorage.removeItem(storageKey(userId, true));
  } catch {
    // ignore
  }
}

function validateWith(options, value, fallback) {
  if (options?.validate && typeof options.validate === 'function') {
    return options.validate(value) ? value : fallback;
  }
  if (Array.isArray(options?.enum)) {
    return options.enum.includes(value) ? value : fallback;
  }
  return value;
}

export function UIPreferencesProvider({ children }) {
  const user = useAuthStore((s) => s.user);
  const userId = user?.user_id || null;
  const [localPrefs, setLocalPrefs] = useState({});
  const [sessionPrefs, setSessionPrefs] = useState({});
  const [serverReady, setServerReady] = useState(false);
  const retryRef = useRef({ timer: null, backoffMs: 1000, inFlight: false });
  const queueRef = useRef(new Map());

  useEffect(() => {
    if (!userId) {
      setLocalPrefs({});
      setSessionPrefs({});
      setServerReady(false);
      queueRef.current.clear();
      if (retryRef.current.timer) {
        clearTimeout(retryRef.current.timer);
        retryRef.current.timer = null;
      }
      return;
    }

    const local = readStorage(userId, false);
    const session = readStorage(userId, true);
    const migrated = migrateLegacy(userId, local, session);
    setLocalPrefs(migrated.localState);
    setSessionPrefs(migrated.sessionState);

    let active = true;
    preferencesApi.list()
      .then((res) => {
        if (!active) return;
        const items = res.data?.items || [];
        const next = { ...migrated.localState };
        for (const item of items) {
          if (!item?.key) continue;
          const current = next[item.key];
          if (!current || String(item.updated_at) > String(current.updated_at || '')) {
            next[item.key] = {
              value: item.value,
              updated_at: item.updated_at,
              sync: item.sync !== false,
            };
          }
        }
        setLocalPrefs(next);
        writeStorage(userId, next, false);
      })
      .catch(() => {
        // Local-first, server failures should never block UI.
      })
      .finally(() => {
        if (active) setServerReady(true);
      });

    const onStorage = (event) => {
      if (!event.key || !event.key.startsWith(`${STORAGE_PREFIX}:${PREF_VERSION}:u:${userId}:`)) return;
      if (event.key.endsWith(':local')) setLocalPrefs(readStorage(userId, false));
      if (event.key.endsWith(':session')) setSessionPrefs(readStorage(userId, true));
    };
    window.addEventListener('storage', onStorage);
    return () => {
      active = false;
      window.removeEventListener('storage', onStorage);
    };
  }, [userId]);

  const flushQueue = useCallback(async () => {
    if (!userId || retryRef.current.inFlight || queueRef.current.size === 0) return;
    retryRef.current.inFlight = true;
    const batch = [...queueRef.current.values()];
    try {
      await preferencesApi.patch(batch);
      queueRef.current.clear();
      retryRef.current.backoffMs = 1000;
    } catch {
      const delay = Math.min(retryRef.current.backoffMs, 30000);
      retryRef.current.backoffMs = Math.min(retryRef.current.backoffMs * 2, 30000);
      if (retryRef.current.timer) clearTimeout(retryRef.current.timer);
      retryRef.current.timer = setTimeout(() => {
        retryRef.current.timer = null;
        flushQueue();
      }, delay);
    } finally {
      retryRef.current.inFlight = false;
    }
  }, [userId]);

  const scheduleSync = useCallback(() => {
    if (!serverReady) return;
    if (retryRef.current.timer) clearTimeout(retryRef.current.timer);
    retryRef.current.timer = setTimeout(() => {
      retryRef.current.timer = null;
      flushQueue();
    }, 800);
  }, [serverReady, flushQueue]);

  const setPreference = useCallback((key, value, options = {}) => {
    if (!userId || !key) return;
    const entry = { value, updated_at: nowIso(), sync: options.sync !== false };
    if (options.session) {
      setSessionPrefs((prev) => {
        const next = { ...prev, [key]: entry };
        writeStorage(userId, next, true);
        return next;
      });
      return;
    }

    setLocalPrefs((prev) => {
      const next = { ...prev, [key]: entry };
      writeStorage(userId, next, false);
      return next;
    });
    if (entry.sync) {
      queueRef.current.set(key, { key, value, updated_at: entry.updated_at, sync: true });
      scheduleSync();
    }
  }, [userId, scheduleSync]);

  const clearPreferences = useCallback(async (prefix = null) => {
    if (!userId) return;
    if (prefix) {
      const nextLocal = { ...localPrefs };
      const nextSession = { ...sessionPrefs };
      Object.keys(nextLocal).forEach((key) => { if (key.startsWith(prefix)) delete nextLocal[key]; });
      Object.keys(nextSession).forEach((key) => { if (key.startsWith(prefix)) delete nextSession[key]; });
      setLocalPrefs(nextLocal);
      setSessionPrefs(nextSession);
      writeStorage(userId, nextLocal, false);
      writeStorage(userId, nextSession, true);
      if (serverReady) {
        try { await preferencesApi.clear(prefix); } catch { /* local-first */ }
      }
      return;
    }
    setLocalPrefs({});
    setSessionPrefs({});
    writeStorage(userId, {}, false);
    writeStorage(userId, {}, true);
    if (serverReady) {
      try { await preferencesApi.clear(); } catch { /* local-first */ }
    }
  }, [userId, localPrefs, sessionPrefs, serverReady]);

  useEffect(() => {
    const unsub = useAuthStore.subscribe((state, prev) => {
      const prevUserId = prev?.user?.user_id;
      const nextUserId = state?.user?.user_id;
      if (prevUserId && !nextUserId && CLEAR_ON_LOGOUT) {
        clearUserPreferenceStorage(prevUserId);
      }
    });
    return () => unsub();
  }, []);

  const value = useMemo(() => ({
    userId,
    localPrefs,
    sessionPrefs,
    setPreference,
    clearPreferences,
  }), [userId, localPrefs, sessionPrefs, setPreference, clearPreferences]);

  return <PreferencesContext.Provider value={value}>{children}</PreferencesContext.Provider>;
}

export function usePersistentState(name, defaultValue, options = {}) {
  const ctx = useContext(PreferencesContext);
  if (!ctx) throw new Error('usePersistentState must be used inside UIPreferencesProvider');

  const scope = options.scope || { type: 'global' };
  const key = makeScopedKey(scope, name);
  const source = options.session ? ctx.sessionPrefs : ctx.localPrefs;

  const entry = source[key];
  const value = validateWith(options, entry?.value, defaultValue);
  const valueRef = useRef(value);
  const optionsRef = useRef(options);
  const setPreferenceRef = useRef(ctx.setPreference);

  useEffect(() => {
    valueRef.current = value;
  }, [value]);

  useEffect(() => {
    optionsRef.current = options;
  }, [options]);

  useEffect(() => {
    setPreferenceRef.current = ctx.setPreference;
  }, [ctx.setPreference]);

  const setValue = useCallback((nextValue) => {
    const resolved = typeof nextValue === 'function' ? nextValue(valueRef.current) : nextValue;
    setPreferenceRef.current(key, resolved, optionsRef.current);
  }, [key]);

  return [value, setValue, key];
}

export function usePreferencesActions() {
  const ctx = useContext(PreferencesContext);
  if (!ctx) throw new Error('usePreferencesActions must be used inside UIPreferencesProvider');
  return {
    clearPreferences: ctx.clearPreferences,
  };
}
