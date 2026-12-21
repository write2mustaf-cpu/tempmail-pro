(() => {
  'use strict';

  const STORAGE_KEY = 'tempmailpro.web.v2';
  const MAX_ACCOUNTS = 5;
  const REFRESH_MS = 15000;
  const $ = (id) => document.getElementById(id);

  const I18N = {
    ar: {
      brand: 'بريد مؤقّت برو', brandSub: 'نسخة الويب', skip: 'تجاوز إلى الصندوق',
      theme: 'المظهر', menu: 'القائمة', ready: 'جاهز', copy: 'نسخ', qr: 'رمز QR',
      custom: 'تخصيص', newAddress: 'عنوان جديد', unread: 'غير مقروءة', total: 'الإجمالي',
      domain: 'النطاق', search: 'بحث في الرسائل', refresh: 'تحديث',
      emptyTitle: 'لا رسائل بعد', emptyBody: 'استخدم العنوان أعلاه في أي نموذج تسجيل، وستظهر رسالة التحقق هنا تلقائيًا.',
      refreshNow: 'تحديث الآن', addresses: 'عناوينك', manage: 'إدارة', addAddress: 'إضافة عنوان',
      settings: 'الإعدادات', autoRefresh: 'تحديث تلقائي كل ١٥ ثانية', autoCopy: 'نسخ رمز التحقق عند الفتح',
      showCategories: 'إظهار التصنيفات', autoDelete: 'حذف تلقائي', off: 'معطّل', hour1: 'ساعة',
      day1: '٢٤ ساعة', week1: '٧ أيام', export: 'تصدير نسخة', import: 'استيراد',
      downloads: 'التنزيلات', androidApp: 'تطبيق Android', deployments: 'عمليات النشر',
      deploymentsSub: 'لوحة البناء والنشر', backendChecking: 'جارٍ فحص الخدمات الخلفية…',
      privacy: 'بلا إعلانات، بلا تحليلات، بلا حساب. الرسائل تُجلب من mail.tm مباشرة إلى متصفحك عبر واجهة الوسيط.',
      verificationCode: 'رمز التحقق', from: 'من', to: 'إلى', date: 'التاريخ', share: 'مشاركة',
      customTitle: 'عنوان تخصيصي', customSub: 'اختر الاسم والنطاق قبل الإنشاء', username: 'اسم المستخدم',
      create: 'إنشاء', manageTitle: 'إدارة العناوين', manageSub: 'حتى خمسة عناوين محفوظة على هذا المتصفح',
      copied: 'تم النسخ', copyFailed: 'تعذّر النسخ', created: 'تم إنشاء عنوان جديد',
      createFailed: 'تعذّر إنشاء العنوان', loading: 'جارٍ التحميل…', all: 'الكل',
      code: 'رمز', security: 'أمان', billing: 'فواتير', social: 'تواصل', promo: 'عروض', other: 'أخرى',
      justNow: 'الآن', minutesAgo: 'د', hoursAgo: 'س', daysAgo: 'ي',
      backendOnline: 'الخدمات الخلفية تعمل', backendOffline: 'الخدمات الخلفية متوقفة',
      maxAccounts: 'الحد خمسة عناوين — احذف عنوانًا أولًا', invalidName: 'اسم غير صالح (٣–٢٤ حرفًا لاتينيًا)',
      deleted: 'تم حذف العنوان', confirmDelete: 'حذف هذا العنوان وكل رسائله؟', delete: 'حذف',
      rateLimited: 'الخادم يطلب التمهّل، سنعيد المحاولة لاحقًا', networkError: 'تعذّر الاتصال بالخدمة',
      gone: 'هذه الرسالة لم تعد موجودة', attachments: 'المرفقات', download: 'تنزيل',
      addressLabel: 'العنوان', noAccounts: 'لا عناوين محفوظة بعد', importing: 'جارٍ الاستيراد…',
      imported: 'تم استيراد النسخة', importFailed: 'ملف غير صالح', shareFailed: 'تعذّرت المشاركة',
      expired: 'منتهي', active: 'نشط', buildInfo: 'النسخة', error: 'خطأ', retry: 'إعادة المحاولة',
      noResults: 'لا نتائج مطابقة'
    },
    en: {
      brand: 'TempMail Pro', brandSub: 'Web edition', skip: 'Skip to inbox',
      theme: 'Theme', menu: 'Menu', ready: 'Ready', copy: 'Copy', qr: 'QR code',
      custom: 'Customize', newAddress: 'New address', unread: 'Unread', total: 'Total',
      domain: 'Domain', search: 'Search messages', refresh: 'Refresh',
      emptyTitle: 'No messages yet', emptyBody: 'Use the address above in any sign-up form and the verification mail will land here automatically.',
      refreshNow: 'Refresh now', addresses: 'Your addresses', manage: 'Manage', addAddress: 'Add address',
      settings: 'Settings', autoRefresh: 'Auto-refresh every 15s', autoCopy: 'Copy verification code when opened',
      showCategories: 'Show categories', autoDelete: 'Auto-delete', off: 'Off', hour1: '1 hour',
      day1: '24 hours', week1: '7 days', export: 'Export backup', import: 'Import',
      downloads: 'Downloads', androidApp: 'Android app', deployments: 'Deployments',
      deploymentsSub: 'Build & publish console', backendChecking: 'Checking backend services…',
      privacy: 'No ads, no analytics, no account. Messages come straight from mail.tm to your browser through the proxy API.',
      verificationCode: 'Verification code', from: 'From', to: 'To', date: 'Date', share: 'Share',
      customTitle: 'Custom address', customSub: 'Pick the name and domain before creating', username: 'Username',
      create: 'Create', manageTitle: 'Manage addresses', manageSub: 'Up to five addresses saved in this browser',
      copied: 'Copied', copyFailed: 'Copy failed', created: 'New address created',
      createFailed: 'Could not create the address', loading: 'Loading…', all: 'All',
      code: 'Code', security: 'Security', billing: 'Billing', social: 'Social', promo: 'Offers', other: 'Other',
      justNow: 'now', minutesAgo: 'm', hoursAgo: 'h', daysAgo: 'd',
      backendOnline: 'Backend services are up', backendOffline: 'Backend services are down',
      maxAccounts: 'Five addresses is the limit — remove one first', invalidName: 'Invalid name (3–24 latin characters)',
      deleted: 'Address deleted', confirmDelete: 'Delete this address and all its messages?', delete: 'Delete',
      rateLimited: 'The server asked us to slow down; retrying later', networkError: 'Cannot reach the service',
      gone: 'This message is gone', attachments: 'Attachments', download: 'Download',
      addressLabel: 'Address', noAccounts: 'No saved addresses yet', importing: 'Importing…',
      imported: 'Backup imported', importFailed: 'Invalid file', shareFailed: 'Sharing failed',
      expired: 'Expired', active: 'Active', buildInfo: 'Build', error: 'Error', retry: 'Retry',
      noResults: 'No matching messages'
    },
    ru: {
      brand: 'TempMail Pro', brandSub: 'Веб-версия', skip: 'Перейти к входящим',
      theme: 'Тема', menu: 'Меню', ready: 'Готово', copy: 'Копировать', qr: 'QR-код',
      custom: 'Настроить', newAddress: 'Новый адрес', unread: 'Непрочитанные', total: 'Всего',
      domain: 'Домен', search: 'Поиск писем', refresh: 'Обновить',
      emptyTitle: 'Писем пока нет', emptyBody: 'Укажите адрес выше в любой форме регистрации — письмо с кодом появится здесь автоматически.',
      refreshNow: 'Обновить сейчас', addresses: 'Ваши адреса', manage: 'Управление', addAddress: 'Добавить адрес',
      settings: 'Настройки', autoRefresh: 'Автообновление каждые 15 с', autoCopy: 'Копировать код при открытии',
      showCategories: 'Показывать категории', autoDelete: 'Автоудаление', off: 'Выкл', hour1: '1 час',
      day1: '24 часа', week1: '7 дней', export: 'Экспорт копии', import: 'Импорт',
      downloads: 'Загрузки', androidApp: 'Приложение Android', deployments: 'Развёртывания',
      deploymentsSub: 'Панель сборки и публикации', backendChecking: 'Проверка серверных сервисов…',
      privacy: 'Без рекламы, аналитики и аккаунта. Письма идут с mail.tm в браузер через прокси-API.',
      verificationCode: 'Код подтверждения', from: 'От', to: 'Кому', date: 'Дата', share: 'Поделиться',
      customTitle: 'Свой адрес', customSub: 'Выберите имя и домен перед созданием', username: 'Имя',
      create: 'Создать', manageTitle: 'Управление адресами', manageSub: 'До пяти адресов в этом браузере',
      copied: 'Скопировано', copyFailed: 'Не удалось скопировать', created: 'Адрес создан',
      createFailed: 'Не удалось создать адрес', loading: 'Загрузка…', all: 'Все',
      code: 'Код', security: 'Безопасность', billing: 'Счета', social: 'Соцсети', promo: 'Предложения', other: 'Другое',
      justNow: 'сейчас', minutesAgo: 'м', hoursAgo: 'ч', daysAgo: 'д',
      backendOnline: 'Серверные сервисы работают', backendOffline: 'Серверные сервисы недоступны',
      maxAccounts: 'Лимит — пять адресов, удалите один', invalidName: 'Недопустимое имя (3–24 латинских символа)',
      deleted: 'Адрес удалён', confirmDelete: 'Удалить адрес и все его письма?', delete: 'Удалить',
      rateLimited: 'Сервер просит подождать; повторим позже', networkError: 'Сервис недоступен',
      gone: 'Письмо больше не существует', attachments: 'Вложения', download: 'Скачать',
      addressLabel: 'Адрес', noAccounts: 'Сохранённых адресов нет', importing: 'Импорт…',
      imported: 'Копия импортирована', importFailed: 'Неверный файл', shareFailed: 'Не удалось поделиться',
      expired: 'Истёк', active: 'Активен', buildInfo: 'Сборка', error: 'Ошибка', retry: 'Повторить',
      noResults: 'Ничего не найдено'
    }
  };

  const CATEGORY_RULES = [
    ['code', /(verif|code|otp|passcode|confirm|تحقق|رمز|تأكيد|подтвержд|код)/i],
    ['security', /(security|password|sign[\s-]?in|login|2fa|أمان|كلمة المرور|вход|безопасн)/i],
    ['billing', /(invoice|receipt|payment|billing|order|فاتورة|دفع|طلب|счёт|платеж)/i],
    ['social', /(instagram|facebook|twitter|tiktok|linkedin|snapchat|تواصل|соцсет)/i],
    ['promo', /(sale|discount|offer|promo|coupon|خصم|عرض|تخفيض|скидк|предложен)/i]
  ];

  const state = {
    build: { apiBase: '/api/v1', version: '', buildId: '' },
    accounts: [],
    activeId: null,
    messages: [],
    token: null,
    domains: [],
    filter: 'all',
    search: '',
    loading: false,
    lastSync: null,
    retryAfter: 0,
    timer: null,
    settings: { lang: 'ar', theme: 'auto', autoRefresh: true, autoCopy: true, categories: true, autoDelete: 0 }
  };

  /* --------------------------------------------------------------- helpers */
  const t = (key) => (I18N[state.settings.lang] || I18N.ar)[key] || I18N.en[key] || key;
  const esc = (value) => String(value == null ? '' : value).replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  })[c]);
  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  function toast(message, kind) {
    const node = document.createElement('div');
    node.className = 'toast' + (kind === 'error' ? ' error' : '');
    node.textContent = message;
    $('toasts').appendChild(node);
    setTimeout(() => node.remove(), 3200);
  }

  async function copyText(text, okMessage) {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
      } else {
        const area = document.createElement('textarea');
        area.value = text;
        area.setAttribute('readonly', '');
        area.style.position = 'fixed';
        area.style.opacity = '0';
        document.body.appendChild(area);
        area.select();
        document.execCommand('copy');
        area.remove();
      }
      toast(okMessage || t('copied'));
      return true;
    } catch (error) {
      toast(t('copyFailed'), 'error');
      return false;
    }
  }

  function relativeTime(iso) {
    const stamp = new Date(iso).getTime();
    if (!stamp) return '';
    const diff = Math.max(0, Date.now() - stamp);
    const minutes = Math.floor(diff / 60000);
    if (minutes < 1) return t('justNow');
    if (minutes < 60) return `${minutes}${t('minutesAgo')}`;
    const hours = Math.floor(minutes / 60);
    if (hours < 24) return `${hours}${t('hoursAgo')}`;
    return `${Math.floor(hours / 24)}${t('daysAgo')}`;
  }

  function categoryOf(message) {
    const haystack = `${message.subject || ''} ${message.intro || ''} ${(message.from && message.from.address) || ''}`;
    for (const [name, pattern] of CATEGORY_RULES) {
      if (pattern.test(haystack)) return name;
    }
    return 'other';
  }

  function extractCode(message) {
    const text = `${message.subject || ''} ${message.intro || ''}`;
    const patterns = [/\b(\d{6})\b/, /\b(\d{4,8})\b/, /\b([A-Z0-9]{4,8}-[A-Z0-9]{4,8})\b/, /\b([A-Z]{2,6}\d{2,6})\b/];
    for (const pattern of patterns) {
      const match = text.match(pattern);
      if (match) return match[1];
    }
    return '';
  }

  function store() {
    localStorage.setItem(STORAGE_KEY, JSON.stringify({
      accounts: state.accounts.map(({ messages, ...rest }) => rest),
      activeId: state.activeId,
      settings: state.settings
    }));
  }

  function restore() {
    try {
      const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}');
      if (Array.isArray(saved.accounts)) state.accounts = saved.accounts;
      if (saved.activeId) state.activeId = saved.activeId;
      if (saved.settings) Object.assign(state.settings, saved.settings);
    } catch (error) {
      console.warn('saved state is unreadable', error);
    }
  }

  /* ------------------------------------------------------------------- api */
  class ApiError extends Error {
    constructor(status, body) {
      super(`HTTP ${status}`);
      this.status = status;
      this.body = body;
    }
  }

  async function api(path, options = {}) {
    const { method = 'GET', token, body, raw = false } = options;
    const headers = { Accept: 'application/json' };
    if (token) headers.Authorization = `Bearer ${token}`;
    if (body !== undefined) headers['Content-Type'] = 'application/json';
    const response = await fetch(`${state.build.apiBase}/mail/${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body)
    });
    if (!response.ok) {
      const text = await response.text().catch(() => '');
      throw new ApiError(response.status, text);
    }
    if (raw) return response;
    const text = await response.text();
    if (!text) return null;
    try {
      return JSON.parse(text);
    } catch (error) {
      return null;
    }
  }

  const members = (payload) => {
    if (Array.isArray(payload)) return payload;
    if (payload && Array.isArray(payload['hydra:member'])) return payload['hydra:member'];
    if (payload && Array.isArray(payload.member)) return payload.member;
    return [];
  };

  /* ------------------------------------------------------------- accounts */
  const activeAccount = () => state.accounts.find((account) => account.id === state.activeId) || null;

  async function loadDomains() {
    if (state.domains.length) return state.domains;
    try {
      const payload = await api('domains?page=1');
      state.domains = members(payload)
        .filter((entry) => entry.isActive !== false)
        .map((entry) => entry.domain)
        .filter(Boolean);
    } catch (error) {
      state.domains = [];
    }
    return state.domains;
  }

  function randomName() {
    const alphabet = 'abcdefghijklmnopqrstuvwxyz0123456789';
    let out = '';
    for (let i = 0; i < 10; i += 1) out += alphabet[Math.floor(Math.random() * alphabet.length)];
    return out;
  }

  async function createAccount(customName, customDomain) {
    if (state.accounts.length >= MAX_ACCOUNTS) {
      toast(t('maxAccounts'), 'error');
      return null;
    }
    const domains = await loadDomains();
    if (!domains.length) {
      toast(t('networkError'), 'error');
      return null;
    }
    const name = customName || randomName();
    if (!/^[a-zA-Z0-9._-]{3,24}$/.test(name)) {
      toast(t('invalidName'), 'error');
      return null;
    }
    const domain = customDomain || domains[Math.floor(Math.random() * domains.length)];
    const address = `${name}@${domain}`.toLowerCase();
    const password = `${randomName()}${randomName()}`;
    try {
      const created = await api('accounts', { method: 'POST', body: { address, password } });
      const session = await api('token', {
        method: 'POST',
        body: { address: created.address || address, password }
      });
      const account = {
        id: created.id,
        address: created.address || address,
        password,
        token: session.token,
        createdAt: Date.now(),
        unread: 0
      };
      state.accounts = [account, ...state.accounts].slice(0, MAX_ACCOUNTS);
      state.activeId = account.id;
      store();
      renderAccounts();
      await activateAccount(account);
      toast(t('created'));
      return account;
    } catch (error) {
      toast(`${t('createFailed')}: ${error.message}`, 'error');
      return null;
    }
  }

  async function ensureToken(account) {
    if (!account) throw new ApiError(401, 'no account');
    if (account.token) return account.token;
    const session = await api('token', { method: 'POST', body: { address: account.address, password: account.password } });
    account.token = session.token;
    store();
    return account.token;
  }

  async function activateAccount(account) {
    state.activeId = account.id;
    state.token = account.token || null;
    state.messages = [];
    state.filter = 'all';
    state.search = '';
    $('searchInput').value = '';
    renderAddress();
    renderAccounts();
    await refreshInbox(true);
  }

  async function removeAccount(account) {
    if (!window.confirm(t('confirmDelete'))) return;
    try {
      await api(`accounts/${account.id}`, { method: 'DELETE', token: account.token });
    } catch (error) {
      // the address may already be gone upstream; local removal still stands
    }
    state.accounts = state.accounts.filter((entry) => entry.id !== account.id);
    if (state.activeId === account.id) {
      state.activeId = state.accounts[0] ? state.accounts[0].id : null;
      state.messages = [];
    }
    store();
    renderAccounts();
    if (state.activeId) {
      const next = activeAccount();
      state.token = next.token;
      await refreshInbox(true);
    } else {
      await createAccount();
    }
    toast(t('deleted'));
  }

  /* ---------------------------------------------------------------- inbox */
  async function refreshInbox(showSkeleton) {
    const account = activeAccount();
    if (!account) {
      renderInbox();
      return;
    }
    if (state.loading) return;
    if (state.retryAfter > Date.now()) return;
    state.loading = true;
    if (showSkeleton) $('skeleton').hidden = false;
    try {
      const token = await ensureToken(account);
      state.token = token;
      let payload;
      try {
        payload = await api('messages?page=1', { token });
      } catch (error) {
        if (error.status === 401) {
          account.token = null;
          const fresh = await ensureToken(account);
          state.token = fresh;
          payload = await api('messages?page=1', { token: fresh });
        } else {
          throw error;
        }
      }
      state.messages = members(payload).map((message) => ({
        ...message,
        category: categoryOf(message),
        code: extractCode(message)
      }));
      account.unread = state.messages.filter((message) => !message.seen).length;
      state.lastSync = Date.now();
      state.retryAfter = 0;
      store();
      renderAddress();
      renderInbox();
      renderAccounts();
      await pruneOldMessages();
    } catch (error) {
      if (error.status === 401) {
        account.token = null;
        store();
        state.messages = [];
        renderInbox();
        toast(t('expired'), 'error');
      } else if (error.status === 429 || error.status === 503) {
        state.retryAfter = Date.now() + 60000;
        toast(t('rateLimited'), 'error');
      } else {
        toast(t('networkError'), 'error');
      }
    } finally {
      state.loading = false;
      $('skeleton').hidden = true;
    }
  }

  async function pruneOldMessages() {
    const hours = Number(state.settings.autoDelete) || 0;
    if (!hours) return;
    const cutoff = Date.now() - hours * 3600000;
    const stale = state.messages.filter((message) => new Date(message.createdAt).getTime() < cutoff);
    if (!stale.length) return;
    const token = state.token;
    for (const message of stale.slice(0, 10)) {
      try {
        await api(`messages/${message.id}`, { method: 'DELETE', token });
      } catch (error) {
        break;
      }
    }
    state.messages = state.messages.filter((message) => !stale.some((entry) => entry.id === message.id));
    renderInbox();
  }

  async function openMessage(message) {
    const token = state.token;
    try {
      const detail = await api(`messages/${message.id}`, { token });
      if (!message.seen) {
        message.seen = true;
        try {
          await fetch(`${state.build.apiBase}/mail/messages/${message.id}`, {
            method: 'PATCH',
            headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/merge-patch+json' },
            body: JSON.stringify({ seen: true })
          });
        } catch (error) {
          // read state is cosmetic; the message itself already loaded
        }
        renderInbox();
        renderAccounts();
      }
      showMessage(detail || message);
    } catch (error) {
      if (error.status === 404) {
        toast(t('gone'), 'error');
      } else {
        toast(`${t('networkError')} (${error.status})`, 'error');
      }
    }
  }

  function showMessage(detail) {
    const from = detail.from || {};
    const sender = from.name ? `${from.name} <${from.address}>` : (from.address || '');
    const to = Array.isArray(detail.to) ? detail.to.map((entry) => entry.address).join(', ') : (detail.to || '');
    const code = extractCode({ subject: detail.subject, intro: detail.text || '' });
    $('messageSubject').textContent = detail.subject || '(no subject)';
    $('messageFrom').textContent = sender;
    $('messageSender').textContent = sender;
    $('messageTo').textContent = to;
    $('messageDate').textContent = detail.createdAt ? new Date(detail.createdAt).toLocaleString() : '';
    $('messageCode').textContent = code;
    $('messageCodeCard').hidden = !code;
    $('messageCodeCard').dataset.code = code;

    const html = Array.isArray(detail.html) ? detail.html.join('\n') : (detail.html || '');
    const frame = $('messageFrame');
    const body = html || `<pre style="font:14px/1.6 system-ui;white-space:pre-wrap;padding:16px">${esc(detail.text || '')}</pre>`;
    frame.srcdoc = `<!doctype html><html><head><meta charset="utf-8">
      <meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src https: data: cid:; style-src 'unsafe-inline'; font-src data:;">
      <base target="_blank"><style>html,body{margin:0;padding:16px;font:14px/1.6 system-ui,-apple-system,'Segoe UI',sans-serif;color:#1d1b20;word-break:break-word}img{max-width:100%;height:auto}a{color:#6750A4}</style>
      </head><body>${body}</body></html>`;

    const attachments = Array.isArray(detail.attachments) ? detail.attachments : [];
    $('messageAttachments').innerHTML = attachments.map((file) => `
      <div class="attachment">
        <span>${esc(file.filename || 'attachment')} · ${(Number(file.size || 0) / 1024).toFixed(0)} KB</span>
        <a href="${esc(`${state.build.apiBase}/attachment?url=${encodeURIComponent(file.downloadUrl || '')}`)}"
           data-token="${esc(state.token || '')}" download>${esc(t('download'))}</a>
      </div>`).join('');

    $('messageDialog').showModal();
    if (code && state.settings.autoCopy) copyText(code, t('copied'));
  }

  function downloadAttachment(link) {
    // fetch keeps the bearer token out of the URL; the anchor stays as a fallback
    const token = link.dataset.token;
    if (!token || link.dataset.bound === '1') return;
    link.dataset.bound = '1';
    link.addEventListener('click', async (event) => {
      event.preventDefault();
      try {
        const response = await fetch(link.href, { headers: { Authorization: `Bearer ${token}` } });
        const blob = await response.blob();
        const url = URL.createObjectURL(blob);
        const anchor = document.createElement('a');
        anchor.href = url;
        anchor.download = link.getAttribute('download') || 'attachment';
        anchor.click();
        setTimeout(() => URL.revokeObjectURL(url), 4000);
      } catch (error) {
        toast(t('networkError'), 'error');
      }
    });
  }

  /* -------------------------------------------------------------- rendering */
  function applyLanguage() {
    const lang = state.settings.lang;
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr';
    $('langToggle').textContent = { ar: 'العربية', en: 'English', ru: 'Русский' }[lang];
    document.querySelectorAll('[data-i18n]').forEach((node) => {
      node.textContent = t(node.dataset.i18n);
    });
    document.querySelectorAll('[data-i18n-placeholder]').forEach((node) => {
      node.placeholder = t(node.dataset.i18nPlaceholder);
    });
    document.querySelectorAll('[data-i18n-title]').forEach((node) => {
      node.title = t(node.dataset.i18nTitle);
      node.setAttribute('aria-label', t(node.dataset.i18nTitle));
    });
    document.title = `${t('brand')} — ${t('brandSub')}`;
    renderChips();
    renderInbox();
    renderAccounts();
    renderAddress();
  }

  function applyTheme() {
    const preference = state.settings.theme;
    const dark = preference === 'dark' || (preference === 'auto' && window.matchMedia('(prefers-color-scheme: dark)').matches);
    document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  }

  function renderAddress() {
    const account = activeAccount();
    $('addressText').textContent = account ? account.address : '—';
    $('statDomain').textContent = account ? account.address.split('@')[1] : '—';
    $('statUnread').textContent = state.messages.filter((message) => !message.seen).length;
    $('statTotal').textContent = state.messages.length;
    $('addressState').textContent = account ? t('active') : t('expired');
    $('addressState').classList.toggle('warn', !account);
    $('lastSync').textContent = state.lastSync ? new Date(state.lastSync).toLocaleTimeString() : '';
  }

  function renderChips() {
    const chips = $('categoryChips');
    chips.hidden = !state.settings.categories;
    if (!state.settings.categories) return;
    const counts = { all: state.messages.length };
    state.messages.forEach((message) => {
      counts[message.category] = (counts[message.category] || 0) + 1;
    });
    const order = ['all', 'code', 'security', 'billing', 'social', 'promo', 'other'];
    chips.innerHTML = order
      .filter((key) => key === 'all' || counts[key])
      .map((key) => `<button class="chip" type="button" role="tab" data-filter="${key}"
        aria-selected="${state.filter === key}">${esc(t(key))}<span class="count">${counts[key] || 0}</span></button>`)
      .join('');
  }

  function visibleMessages() {
    const needle = state.search.trim().toLowerCase();
    return state.messages.filter((message) => {
      if (state.filter !== 'all' && message.category !== state.filter) return false;
      if (!needle) return true;
      const haystack = `${message.subject || ''} ${message.intro || ''} ${(message.from && message.from.name) || ''} ${(message.from && message.from.address) || ''} ${message.category}`.toLowerCase();
      return haystack.includes(needle);
    });
  }

  function renderInbox() {
    const list = $('inboxList');
    const rows = visibleMessages();
    const empty = $('emptyState');
    if (!state.messages.length) {
      list.innerHTML = '';
      empty.hidden = false;
    } else if (!rows.length) {
      list.innerHTML = '';
      empty.hidden = false;
      empty.querySelector('h2').textContent = t('noResults');
    } else {
      empty.hidden = true;
      empty.querySelector('h2').textContent = t('emptyTitle');
      list.innerHTML = rows.map((message) => {
        const from = message.from || {};
        const name = from.name || from.address || '';
        const initial = (name || '?').trim().charAt(0).toUpperCase();
        return `<li>
          <button class="mail-row ${message.seen ? '' : 'unread'}" type="button" data-id="${esc(message.id)}">
            <span class="avatar" aria-hidden="true">${esc(initial)}</span>
            <span class="mail-main">
              <span class="mail-top">
                <span class="mail-sender">${esc(name)}</span>
                ${state.settings.categories ? `<span class="code-chip" style="font-family:inherit;font-weight:600;font-size:.7rem">${esc(t(message.category))}</span>` : ''}
              </span>
              <span class="mail-subject">${esc(message.subject || '(no subject)')}</span>
              <span class="mail-intro">${esc(message.intro || '')}</span>
            </span>
            <span class="mail-side">
              <span class="mail-time">${esc(relativeTime(message.createdAt))}</span>
              ${message.code ? `<span class="code-chip">${esc(message.code)}<button type="button" data-copy="${esc(message.code)}" aria-label="${esc(t('copy'))}">⧉</button></span>` : ''}
              ${message.hasAttachments ? `<span class="badge-attach">📎</span>` : ''}
              ${message.seen ? '' : '<span class="unread-dot" aria-hidden="true"></span>'}
            </span>
          </button>
        </li>`;
      }).join('');
    }
    renderAddress();
    renderChips();
  }

  function renderAccounts() {
    const account = activeAccount();
    const rows = state.accounts.map((entry) => `
      <li class="account-row ${entry.id === state.activeId ? 'active' : ''}">
        <button class="select" type="button" data-account="${esc(entry.id)}">
          <div class="addr">${esc(entry.address)}</div>
          <div class="meta">${entry.id === state.activeId ? t('active') : ''}</div>
        </button>
        ${entry.unread ? `<span class="unread-badge">${entry.unread}</span>` : ''}
        <button class="remove" type="button" data-remove="${esc(entry.id)}" aria-label="${esc(t('delete'))}">🗑</button>
      </li>`).join('');
    $('accountList').innerHTML = rows || `<li class="fine">${esc(t('noAccounts'))}</li>`;
    $('manageList').innerHTML = rows || `<li class="fine">${esc(t('noAccounts'))}</li>`;
    if (!account) $('addressText').textContent = '—';
  }

  function renderSettings() {
    $('autoRefresh').checked = Boolean(state.settings.autoRefresh);
    $('autoCopy').checked = Boolean(state.settings.autoCopy);
    $('showCategories').checked = Boolean(state.settings.categories);
    $('autoDelete').value = String(state.settings.autoDelete || 0);
  }

  /* ------------------------------------------------------------------- boot */
  async function loadBuild() {
    try {
      const response = await fetch('build.json', { cache: 'no-store' });
      if (response.ok) state.build = { ...state.build, ...(await response.json()) };
    } catch (error) {
      // running from the source tree without a build manifest is fine
    }
    const version = document.querySelector('meta[name="build-version"]');
    if (version && version.content && !version.content.includes('__')) state.build.version = version.content;
    $('apkLink').href = state.build.apkUrl || '/downloads/android/latest.apk';
    $('apkMeta').textContent = state.build.version ? `APK ${state.build.version}` : 'APK';
  }

  async function checkBackend() {
    try {
      const response = await fetch(`${state.build.apiBase}/backend`, { cache: 'no-store' });
      const data = await response.json();
      $('backendState').textContent = data.running ? t('backendOnline') : t('backendOffline');
    } catch (error) {
      $('backendState').textContent = t('backendOffline');
    }
  }

  function scheduleRefresh() {
    if (state.timer) clearInterval(state.timer);
    if (!state.settings.autoRefresh) return;
    state.timer = setInterval(() => {
      if (document.hidden) return;
      refreshInbox(false);
    }, REFRESH_MS);
  }

  function bindEvents() {
    $('themeToggle').addEventListener('click', () => {
      const order = ['auto', 'light', 'dark'];
      const next = order[(order.indexOf(state.settings.theme) + 1) % order.length];
      state.settings.theme = next;
      applyTheme();
      store();
      toast(`${t('theme')}: ${next}`);
    });

    $('langToggle').addEventListener('click', () => {
      const order = ['ar', 'en', 'ru'];
      state.settings.lang = order[(order.indexOf(state.settings.lang) + 1) % order.length];
      applyLanguage();
      store();
    });

    $('menuToggle').addEventListener('click', () => {
      const open = $('sidePanel').classList.toggle('open');
      $('menuToggle').setAttribute('aria-expanded', String(open));
    });

    $('copyAddress').addEventListener('click', () => {
      const account = activeAccount();
      if (account) copyText(account.address);
    });

    $('qrAddress').addEventListener('click', () => {
      const account = activeAccount();
      if (!account) return;
      $('qrAddressText').textContent = account.address;
      $('qrBox').innerHTML = `<img alt="QR ${esc(account.address)}" src="${esc(state.build.apiBase)}/qr?data=${encodeURIComponent(account.address)}">`;
      $('qrDialog').showModal();
    });
    $('closeQr').addEventListener('click', () => $('qrDialog').close());
    $('qrCopy').addEventListener('click', () => {
      const account = activeAccount();
      if (account) copyText(account.address);
    });
    $('qrShare').addEventListener('click', async () => {
      const account = activeAccount();
      if (!account) return;
      try {
        if (navigator.share) {
          await navigator.share({ title: t('brand'), text: account.address });
        } else {
          await copyText(account.address);
        }
      } catch (error) {
        toast(t('shareFailed'), 'error');
      }
    });

    $('newAddress').addEventListener('click', () => createAccount());

    $('customAddress').addEventListener('click', async () => {
      const domains = await loadDomains();
      $('customDomain').innerHTML = domains.map((domain) => `<option value="${esc(domain)}">${esc(domain)}</option>`).join('');
      $('customName').value = '';
      updatePreview();
      $('customDialog').showModal();
      $('customName').focus();
    });
    $('customName').addEventListener('input', updatePreview);
    $('customDomain').addEventListener('change', updatePreview);
    $('customForm').addEventListener('submit', async (event) => {
      event.preventDefault();
      const name = $('customName').value.trim();
      const domain = $('customDomain').value;
      if (!/^[a-zA-Z0-9._-]{3,24}$/.test(name)) {
        toast(t('invalidName'), 'error');
        return;
      }
      $('customDialog').close();
      await createAccount(name, domain);
    });

    $('refreshButton').addEventListener('click', () => refreshInbox(true));
    $('emptyRefresh').addEventListener('click', () => refreshInbox(true));
    $('searchInput').addEventListener('input', (event) => {
      state.search = event.target.value;
      renderInbox();
    });

    $('inboxList').addEventListener('click', (event) => {
      const copyButton = event.target.closest('[data-copy]');
      if (copyButton) {
        event.stopPropagation();
        copyText(copyButton.dataset.copy);
        return;
      }
      const row = event.target.closest('.mail-row');
      if (!row) return;
      const message = state.messages.find((entry) => entry.id === row.dataset.id);
      if (message) openMessage(message);
    });

    $('categoryChips').addEventListener('click', (event) => {
      const chip = event.target.closest('[data-filter]');
      if (!chip) return;
      state.filter = chip.dataset.filter;
      renderInbox();
    });

    const accountClick = (event) => {
      const select = event.target.closest('[data-account]');
      if (select) {
        const account = state.accounts.find((entry) => entry.id === select.dataset.account);
        if (account) activateAccount(account);
        $('accountsDialog').close();
        $('sidePanel').classList.remove('open');
        return;
      }
      const remove = event.target.closest('[data-remove]');
      if (remove) {
        const account = state.accounts.find((entry) => entry.id === remove.dataset.remove);
        if (account) removeAccount(account);
      }
    };
    $('accountList').addEventListener('click', accountClick);
    $('manageList').addEventListener('click', accountClick);

    $('manageAccounts').addEventListener('click', () => $('accountsDialog').showModal());
    $('closeAccounts').addEventListener('click', () => $('accountsDialog').close());
    $('addAccount').addEventListener('click', () => createAccount());

    $('closeMessage').addEventListener('click', () => $('messageDialog').close());
    $('copyMessageCode').addEventListener('click', () => {
      const code = $('messageCodeCard').dataset.code;
      if (code) copyText(code);
    });

    ['autoRefresh', 'autoCopy', 'showCategories'].forEach((key) => {
      $(key).addEventListener('change', (event) => {
        state.settings[key] = event.target.checked;
        store();
        if (key === 'autoRefresh') scheduleRefresh();
        renderInbox();
      });
    });
    $('autoDelete').addEventListener('change', (event) => {
      state.settings.autoDelete = Number(event.target.value);
      store();
      pruneOldMessages();
    });

    $('backupExport').addEventListener('click', () => {
      const payload = {
        app: 'TempMailPro',
        kind: 'web-backup',
        version: 1,
        exportedAt: new Date().toISOString(),
        accounts: state.accounts.map(({ token, ...rest }) => rest),
        settings: state.settings
      };
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = `tempmailpro-backup-${new Date().toISOString().slice(0, 10)}.json`;
      anchor.click();
      setTimeout(() => URL.revokeObjectURL(url), 4000);
    });

    $('backupImport').addEventListener('change', async (event) => {
      const file = event.target.files && event.target.files[0];
      if (!file) return;
      try {
        const payload = JSON.parse(await file.text());
        if (!Array.isArray(payload.accounts)) throw new Error('invalid');
        const known = new Set(state.accounts.map((entry) => entry.address));
        payload.accounts
          .filter((entry) => entry.address && entry.password && !known.has(entry.address))
          .slice(0, MAX_ACCOUNTS - state.accounts.length)
          .forEach((entry) => state.accounts.push({ ...entry, token: null, unread: 0 }));
        if (payload.settings) Object.assign(state.settings, payload.settings);
        store();
        renderSettings();
        applyLanguage();
        applyTheme();
        renderAccounts();
        if (!state.activeId && state.accounts[0]) await activateAccount(state.accounts[0]);
        toast(t('imported'));
      } catch (error) {
        toast(t('importFailed'), 'error');
      } finally {
        event.target.value = '';
      }
    });

    document.addEventListener('visibilitychange', () => {
      if (!document.hidden && state.settings.autoRefresh) refreshInbox(false);
    });
    window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', applyTheme);
  }

  function updatePreview() {
    const name = $('customName').value.trim() || 'your-name';
    const domain = $('customDomain').value || 'domain';
    $('customPreview').textContent = `${name}@${domain}`.toLowerCase();
  }

  async function boot() {
    restore();
    applyTheme();
    applyLanguage();
    renderSettings();
    bindEvents();
    await loadBuild();
    await checkBackend();
    setInterval(checkBackend, 60000);

    if (!state.accounts.length) {
      await createAccount();
    } else {
      const account = activeAccount() || state.accounts[0];
      state.activeId = account.id;
      state.token = account.token || null;
      renderAddress();
      renderAccounts();
      await refreshInbox(true);
    }
    scheduleRefresh();
    // attach token-aware download handling to any attachment rendered later
    const observer = new MutationObserver(() => {
      document.querySelectorAll('.attachment a').forEach(downloadAttachment);
    });
    observer.observe($('messageAttachments'), { childList: true });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
