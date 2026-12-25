(() => {
  'use strict';

  const tg = window.Telegram && window.Telegram.WebApp;
  const badge = document.getElementById('telegramUser');
  const SESSION_KEY = 'tempmailpro.telegram.session.v1';
  if (!tg || !badge) return;

  const ready = () => {
    try { tg.ready(); } catch (error) { /* older clients */ }
    try { tg.expand(); } catch (error) { /* older clients */ }
    try {
      tg.setHeaderColor('#6750A4');
      tg.setBackgroundColor('#F7F2FA');
    } catch (error) { /* theme API is optional */ }
  };

  const setBadge = (text, title, state = 'ready') => {
    badge.hidden = false;
    badge.textContent = text;
    badge.title = title;
    badge.dataset.state = state;
  };

  const clearSession = () => {
    try { localStorage.removeItem(SESSION_KEY); } catch (error) { /* storage may be disabled */ }
  };

  const saveSession = (value) => {
    try { localStorage.setItem(SESSION_KEY, JSON.stringify(value)); } catch (error) { /* storage may be disabled */ }
  };

  const loadSession = () => {
    try {
      const value = JSON.parse(localStorage.getItem(SESSION_KEY) || 'null');
      return value && value.session && value.session.token ? value : null;
    } catch (error) {
      return null;
    }
  };

  let apiBasePromise;
  const apiBase = () => {
    if (!apiBasePromise) {
      apiBasePromise = fetch('build.json', { cache: 'no-store' })
        .then((response) => response.ok ? response.json() : null)
        .then((build) => (build && build.apiBase) || '/api/v1')
        .catch(() => '/api/v1');
    }
    return apiBasePromise;
  };

  const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  const request = async (path, options = {}) => {
    const base = await apiBase();
    const response = await fetch(`${base}${path}`, {
      cache: 'no-store',
      credentials: 'same-origin',
      ...options,
      headers: {
        Accept: 'application/json',
        'Content-Type': 'application/json',
        ...(options.headers || {}),
      },
    });
    let payload = null;
    try { payload = await response.json(); } catch (error) { /* empty error body */ }
    if (!response.ok) {
      const failure = new Error((payload && payload.detail) || `HTTP ${response.status}`);
      failure.status = response.status;
      throw failure;
    }
    return payload;
  };

  const applyProfile = (result) => {
    const user = result.user || {};
    const name = [user.firstName, user.lastName].filter(Boolean).join(' ') || user.username || 'Telegram';
    const registered = Boolean(result.registration && result.registration.registered);
    const title = [
      `Telegram ID: ${user.id}`,
      user.username ? `@${user.username}` : '',
      registered ? `موثّق ومسجل${result.registration.phoneMasked ? ` (${result.registration.phoneMasked})` : ''}` : 'تم التحقق من Telegram',
    ].filter(Boolean).join(' · ');
    setBadge(registered ? `✅ ${name}` : `👤 ${name}`, title, 'ready');
    saveSession(result);
    window.dispatchEvent(new CustomEvent('tempmail:telegram-auth', { detail: result }));
  };

  const retryable = (error) => !error.status || error.status >= 500 || error.status === 429;

  const authenticate = async (initData) => {
    setBadge('⏳ جارٍ التحقق…', 'يجري التحقق من هوية Telegram', 'pending');
    let lastError;
    for (let attempt = 0; attempt < 3; attempt += 1) {
      try {
        const result = await request('/telegram/auth', {
          method: 'POST',
          body: JSON.stringify({ initData }),
        });
        applyProfile(result);
        return;
      } catch (error) {
        lastError = error;
        if (!retryable(error) || attempt === 2) break;
        await delay(700 * (attempt + 1));
      }
    }
    setBadge('⚠️ تعذر التحقق — اضغط للمحاولة', lastError ? lastError.message : 'تعذر الاتصال', 'error');
  };

  const restore = async () => {
    const saved = loadSession();
    if (!saved) return;
    try {
      const result = await request('/telegram/me', {
        headers: { Authorization: `Bearer ${saved.session.token}` },
      });
      applyProfile({ ...saved, ...result, registration: result.registration || saved.registration });
    } catch (error) {
      if (error.status === 401 || error.status === 403) clearSession();
    }
  };

  badge.addEventListener('click', () => {
    if (badge.dataset.state === 'error' && tg.initData) authenticate(tg.initData);
  });

  ready();
  if (tg.initData) {
    authenticate(tg.initData);
  } else {
    restore();
  }

  try {
    tg.onEvent('themeChanged', () => {
      const color = (tg.themeParams && tg.themeParams.bg_color) || '#6750A4';
      const meta = document.querySelector('meta[name="theme-color"]');
      if (meta) meta.setAttribute('content', color);
    });
  } catch (error) { /* event API is optional */ }
})();
