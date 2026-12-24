(() => {
  'use strict';

  const STORAGE_KEY = 'tempmailpro.web.v2';
  const DOMAINS_KEY = 'tempmailpro.domains.v3';
  const DOMAIN_RE = /^(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/;
  const RETIRED_DOMAINS = new Set(['mail.tm', 'punkproof.com', 'deltajohnsons.com', 'telegmail.com', 'wireconnected.com', 'laafd.com', 'tidissajiiu.com', 'bltiwd.com', 'ozelgun.com']);
  const FALLBACK_DOMAINS = ['tempm.email', 'linshi.xyz', 'guerrillamail.com', 'grr.la', 'sharklasers.com', 'guerrillamailblock.com', 'guerrillamail.net', 'guerrillamail.org', 'guerrillamail.biz', 'guerrillamail.de', 'spam4.me', 'pokemail.net', 'guerrillamail.info'];
  const CLEAN_DOMAINS = new Set(['tempm.email', 'linshi.xyz']);
  const DOMAINS_TTL = 10 * 60 * 1000;
  const MAX_ACCOUNTS = 5;
  const REFRESH_MS = 15000;
  const REQUEST_TIMEOUT = 15000;
  const $ = (id) => document.getElementById(id);

  const I18N = {
    ar: {
      brand: 'بريد مؤقّت برو', brandSub: 'نسخة الويب', skip: 'تجاوز إلى الصندوق',
      theme: 'تبديل المظهر', menu: 'القائمة', language: 'اللغة', close: 'إغلاق',
      currentAddress: 'العنوان الحالي', inbox: 'صندوق الوارد', sidePanel: 'لوحة جانبية', categories: 'التصنيفات', messageContent: 'محتوى الرسالة',
      ready: 'جاهز', active: 'نشط', expired: 'منتهي',
      copy: 'نسخ', qr: 'QR', qrTitle: 'رمز QR', custom: 'تخصيص', newAddress: 'عنوان جديد',
      unread: 'غير مقروءة', total: 'الإجمالي', domain: 'النطاق', search: 'بحث في الرسائل',
      refresh: 'تحديث', refreshNow: 'تحديث الآن', loading: 'جارٍ التحديث…',
      emptyTitle: 'لا رسائل بعد',
      emptyBody: 'استخدم العنوان أعلاه في أي نموذج تسجيل، وستظهر رسالة التحقق هنا تلقائيًا.',
      noResults: 'لا نتائج مطابقة',
      noUnreadTitle: 'لا رسائل غير مقروءة',
      noUnreadBody: 'كل رسائلك مقروءة حاليًا. اختر «الكل» لعرضها، أو انتظر وصول رسالة جديدة.',
      errorTitle: 'تعذّر التحديث', retry: 'إعادة المحاولة',
      addresses: 'عناوينك', manage: 'إدارة', addAddress: 'إضافة عنوان', noAccounts: 'لا عناوين محفوظة بعد',
      settings: 'الإعدادات', autoRefresh: 'تحديث تلقائي كل ١٥ ثانية', autoCopy: 'نسخ رمز التحقق عند الفتح',
      showCategories: 'إظهار التصنيفات', autoDelete: 'حذف تلقائي', off: 'معطّل', hour1: 'ساعة',
      day1: '٢٤ ساعة', week1: '٧ أيام', export: 'تصدير نسخة', import: 'استيراد',
      privacy: 'الرسائل تصل مباشرة إلى متصفحك عبر واجهة الوسيط — بلا إعلانات ولا تحليلات ولا حساب.',
      verificationCode: 'رمز التحقق', from: 'من', to: 'إلى', date: 'التاريخ', share: 'مشاركة',
      customTitle: 'عنوان تخصيصي', customSub: 'اختر الاسم والنطاق قبل الإنشاء', username: 'اسم المستخدم',
      create: 'إنشاء', manageTitle: 'إدارة العناوين', manageSub: 'حتى خمسة عناوين محفوظة على هذا المتصفح',
      copied: 'تم النسخ', copyFailed: 'تعذّر النسخ', created: 'تم إنشاء عنوان جديد', fallbackAddress: 'العنوان المطلوب غير متاح؛ أنشأنا بديلاً على المزود {provider}',
      installApp: 'تثبيت كتطبيق', installed: 'تم تثبيت التطبيق', version: 'الإصدار',
      offlineBanner: 'أنت غير متصل — سيعود التحديث تلقائيًا عند عودة الشبكة.',
      offline: 'لا يوجد اتصال بالإنترنت.', backOnline: 'عاد الاتصال',
      updateReady: 'تحديث جديد جاهز', reload: 'إعادة التحميل',
      synced: 'تم التحديث — {count} رسالة', results: 'النتائج: {count}',
      noResultsBody: 'جرّب كلمة أخرى أو امسح البحث لعرض كل الرسائل.', clearFilters: 'مسح البحث',
      importTooLarge: 'ملف النسخة كبير جدًا (الحد 2 ميغابايت).',
      imagesBlocked: 'الصور البعيدة محجوبة لحماية خصوصيتك.',
      createFailed: 'تعذّر إنشاء العنوان', deleted: 'تم حذف العنوان', delete: 'حذف',
      confirmDelete: 'حذف هذا العنوان وكل رسائله؟',
      maxAccounts: 'الحد خمسة عناوين — احذف عنوانًا أولًا',
      invalidName: 'اسم غير صالح: ٣ إلى ٢٤ حرفًا لاتينيًا أو رقمًا أو . _ -',
      rateLimited: 'المزوّد يطلب التمهّل، سأعيد المحاولة تلقائيًا',
      networkError: 'تعذّر الاتصال بالخدمة. تحقّق من الشبكة ثم أعد المحاولة.',
      gone: 'هذه الرسالة لم تعد موجودة', attachments: 'المرفقات', download: 'تنزيل',
      attachmentUnavailable: 'المزوّد الحالي لا يسمح بتنزيل هذا المرفق عبر واجهته.',
      imported: 'تم استيراد النسخة', importFailed: 'ملف النسخة غير صالح', shareFailed: 'تعذّرت المشاركة',
      all: 'الكل', code: 'رمز', security: 'أمان', billing: 'فواتير', social: 'تواصل', promo: 'عروض', other: 'أخرى',
      justNow: 'الآن', minutesAgo: 'د', hoursAgo: 'س', daysAgo: 'ي',
      providerGuerrilla: 'مزوّد متوافق', providerMailtm: 'Mail.tm', providerCustom: 'نطاقك المخصص', providerLinshi: 'Linshi'
    },
    en: {
      brand: 'TempMail Pro', brandSub: 'Web edition', skip: 'Skip to inbox',
      theme: 'Toggle theme', menu: 'Menu', language: 'Language', close: 'Close',
      currentAddress: 'Current address', inbox: 'Inbox', sidePanel: 'Side panel', categories: 'Categories', messageContent: 'Message content',
      ready: 'Ready', active: 'Active', expired: 'Expired',
      copy: 'Copy', qr: 'QR', qrTitle: 'QR code', custom: 'Customize', newAddress: 'New address',
      unread: 'Unread', total: 'Total', domain: 'Domain', search: 'Search messages',
      refresh: 'Refresh', refreshNow: 'Refresh now', loading: 'Refreshing…',
      emptyTitle: 'No messages yet',
      emptyBody: 'Use the address above in any sign-up form and the verification mail will land here automatically.',
      noResults: 'No matching messages',
      noUnreadTitle: 'No unread messages',
      noUnreadBody: 'Everything is read. Choose All to see your inbox, or wait for a new message.',
      errorTitle: 'Could not refresh', retry: 'Retry',
      addresses: 'Your addresses', manage: 'Manage', addAddress: 'Add address', noAccounts: 'No saved addresses yet',
      settings: 'Settings', autoRefresh: 'Auto-refresh every 15s', autoCopy: 'Copy verification code when opened',
      showCategories: 'Show categories', autoDelete: 'Auto-delete', off: 'Off', hour1: '1 hour',
      day1: '24 hours', week1: '7 days', export: 'Export backup', import: 'Import',
      privacy: 'Messages arrive straight in your browser through the proxy API — no ads, no analytics, no account.',
      verificationCode: 'Verification code', from: 'From', to: 'To', date: 'Date', share: 'Share',
      customTitle: 'Custom address', customSub: 'Pick the name and domain before creating', username: 'Username',
      create: 'Create', manageTitle: 'Manage addresses', manageSub: 'Up to five addresses saved in this browser',
      copied: 'Copied', copyFailed: 'Copy failed', created: 'New address created', fallbackAddress: 'The requested address was unavailable; a fallback was created on {provider}',
      installApp: 'Install app', installed: 'App installed', version: 'Version',
      offlineBanner: 'You are offline — refreshing resumes automatically when the connection returns.',
      offline: 'You are offline.', backOnline: 'Back online',
      updateReady: 'A new version is ready', reload: 'Reload',
      synced: 'Updated — {count} messages', results: 'Results: {count}',
      noResultsBody: 'Try another word or clear the search to see all messages.', clearFilters: 'Clear search',
      importTooLarge: 'Backup file is too large (2 MB limit).',
      imagesBlocked: 'Remote images are blocked to protect your privacy.',
      createFailed: 'Could not create the address', deleted: 'Address deleted', delete: 'Delete',
      confirmDelete: 'Delete this address and all its messages?',
      maxAccounts: 'Five addresses is the limit — remove one first',
      invalidName: 'Invalid name: 3–24 latin letters, digits or . _ -',
      rateLimited: 'The provider asked us to slow down; retrying automatically',
      networkError: 'Cannot reach the service. Check your connection and retry.',
      gone: 'This message is gone', attachments: 'Attachments', download: 'Download',
      attachmentUnavailable: 'The current provider does not expose this attachment through its API.',
      imported: 'Backup imported', importFailed: 'Invalid backup file', shareFailed: 'Sharing failed',
      all: 'All', code: 'Code', security: 'Security', billing: 'Billing', social: 'Social', promo: 'Offers', other: 'Other',
      justNow: 'now', minutesAgo: 'm', hoursAgo: 'h', daysAgo: 'd',
      providerGuerrilla: 'مزوّد متوافق', providerMailtm: 'Mail.tm', providerCustom: 'نطاقك المخصص', providerLinshi: 'Linshi'
    },
    ru: {
      brand: 'TempMail Pro', brandSub: 'Веб-версия', skip: 'Перейти к входящим',
      theme: 'Сменить тему', menu: 'Меню', language: 'Язык', close: 'Закрыть',
      currentAddress: 'Текущий адрес', inbox: 'Входящие', sidePanel: 'Боковая панель', categories: 'Категории', messageContent: 'Содержимое письма',
      ready: 'Готово', active: 'Активен', expired: 'Истёк',
      copy: 'Копировать', qr: 'QR', qrTitle: 'QR-код', custom: 'Настроить', newAddress: 'Новый адрес',
      unread: 'Непрочитанные', total: 'Всего', domain: 'Домен', search: 'Поиск писем',
      refresh: 'Обновить', refreshNow: 'Обновить сейчас', loading: 'Обновление…',
      emptyTitle: 'Писем пока нет',
      emptyBody: 'Укажите адрес выше в любой форме регистрации — письмо с кодом появится здесь автоматически.',
      noResults: 'Ничего не найдено',
      noUnreadTitle: 'Нет непрочитанных писем',
      noUnreadBody: 'Все письма прочитаны. Выберите «Все», чтобы увидеть ящик, или дождитесь нового письма.',
      errorTitle: 'Не удалось обновить', retry: 'Повторить',
      addresses: 'Ваши адреса', manage: 'Управление', addAddress: 'Добавить адрес', noAccounts: 'Сохранённых адресов нет',
      settings: 'Настройки', autoRefresh: 'Автообновление каждые 15 с', autoCopy: 'Копировать код при открытии',
      showCategories: 'Показывать категории', autoDelete: 'Автоудаление', off: 'Выкл', hour1: '1 час',
      day1: '24 часа', week1: '7 дней', export: 'Экспорт копии', import: 'Импорт',
      privacy: 'Письма приходят прямо в браузер через прокси-API — без рекламы, аналитики и аккаунта.',
      verificationCode: 'Код подтверждения', from: 'От', to: 'Кому', date: 'Дата', share: 'Поделиться',
      customTitle: 'Свой адрес', customSub: 'Выберите имя и домен перед созданием', username: 'Имя',
      create: 'Создать', manageTitle: 'Управление адресами', manageSub: 'До пяти адресов в этом браузере',
      copied: 'Скопировано', copyFailed: 'Не удалось скопировать', created: 'Адрес создан',
      installApp: 'Установить приложение', installed: 'Приложение установлено', version: 'Версия',
      offlineBanner: 'Нет подключения — обновление возобновится автоматически при восстановлении сети.',
      offline: 'Нет подключения к интернету.', backOnline: 'Соединение восстановлено',
      updateReady: 'Доступно обновление', reload: 'Перезагрузить',
      synced: 'Обновлено — {count} писем', results: 'Результатов: {count}',
      noResultsBody: 'Попробуйте другое слово или сбросьте поиск.', clearFilters: 'Сбросить поиск',
      importTooLarge: 'Файл копии слишком большой (лимит 2 МБ).',
      imagesBlocked: 'Удалённые изображения заблокированы для защиты приватности.',
      createFailed: 'Не удалось создать адрес', deleted: 'Адрес удалён', delete: 'Удалить',
      confirmDelete: 'Удалить адрес и все его письма?',
      maxAccounts: 'Лимит — пять адресов, удалите один',
      invalidName: 'Недопустимое имя: 3–24 латинских символа, цифры или . _ -',
      rateLimited: 'Провайдер просит подождать; повторю автоматически',
      networkError: 'Сервис недоступен. Проверьте сеть и повторите.',
      gone: 'Письмо больше не существует', attachments: 'Вложения', download: 'Скачать',
      attachmentUnavailable: 'Текущий провайдер не отдаёт это вложение через API.',
      imported: 'Копия импортирована', importFailed: 'Неверный файл копии', shareFailed: 'Не удалось поделиться',
      all: 'Все', code: 'Код', security: 'Безопасность', billing: 'Счета', social: 'Соцсети', promo: 'Предложения', other: 'Другое',
      justNow: 'сейчас', minutesAgo: 'м', hoursAgo: 'ч', daysAgo: 'д',
      providerGuerrilla: 'مزوّد متوافق', providerMailtm: 'Mail.tm', providerCustom: 'نطاقك المخصص', providerLinshi: 'Linshi'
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
    build: { apiBase: '/api/v1' },
    accounts: [],
    activeId: null,
    messages: [],
    token: null,
    domains: [],
    domainStatus: {},
    domainScores: {},
    domainSources: {},
    filter: 'all',
    search: '',
    loading: false,
    pending: false,
    lastSync: 0,
    seq: 0,
    timer: null,
    currentAttachments: [],
    settings: {
      lang: 'ar',
      theme: window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light',
      autoRefresh: true, autoCopy: true, categories: true, autoDelete: 0
    }
  };

  /* ------------------------------------------------------------------ utils */
  const t = (key) => (I18N[state.settings.lang] || I18N.ar)[key] || I18N.en[key] || key;

  const esc = (value) => String(value == null ? '' : value).replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  })[c]);

  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  function toast(message, kind, action) {
    const node = document.createElement('div');
    node.className = 'toast' + (kind === 'error' ? ' is-error' : '');
    const text = document.createElement('span');
    text.textContent = message;
    node.appendChild(text);
    if (action && action.label) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'toast-action';
      button.textContent = action.label;
      button.addEventListener('click', () => {
        node.remove();
        action.run();
      });
      node.appendChild(button);
    }
    $('toasts').appendChild(node);
    const timer = setTimeout(() => node.remove(), action ? 8000 : 3200);
    node.addEventListener('click', (event) => {
      if (event.target === node) {
        clearTimeout(timer);
        node.remove();
      }
    });
  }

  function announce(message) {
    const node = $('liveStatus');
    if (!node) return;
    node.textContent = '';
    setTimeout(() => { node.textContent = message; }, 40);
  }

  function openDialog(dialog, trigger) {
    dialog._restoreFocus = trigger || document.activeElement;
    dialog._restoreId = trigger && trigger.dataset ? trigger.dataset.id : null;
    dialog.showModal();
  }

  function setBusy(on) {
    const panel = document.querySelector('.inbox-panel');
    if (panel) panel.setAttribute('aria-busy', String(on));
    $('refreshButton').setAttribute('aria-busy', String(on));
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
    const minutes = Math.floor(Math.max(0, Date.now() - stamp) / 60000);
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
    const patterns = [
      /\b(\d{6})\b/,
      /\b(\d{4,8})\b/,
      /\b([A-Z0-9]{4,8}-[A-Z0-9]{4,8})\b/,
      /\b([A-Z]{2,6}\d{2,6})\b/
    ];
    for (const pattern of patterns) {
      const match = text.match(pattern);
      if (match) return match[1];
    }
    return '';
  }

  const PROVIDER_LABELS = {
    'tempm.email': 'tempm.email',
    tempfastmail: 'Temp Fast Mail',
    dropmail: 'DropMail',
    'mail.tm': 'Mail.tm',
    'mail.gw': 'Mail.gw',
    'tempmail.lol': 'TempMail.lol',
    'temp-mail.plus': 'Temp-Mail.plus',
    tempinboxtool: 'TempInboxTool',
    yelmail: 'YelMail',
    'tempmail.fish': 'TempMail.fish',
    mailsac: 'Mailsac',
    mailslurp: 'MailSlurp',
    'temp-mail.org': 'Temp-Mail.org',
    linshi: 'Linshi',
    guerrilla: 'Guerrilla Mail',
    custom: 'Custom domain'
  };

  function providerFromToken(token, fallback) {
    if (token && token.startsWith('guerrilla:')) return 'guerrilla';
    if (token && token.startsWith('custom:')) return 'custom';
    if (token && token.startsWith('linshi:')) return 'linshi';
    if (token && token.startsWith('mp.')) {
      const rest = token.slice(3);
      const match = Object.keys(PROVIDER_LABELS)
        .sort((left, right) => right.length - left.length)
        .find((id) => rest.startsWith(`${id}.`));
      if (match) return match;
    }
    return fallback || 'guerrilla';
  }

  function providerName(account) {
    const provider = account ? providerFromToken(account.token, account.provider) : 'guerrilla';
    if (provider === 'guerrilla') return t('providerGuerrilla');
    if (provider === 'custom') return t('providerCustom');
    if (provider === 'linshi') return t('providerLinshi');
    if (provider === 'mail.tm' || provider === 'mail.gw') return t('providerMailtm');
    return PROVIDER_LABELS[provider] || provider || t('providerMailtm');
  }

  function addressSizeClass(length) {
    if (length <= 26) return 'size-lg';
    if (length <= 40) return 'size-md';
    return 'size-sm';
  }

  /* -------------------------------------------------------------- persistence */
  function store() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify({
        accounts: state.accounts.map(({ unread, ...rest }) => rest),
        activeId: state.activeId,
        settings: state.settings
      }));
    } catch (error) {
      // storage may be full or blocked; the session still works in memory
    }
  }

  function restore() {
    try {
      const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}');
      if (Array.isArray(saved.accounts)) {
        state.accounts = saved.accounts
          .filter((entry) => entry && entry.address && entry.password)
          .slice(0, MAX_ACCOUNTS)
          .map((entry) => ({ ...entry, unread: 0, provider: providerFromToken(entry.token, entry.provider) }));
      }
      if (saved.activeId) state.activeId = saved.activeId;
      if (saved.settings && typeof saved.settings === 'object') {
        Object.assign(state.settings, saved.settings);
      }
    } catch (error) {
      // corrupt storage should never block the app
    }
    if (!['ar', 'en', 'ru'].includes(state.settings.lang)) state.settings.lang = 'ar';
    if (!['light', 'dark'].includes(state.settings.theme)) {
      state.settings.theme = window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
    }
    if (!state.accounts.some((entry) => entry.id === state.activeId)) {
      state.activeId = state.accounts[0] ? state.accounts[0].id : null;
    }
  }

  function normalizeDomain(value) {
    const domain = String(value == null ? '' : value).trim().toLowerCase().replace(/\.$/, '');
    if (!DOMAIN_RE.test(domain) || RETIRED_DOMAINS.has(domain)) return '';
    return domain;
  }

  function uniqueDomains(values) {
    const seen = new Set();
    const result = [];
    (values || []).forEach((value) => {
      const domain = normalizeDomain(typeof value === 'string' ? value : value && value.domain);
      if (domain && !seen.has(domain)) {
        seen.add(domain);
        result.push(domain);
      }
    });
    return result;
  }

  function readDomainCache() {
    const empty = { domains: [], at: 0 };
    for (const key of [DOMAINS_KEY, 'tempmailpro.domains.v2']) {
      try {
        const raw = localStorage.getItem(key);
        if (!raw) continue;
        const payload = JSON.parse(raw);
        const list = Array.isArray(payload) ? payload : payload && Array.isArray(payload.domains) ? payload.domains : [];
        const at = !Array.isArray(payload) && Number.isFinite(payload.at) ? payload.at : 0;
        const domains = uniqueDomains(list);
        if (domains.length) return { domains, at };
      } catch (error) {
        // try the next cache key; corrupt storage must never block the app
      }
    }
    return empty;
  }

  function writeDomainCache(domains) {
    try {
      localStorage.setItem(DOMAINS_KEY, JSON.stringify({ at: Date.now(), domains }));
    } catch (error) {
      // storage may be blocked; the in-memory list still works
    }
  }

  function domainPriority(domain) {
    if (CLEAN_DOMAINS.has(domain)) return 0;
    const source = state.domainSources && state.domainSources[domain];
    return source === 'custom' || source === 'linshi' || source === 'tempm.email' || source === 'tempfastmail' ? 0 : 1;
  }

  function domainRank(record) {
    if (!record) return 4;
    if (record.quarantined === true || record.status === 'quarantined') return 4;
    if (record.healthy === true || record.status === 'healthy') return 0;
    if (record.status === 'degraded') return 2;
    if (record.status === 'unreachable' || record.isActive === false) return 4;
    return 1;
  }

  function shuffle(values) {
    const copy = values.slice();
    for (let index = copy.length - 1; index > 0; index -= 1) {
      const swap = Math.floor(Math.random() * (index + 1));
      [copy[index], copy[swap]] = [copy[swap], copy[index]];
    }
    return copy;
  }

  /* -------------------------------------------------------------------- API */
  class ApiError extends Error {
    constructor(status, body) {
      super(`HTTP ${status}`);
      this.status = status;
      this.body = body;
    }
  }

  function retryDelay(response, attempt) {
    const header = response && response.headers.get('Retry-After');
    const seconds = header ? Number(header) : NaN;
    if (Number.isFinite(seconds) && seconds > 0) return Math.min(seconds * 1000, 10000);
    return Math.min(600 * 2 ** attempt, 6000);
  }

  async function api(path, options = {}) {
    const { method = 'GET', token, body, retries = 2, contentType } = options;
    const url = `${state.build.apiBase}/mail/${path}`;
    const headers = { Accept: 'application/json' };
    if (token) headers.Authorization = `Bearer ${token}`;
    if (body !== undefined) headers['Content-Type'] = contentType || 'application/json';

    for (let attempt = 0; ; attempt += 1) {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT);
      try {
        const response = await fetch(url, {
          method,
          headers,
          signal: controller.signal,
          body: body === undefined ? undefined : JSON.stringify(body)
        });
        clearTimeout(timer);
        if (!response.ok) {
          const text = await response.text().catch(() => '');
          if ((response.status === 429 || response.status >= 500) && attempt < retries) {
            await sleep(retryDelay(response, attempt));
            continue;
          }
          throw new ApiError(response.status, text);
        }
        if (response.status === 204) return null;
        const text = await response.text();
        if (!text) return null;
        try {
          return JSON.parse(text);
        } catch (error) {
          throw new ApiError(response.status, text);
        }
      } catch (error) {
        clearTimeout(timer);
        if (error instanceof ApiError) throw error;
        if (attempt < retries) {
          await sleep(Math.min(600 * 2 ** attempt, 6000));
          continue;
        }
        throw new ApiError(0, error && error.name === 'AbortError' ? 'timeout' : 'network');
      }
    }
  }

  const members = (payload) => {
    if (Array.isArray(payload)) return payload;
    if (payload && Array.isArray(payload['hydra:member'])) return payload['hydra:member'];
    if (payload && Array.isArray(payload.member)) return payload.member;
    return [];
  };

  async function loadDomains(force = false) {
    const cached = readDomainCache();
    if (!force && state.domains.length) return state.domains;
    if (cached.domains.length && (!state.domains.length || force)) state.domains = cached.domains;
    try {
      const query = force ? 'domains?page=1&refresh=1' : 'domains?page=1';
      const payload = await api(query, { retries: 2 });
      const records = members(payload)
        .map((entry) => (typeof entry === 'string' ? { domain: entry } : entry || {}))
        .map((entry) => ({ ...entry, domain: normalizeDomain(entry.domain) }))
        .filter((entry) => entry.domain && entry.isActive !== false && entry.quarantined !== true)
        .sort((left, right) => domainRank(left) - domainRank(right) || (Number(right.score) || 0) - (Number(left.score) || 0));
      if (records.length) {
        state.domains = uniqueDomains(records);
        state.domainStatus = Object.fromEntries(records.map((entry) => [entry.domain, domainRank(entry)]));
        state.domainScores = Object.fromEntries(records.map((entry) => [entry.domain, Number(entry.score) || 0]));
        state.domainSources = Object.fromEntries(records.map((entry) => [entry.domain, entry.source]));
        writeDomainCache(state.domains);
      }
    } catch (error) {
      // The cached list keeps the form usable; the fallback list guarantees a
      // non-empty inventory even on a first visit while the API is down.
    }
    if (!state.domains.length) {
      state.domains = uniqueDomains([...cached.domains, ...FALLBACK_DOMAINS]);
    }
    return state.domains;
  }

  /* ---------------------------------------------------------------- accounts */
  const activeAccount = () => state.accounts.find((account) => account.id === state.activeId) || null;

  function randomName() {
    const alphabet = 'abcdefghijklmnopqrstuvwxyz0123456789';
    let out = 'user';
    for (let index = 0; index < 6; index += 1) {
      out += alphabet[Math.floor(Math.random() * alphabet.length)];
    }
    return out;
  }

  function randomPassword() {
    const alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#%';
    const bytes = new Uint8Array(24);
    window.crypto.getRandomValues(bytes);
    return Array.from(bytes, (byte) => alphabet[byte % alphabet.length]).join('');
  }

  async function ensureToken(account) {
    if (!account) throw new ApiError(401, 'no account');
    if (account.token) return account.token;
    const session = await api('token', {
      method: 'POST',
      retries: 1,
      body: { address: account.address, password: account.password }
    });
    if (!session || !session.token) throw new ApiError(401, 'no token');
    account.token = session.token;
    account.provider = providerFromToken(session.token, account.provider);
    store();
    return session.token;
  }

  async function createAccount(customName, customDomain) {
    if (state.accounts.length >= MAX_ACCOUNTS) {
      toast(t('maxAccounts'), 'error');
      return null;
    }
    if (customName && !/^[a-zA-Z0-9._-]{3,24}$/.test(customName)) {
      toast(t('invalidName'), 'error');
      return null;
    }
    const domains = await loadDomains(true);
    if (!domains.length) {
      showError(t('networkError'));
      return null;
    }
    const currentDomain = activeAccount()?.address.split('@').pop().toLowerCase() || '';
    const candidates = [];
    const addCandidate = (value) => {
      const domain = normalizeDomain(value);
      if (domain && !candidates.includes(domain)) candidates.push(domain);
    };
    addCandidate(customDomain);
    const clean = domains.filter((domain) => domainPriority(domain) === 0);
    const rest = domains.filter((domain) => domainPriority(domain) !== 0);
    clean.forEach(addCandidate);
    shuffle(rest.filter((domain) => domain !== currentDomain)).forEach(addCandidate);
    shuffle(rest).forEach(addCandidate);

    let lastError = null;
    const attempts = Math.min(Math.max(candidates.length * 2, 1), 8);
    for (let index = 0; index < attempts; index += 1) {
      const domain = candidates[index % candidates.length];
      const name = customName || randomName();
      const address = `${name}@${domain}`.toLowerCase();
      const password = randomPassword();
      try {
        const created = await api('accounts', { method: 'POST', retries: 0, body: { address, password } });
        const session = await api('token', {
          method: 'POST',
          retries: 1,
          body: { address: created.address || address, password }
        });
        const account = {
          id: created.id || created.address || address,
          address: created.address || address,
          password,
          token: session.token,
          provider: created.provider || providerFromToken(session.token),
          createdAt: Date.now(),
          unread: 0
        };
        state.accounts = [account, ...state.accounts].slice(0, MAX_ACCOUNTS);
        state.activeId = account.id;
        store();
        renderAccounts();
        await activateAccount(account);
        toast(t('created'));
        if (created.fallback) {
          toast(t('fallbackAddress').replace('{provider}', providerName(account)), 'info');
        }
        return account;
      } catch (error) {
        lastError = error;
        // A rejected domain should never block the whole creation flow: rotate
        // to the next healthy domain. Rate limits and offline errors do not
        // benefit from rotation.
        if (error.status === 429 || error.status === 0) break;
      }
    }
    showError(t('createFailed'));
    const status = lastError && lastError.status ? lastError.status : 'network';
    toast(`${t('createFailed')} (${status})`, 'error');
    return null;
  }

  async function activateAccount(account) {
    if (!account) return;
    state.activeId = account.id;
    state.token = account.token || null;
    state.messages = [];
    state.filter = 'all';
    state.search = '';
    $('searchInput').value = '';
    store();
    renderInbox();
    renderAddress();
    renderAccounts();
    renderProvider();
    hideError();
    await refreshInbox({ initial: true });
  }

  async function removeAccount(account) {
    if (!account || !window.confirm(t('confirmDelete'))) return;
    try {
      await api(`accounts/${account.id}`, { method: 'DELETE', token: account.token, retries: 1 });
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
    toast(t('deleted'));
    if (state.activeId) {
      const next = activeAccount();
      state.token = next.token || null;
      await activateAccount(next);
    } else {
      await createAccount();
    }
  }

  /* ------------------------------------------------------------------ inbox */
  function showSkeleton(on) {
    $('skeleton').hidden = !on;
    if (on) $('emptyState').hidden = true;
  }

  function showError(message) {
    $('errorText').textContent = message;
    $('errorState').hidden = false;
    $('emptyState').hidden = true;
    $('skeleton').hidden = true;
  }

  function hideError() {
    $('errorState').hidden = true;
  }

  async function refreshInbox({ initial = false } = {}) {
    const account = activeAccount();
    if (!account) {
      renderInbox();
      return;
    }
    if (state.loading) {
      state.pending = true;
      return;
    }

    const seq = ++state.seq;
    const previousCount = state.messages.length;
    let synced = false;
    state.loading = true;
    setBusy(true);
    $('refreshButton').classList.add('is-spinning');
    $('refreshButton').disabled = true;
    if (initial || !state.messages.length) showSkeleton(true);

    try {
      let token = await ensureToken(account);
      let payload;
      try {
        payload = await api('messages?page=1', { token });
      } catch (error) {
        if (error.status === 401) {
          account.token = null;
          store();
          token = await ensureToken(account);
          payload = await api('messages?page=1', { token });
        } else {
          throw error;
        }
      }
      if (seq !== state.seq) return;

      const seen = new Set();
      const next = [];
      for (const item of members(payload)) {
        if (!item || !item.id || seen.has(item.id)) continue;
        seen.add(item.id);
        next.push({ ...item, category: categoryOf(item), code: extractCode(item) });
      }
      next.sort((a, b) => new Date(b.createdAt || 0) - new Date(a.createdAt || 0));

      state.token = token;
      state.messages = next;
      synced = next.length !== previousCount;
      account.unread = next.filter((message) => !message.seen).length;
      account.provider = providerFromToken(token, account.provider);
      state.lastSync = Date.now();
      hideError();
      store();
      renderAddress();
      renderInbox();
      renderAccounts();
      renderProvider();
      await pruneOldMessages();
    } catch (error) {
      if (seq !== state.seq) return;
      if (error.status === 401) {
        account.token = null;
        store();
        state.messages = [];
        renderInbox();
        showError(t('expired'));
      } else if (error.status === 429) {
        showError(t('rateLimited'));
      } else if (!navigator.onLine) {
        showError(t('offline'));
      } else {
        showError(t('networkError'));
      }
    } finally {
      if (seq === state.seq) {
        state.loading = false;
        setBusy(false);
        showSkeleton(false);
        $('refreshButton').classList.remove('is-spinning');
        $('refreshButton').disabled = false;
        renderInbox();
        if (synced) announce(t('synced').replace('{count}', state.messages.length));
        if (state.pending) {
          state.pending = false;
          refreshInbox();
        }
      }
    }
  }

  async function pruneOldMessages() {
    const hours = Number(state.settings.autoDelete) || 0;
    if (!hours) return;
    const cutoff = Date.now() - hours * 3600000;
    const stale = state.messages
      .filter((message) => {
        const stamp = new Date(message.createdAt || 0).getTime();
        return stamp > 0 && stamp < cutoff;
      })
      .slice(0, 5);
    if (!stale.length) return;
    const token = state.token;
    for (const message of stale) {
      try {
        await api(`messages/${message.id}`, { method: 'DELETE', token, retries: 0 });
        state.messages = state.messages.filter((entry) => entry.id !== message.id);
      } catch (error) {
        break;
      }
    }
    renderInbox();
  }

  /* --------------------------------------------------------------- messages */
  async function openMessage(message, trigger) {
    const token = state.token;
    if (!token) return;
    try {
      let detail;
      try {
        detail = await api(`messages/${message.id}`, { token });
      } catch (error) {
        if (error.status === 401) {
          const account = activeAccount();
          account.token = null;
          token = await ensureToken(account);
          state.token = token;
          detail = await api(`messages/${message.id}`, { token });
        } else {
          throw error;
        }
      }
      if (!detail) throw new ApiError(404, 'empty');

      if (!message.seen) {
        message.seen = true;
        try {
          await api(`messages/${message.id}`, {
            method: 'PATCH',
            token,
            retries: 0,
            contentType: 'application/merge-patch+json',
            body: { seen: true }
          });
        } catch (error) {
          // read state is cosmetic; the message itself already loaded
        }
        renderInbox();
        renderAccounts();
        renderAddress();
      }
      showMessage(detail, trigger);
    } catch (error) {
      if (error.status === 404) {
        toast(t('gone'), 'error');
        state.messages = state.messages.filter((entry) => entry.id !== message.id);
        renderInbox();
      } else {
        toast(`${t('networkError')} (${error.status || 'network'})`, 'error');
      }
    }
  }

  function sanitizeHtml(html) {
    const doc = new DOMParser().parseFromString(html || '', 'text/html');
    doc.querySelectorAll('script,style,iframe,frame,frameset,object,embed,applet,form,input,button,textarea,select,link,meta,base,svg,math,template').forEach((node) => node.remove());
    doc.querySelectorAll('*').forEach((element) => {
      Array.from(element.attributes).forEach((attribute) => {
        const name = attribute.name.toLowerCase();
        const value = attribute.value || '';
        if (name.startsWith('on') || name === 'srcdoc' || name === 'formaction') {
          element.removeAttribute(attribute.name);
          return;
        }
        if ((name === 'href' || name === 'src' || name === 'action') && /^\s*(javascript|vbscript|data:text\/html)/i.test(value)) {
          element.removeAttribute(attribute.name);
          return;
        }
        if (name === 'style' && /(expression\s*\(|javascript:|url\s*\(\s*['"]?(?:https?:)?\/\/)/i.test(value)) {
          element.removeAttribute(attribute.name);
        }
      });
      if (element.tagName === 'IMG') {
        const src = element.getAttribute('src') || '';
        if (src && !/^(data:|cid:)/i.test(src)) element.removeAttribute('src');
        element.removeAttribute('srcset');
        element.removeAttribute('background');
      }
      if (element.tagName === 'A') {
        element.setAttribute('target', '_blank');
        element.setAttribute('rel', 'noopener noreferrer');
      }
    });
    return doc.body ? doc.body.innerHTML : '';
  }

  function showMessage(detail, trigger) {
    const from = detail.from || {};
    const sender = from.name ? `${from.name} <${from.address || ''}>` : (from.address || '');
    const to = Array.isArray(detail.to)
      ? detail.to.map((entry) => entry.address).filter(Boolean).join(', ')
      : (detail.to || '');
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
    $('imagesNote').hidden = !/<img[^>]+src\s*=\s*["'](?!data:|cid:)/i.test(html);
    const safe = html
      ? sanitizeHtml(html)
      : `<pre style="margin:0;font:14px/1.65 ${'ui-monospace, Menlo, monospace'};white-space:pre-wrap">${esc(detail.text || '')}</pre>`;
    $('messageFrame').srcdoc = `<!doctype html><html><head><meta charset="utf-8">
      <meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data: cid:; style-src 'unsafe-inline'; font-src data:;">
      <base target="_blank">
      <style>html,body{margin:0;padding:16px;font:14px/1.65 system-ui,-apple-system,"Segoe UI",sans-serif;color:#1d1b20;word-break:break-word}img{max-width:100%;height:auto}a{color:#5B3FA0}table{max-width:100%}</style>
      </head><body>${safe}</body></html>`;

    state.currentAttachments = Array.isArray(detail.attachments) ? detail.attachments : [];
    $('messageAttachments').innerHTML = state.currentAttachments.map((file, index) => {
      const size = Math.round(Number(file.size || 0) / 1024);
      return `<div class="attachment">
        <span dir="auto">${esc(file.filename || 'attachment')}${size > 0 ? ` · ${size} KB` : ''}</span>
        <a href="#" data-attachment="${index}">${esc(t('download'))}</a>
      </div>`;
    }).join('');

    openDialog($('messageDialog'), trigger);
    if (code && state.settings.autoCopy) copyText(code);
  }

  async function downloadAttachment(file) {
    if (!file || !file.downloadUrl || !state.token) return;
    const url = file.downloadUrl;
    let isMailTm = false;
    try {
      const parsed = new URL(url);
      isMailTm = parsed.protocol === 'https:' && parsed.hostname === 'api.mail.tm';
    } catch (error) {
      // relative and custom provider URLs are handled below
    }
    const isProxied = url.startsWith('guerrilla:') || isMailTm;
    if (!isProxied && !/^https:\/\//i.test(url)) {
      toast(t('attachmentUnavailable'), 'error');
      return;
    }
    const target = isProxied ? `${state.build.apiBase}/attachment?url=${encodeURIComponent(url)}` : url;
    let isApiTarget = false;
    try {
      const apiUrl = new URL(state.build.apiBase, location.href);
      const targetUrl = new URL(target, location.href);
      const basePath = apiUrl.pathname.replace(/\/$/, '');
      isApiTarget = targetUrl.origin === apiUrl.origin
        && (targetUrl.pathname === basePath || targetUrl.pathname.startsWith(`${basePath}/`));
    } catch (error) {
      isApiTarget = false;
    }
    if (!isApiTarget) {
      const anchor = document.createElement('a');
      anchor.href = target;
      anchor.target = '_blank';
      anchor.rel = 'noopener noreferrer';
      anchor.download = file.filename || 'attachment';
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      return;
    }
    const headers = { Authorization: `Bearer ${state.token}` };
    try {
      const response = await fetch(target, { headers, referrerPolicy: 'no-referrer' });
      if (response.status === 502) {
        toast(t('attachmentUnavailable'), 'error');
        return;
      }
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const blob = await response.blob();
      const objectUrl = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = objectUrl;
      anchor.download = file.filename || 'attachment';
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      setTimeout(() => URL.revokeObjectURL(objectUrl), 4000);
    } catch (error) {
      toast(t('networkError'), 'error');
    }
  }

  /* --------------------------------------------------------------- rendering */
  function renderAddress() {
    const account = activeAccount();
    const address = account ? account.address : '';
    const node = $('addressText');

    node.classList.remove('size-lg', 'size-md', 'size-sm', 'is-empty');
    if (!address) {
      node.textContent = '—';
      node.classList.add('is-empty');
    } else {
      const at = address.lastIndexOf('@');
      const local = at > 0 ? address.slice(0, at) : address;
      const domain = at > 0 ? address.slice(at + 1) : '';
      node.innerHTML = `${esc(local)}<wbr><span class="address-at">@</span><wbr>${esc(domain)}`;
      node.classList.add(addressSizeClass(address.length));
    }

    $('statDomain').textContent = address ? address.split('@').pop() : '—';
    $('statTotal').textContent = state.messages.length;
    $('statUnread').textContent = state.messages.filter((message) => !message.seen).length;
    $('addressState').textContent = account ? t('active') : t('expired');
    $('addressState').classList.toggle('is-warn', !account);
    $('lastSync').textContent = state.lastSync ? new Date(state.lastSync).toLocaleTimeString() : '';
  }

  function renderProvider() {
    $('providerNote').textContent = t('privacy').replace('{provider}', providerName(activeAccount()));
  }

  const CATEGORY_ORDER = ['code', 'security', 'billing', 'social', 'promo', 'other'];

  function unreadCount() {
    return state.messages.filter((message) => !message.seen).length;
  }

  function normalizeFilter() {
    const unread = unreadCount();
    if (!state.settings.categories && state.filter !== 'all' && state.filter !== 'unread') state.filter = 'all';
    if (state.filter === 'unread' && !unread) state.filter = 'all';
  }

  function renderChips() {
    normalizeFilter();
    const chips = $('categoryChips');
    const unread = unreadCount();
    chips.hidden = !state.settings.categories && !unread;
    if (chips.hidden) return;
    const counts = { all: state.messages.length, unread };
    if (state.settings.categories) {
      state.messages.forEach((message) => {
        counts[message.category] = (counts[message.category] || 0) + 1;
      });
    }
    const order = ['all', 'unread', ...(state.settings.categories ? CATEGORY_ORDER : [])];
    chips.innerHTML = order
      .filter((key) => key === 'all' || counts[key])
      .map((key) => `<button class="chip" type="button" role="tab" data-filter="${key}"
        aria-selected="${state.filter === key}">${esc(t(key))}<span class="count">${counts[key] || 0}</span></button>`)
      .join('');
  }

  function visibleMessages() {
    const needle = state.search.trim().toLowerCase();
    return state.messages.filter((message) => {
      if (state.filter === 'unread' && message.seen) return false;
      if (state.filter !== 'all' && state.filter !== 'unread' && message.category !== state.filter) return false;
      if (!needle) return true;
      const from = message.from || {};
      const haystack = `${message.subject || ''} ${message.intro || ''} ${from.name || ''} ${from.address || ''} ${message.category} ${message.code || ''}`.toLowerCase();
      return haystack.includes(needle);
    });
  }

  function renderInbox() {
    const list = $('inboxList');
    const empty = $('emptyState');
    const emptyTitle = empty.querySelector('h2');
    normalizeFilter();
    const rows = visibleMessages();
    const hasError = !$('errorState').hidden;
    const searching = Boolean(state.search.trim());
    const filtering = searching || state.filter !== 'all';

    $('searchSummary').hidden = !filtering || !state.messages.length;
    $('searchSummary').textContent = filtering ? t('results').replace('{count}', rows.length) : '';

    const showEmpty = (noResults, noUnread = false) => {
      empty.hidden = false;
      emptyTitle.textContent = t(noUnread ? 'noUnreadTitle' : noResults ? 'noResults' : 'emptyTitle');
      $('emptyBody').textContent = t(noUnread ? 'noUnreadBody' : noResults ? 'noResultsBody' : 'emptyBody');
      $('emptyRefresh').hidden = noResults;
      $('clearFilters').hidden = !noResults && !noUnread;
    };

    if (!state.messages.length) {
      list.innerHTML = '';
      if (hasError || state.loading) empty.hidden = true;
      else showEmpty(false);
    } else if (!rows.length) {
      list.innerHTML = '';
      showEmpty(searching, !searching && state.filter === 'unread');
    } else {
      empty.hidden = true;
      list.innerHTML = rows.map((message) => {
        const from = message.from || {};
        const name = from.name || from.address || '';
        const initial = (name || '?').trim().charAt(0).toUpperCase();
        return `<li>
          <button class="mail-row ${message.seen ? '' : 'is-unread'}" type="button" data-id="${esc(message.id)}">
            <span class="avatar" aria-hidden="true">${esc(initial)}</span>
            <span class="mail-main">
              <span class="mail-top">
                <span class="mail-sender" dir="auto">${esc(name)}</span>
                ${state.settings.categories ? `<span class="tag">${esc(t(message.category))}</span>` : ''}
              </span>
              <span class="mail-subject" dir="auto">${esc(message.subject || '(no subject)')}</span>
              <span class="mail-intro" dir="auto">${esc(message.intro || '')}</span>
            </span>
            <span class="mail-side">
              <span class="mail-time">${esc(relativeTime(message.createdAt))}</span>
              ${message.code ? `<span class="code-chip" data-copy="${esc(message.code)}" title="${esc(t('copy'))}">${esc(message.code)}<span aria-hidden="true">⧉</span></span>` : ''}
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
    const rows = state.accounts.map((account) => `
      <li class="account-row ${account.id === state.activeId ? 'is-active' : ''}">
        <button class="account-select" type="button" data-account="${esc(account.id)}" ${account.id === state.activeId ? 'aria-current="true"' : ''}>
          <span class="account-address" dir="ltr">${esc(account.address)}</span>
          <span class="account-meta">${esc(account.id === state.activeId ? t('active') : providerName(account))}</span>
        </button>
        ${account.unread ? `<span class="unread-badge">${account.unread}</span>` : ''}
        <button class="account-remove" type="button" data-remove="${esc(account.id)}" aria-label="${esc(t('delete'))} ${esc(account.address)}">
          <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M4 7h16M9 7V5h6v2M6 7l1 13h10l1-13"/></svg>
        </button>
      </li>`).join('');

    $('accountList').innerHTML = rows || `<li class="account-meta">${esc(t('noAccounts'))}</li>`;
    $('manageList').innerHTML = rows || `<li class="account-meta">${esc(t('noAccounts'))}</li>`;
    renderProvider();
  }

  function renderSettings() {
    $('autoRefresh').checked = Boolean(state.settings.autoRefresh);
    $('autoCopy').checked = Boolean(state.settings.autoCopy);
    $('showCategories').checked = Boolean(state.settings.categories);
    $('autoDelete').value = String(state.settings.autoDelete || 0);
  }

  /* --------------------------------------------------------------- i18n/theme */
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
    document.querySelectorAll('[data-i18n-aria]').forEach((node) => {
      node.setAttribute('aria-label', t(node.dataset.i18nAria));
    });

    document.title = `${t('brand')} — ${t('brandSub')}`;
    renderAddress();
    renderChips();
    renderInbox();
    renderAccounts();
    renderSettings();
  }

  function applyTheme() {
    document.documentElement.dataset.theme = state.settings.theme === 'dark' ? 'dark' : 'light';
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute('content', state.settings.theme === 'dark' ? '#100D16' : '#6750A4');
  }

  /* ---------------------------------------------------------------- refresh */
  function scheduleRefresh(delay = REFRESH_MS) {
    clearTimeout(state.timer);
    state.timer = null;
    if (!state.settings.autoRefresh || document.hidden) return;
    state.timer = setTimeout(async () => {
      if (document.hidden) return;
      await refreshInbox();
      scheduleRefresh();
    }, delay);
  }

  /* ----------------------------------------------------------------- events */
  function bindEvents() {
    document.querySelectorAll('dialog').forEach((dialog) => {
      dialog.addEventListener('close', () => {
        const stored = dialog._restoreFocus;
        const fallback = dialog._restoreId
          ? document.querySelector(`.mail-row[data-id="${CSS.escape(dialog._restoreId)}"]`)
          : null;
        const target = stored && stored.isConnected ? stored : fallback;
        if (target) setTimeout(() => target.focus(), 0);
      });
    });

    $('themeToggle').addEventListener('click', () => {
      state.settings.theme = state.settings.theme === 'dark' ? 'light' : 'dark';
      applyTheme();
      store();
    });

    $('langToggle').addEventListener('click', () => {
      const order = ['ar', 'en', 'ru'];
      state.settings.lang = order[(order.indexOf(state.settings.lang) + 1) % order.length];
      applyLanguage();
      store();
    });

    $('menuToggle').addEventListener('click', () => {
      const open = $('sidePanel').classList.toggle('is-open');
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
      openDialog($('qrDialog'));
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

    const clearNameError = () => {
      $('customName').removeAttribute('aria-invalid');
      $('customNameError').hidden = true;
      $('customNameError').textContent = '';
    };
    $('customAddress').addEventListener('click', async () => {
      const domains = await loadDomains(true);
      if (!domains.length) {
        toast(t('networkError'), 'error');
        return;
      }
      $('customDomain').innerHTML = domains
        .map((domain) => `<option value="${esc(domain)}">${esc(domain)}</option>`)
        .join('');
      $('customName').value = '';
      clearNameError();
      updatePreview();
      openDialog($('customDialog'));
      $('customName').focus();
    });
    $('closeCustom').addEventListener('click', () => $('customDialog').close());
    $('customName').addEventListener('input', () => {
      clearNameError();
      updatePreview();
    });
    $('customDomain').addEventListener('change', updatePreview);
    $('customForm').addEventListener('submit', async (event) => {
      event.preventDefault();
      const name = $('customName').value.trim();
      const domain = $('customDomain').value;
      if (!/^[a-zA-Z0-9._-]{3,24}$/.test(name)) {
        $('customName').setAttribute('aria-invalid', 'true');
        $('customNameError').textContent = t('invalidName');
        $('customNameError').hidden = false;
        toast(t('invalidName'), 'error');
        $('customName').focus();
        return;
      }
      clearNameError();
      $('customDialog').close();
      await createAccount(name, domain);
    });

    $('refreshButton').addEventListener('click', async () => {
      await refreshInbox();
      scheduleRefresh();
    });
    $('emptyRefresh').addEventListener('click', async () => {
      await refreshInbox({ initial: true });
      scheduleRefresh();
    });
    $('errorRetry').addEventListener('click', async () => {
      hideError();
      if (activeAccount()) {
        await refreshInbox({ initial: true });
        scheduleRefresh();
      } else {
        await createAccount();
      }
    });

    $('clearFilters').addEventListener('click', () => {
      state.search = '';
      state.filter = 'all';
      $('searchInput').value = '';
      renderChips();
      renderInbox();
      $('searchInput').focus();
    });

    let searchTimer = null;
    $('searchInput').addEventListener('input', (event) => {
      clearTimeout(searchTimer);
      const value = event.target.value;
      searchTimer = setTimeout(() => {
        state.search = value;
        renderInbox();
      }, 120);
    });

    $('inboxList').addEventListener('click', (event) => {
      const copyButton = event.target.closest('[data-copy]');
      if (copyButton) {
        event.preventDefault();
        event.stopPropagation();
        copyText(copyButton.dataset.copy);
        return;
      }
      const row = event.target.closest('.mail-row');
      if (!row) return;
      const message = state.messages.find((entry) => entry.id === row.dataset.id);
      if (message) openMessage(message, row);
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
        $('accountsDialog').close();
        $('sidePanel').classList.remove('is-open');
        $('menuToggle').setAttribute('aria-expanded', 'false');
        if (account && account.id !== state.activeId) activateAccount(account);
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

    $('manageAccounts').addEventListener('click', () => openDialog($('accountsDialog')));
    $('closeAccounts').addEventListener('click', () => $('accountsDialog').close());
    $('addAccount').addEventListener('click', () => createAccount());

    $('closeMessage').addEventListener('click', () => $('messageDialog').close());
    $('copyMessageCode').addEventListener('click', () => {
      const code = $('messageCodeCard').dataset.code;
      if (code) copyText(code);
    });
    $('messageAttachments').addEventListener('click', (event) => {
      const link = event.target.closest('[data-attachment]');
      if (!link) return;
      event.preventDefault();
      const file = state.currentAttachments[Number(link.dataset.attachment)];
      if (file) downloadAttachment(file);
    });

    const settingKeys = { autoRefresh: 'autoRefresh', autoCopy: 'autoCopy', showCategories: 'categories' };
    Object.keys(settingKeys).forEach((id) => {
      $(id).addEventListener('change', (event) => {
        const key = settingKeys[id];
        state.settings[key] = event.target.checked;
        store();
        if (id === 'autoRefresh') {
          if (event.target.checked) scheduleRefresh();
          else {
            clearTimeout(state.timer);
            state.timer = null;
          }
        }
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
        accounts: state.accounts.map(({ token, unread, ...rest }) => rest),
        settings: state.settings
      };
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = `tempmailpro-backup-${new Date().toISOString().slice(0, 10)}.json`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      setTimeout(() => URL.revokeObjectURL(url), 4000);
    });

    $('backupImport').addEventListener('change', async (event) => {
      const file = event.target.files && event.target.files[0];
      if (!file) return;
      if (file.size > 2 * 1024 * 1024) {
        toast(t('importTooLarge'), 'error');
        event.target.value = '';
        return;
      }
      try {
        const payload = JSON.parse(await file.text());
        if (!payload || !Array.isArray(payload.accounts)) throw new Error('invalid');
        const known = new Set(state.accounts.map((entry) => entry.address));
        payload.accounts
          .filter((entry) => entry && entry.address && entry.password && !known.has(entry.address))
          .slice(0, Math.max(0, MAX_ACCOUNTS - state.accounts.length))
          .forEach((entry) => {
            state.accounts.push({
              ...entry,
              token: null,
              unread: 0,
              provider: providerFromToken(null, entry.provider)
            });
          });
        if (payload.settings && typeof payload.settings === 'object') {
          Object.assign(state.settings, payload.settings);
        }
        store();
        applyTheme();
        applyLanguage();
        renderSettings();
        if (!state.activeId && state.accounts[0]) {
          state.activeId = state.accounts[0].id;
          await activateAccount(state.accounts[0]);
        }
        toast(t('imported'));
      } catch (error) {
        toast(t('importFailed'), 'error');
      } finally {
        event.target.value = '';
      }
    });

    document.addEventListener('visibilitychange', () => {
      if (document.hidden) {
        clearTimeout(state.timer);
        state.timer = null;
      } else {
        refreshInbox();
        scheduleRefresh();
      }
    });

    window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', (event) => {
      if (!localStorage.getItem(STORAGE_KEY)) {
        state.settings.theme = event.matches ? 'dark' : 'light';
        applyTheme();
      }
    });
  }

  function updatePreview() {
    const name = $('customName').value.trim() || 'your-name';
    const domain = $('customDomain').value || 'domain';
    $('customPreview').textContent = `${name}@${domain}`.toLowerCase();
  }

  function preconnectApi() {
    try {
      const url = new URL(state.build.apiBase, location.href);
      if (url.origin === location.origin) return;
      ['preconnect', 'dns-prefetch'].forEach((rel) => {
        const link = document.createElement('link');
        link.rel = rel;
        link.href = url.origin;
        if (rel === 'preconnect') link.crossOrigin = 'anonymous';
        document.head.appendChild(link);
      });
    } catch (error) {
      // an invalid API base should not block the page
    }
  }

  function setupNetwork() {
    $('netBanner').hidden = navigator.onLine;
    window.addEventListener('offline', () => {
      $('netBanner').hidden = false;
    });
    window.addEventListener('online', () => {
      $('netBanner').hidden = true;
      toast(t('backOnline'));
      loadDomains(true).catch(() => {});
      refreshInbox();
      scheduleRefresh();
    });
    window.setInterval(() => {
      if (navigator.onLine) loadDomains(true).catch(() => {});
    }, DOMAINS_TTL);
  }

  function setupPwa() {
    const button = $('installApp');
    let promptEvent = null;
    window.addEventListener('beforeinstallprompt', (event) => {
      event.preventDefault();
      promptEvent = event;
      button.hidden = false;
    });
    button.addEventListener('click', async () => {
      if (!promptEvent) return;
      promptEvent.prompt();
      try {
        await promptEvent.userChoice;
      } catch (error) {
        // the browser may reject a repeated prompt
      }
      promptEvent = null;
      button.hidden = true;
    });
    window.addEventListener('appinstalled', () => {
      promptEvent = null;
      button.hidden = true;
      toast(t('installed'));
    });
    if (window.matchMedia('(display-mode: standalone)').matches) button.hidden = true;
    if (!('serviceWorker' in navigator) || location.protocol === 'file:') return;

    let reloading = false;
    navigator.serviceWorker.addEventListener('controllerchange', () => {
      if (reloading) location.reload();
    });
    const offerUpdate = (worker) => {
      if (!worker) return;
      worker.addEventListener('statechange', () => {
        if (worker.state === 'installed' && navigator.serviceWorker.controller) {
          toast(t('updateReady'), 'info', {
            label: t('reload'),
            run: () => {
              reloading = true;
              worker.postMessage({ type: 'SKIP_WAITING' });
            }
          });
        }
      });
    };
    navigator.serviceWorker.register('sw.js').then((registration) => {
      if (registration.waiting) offerUpdate(registration.waiting);
      registration.addEventListener('updatefound', () => offerUpdate(registration.installing));
    }).catch(() => {
      // offline support is optional; the app still works without it
    });
  }

  /* ------------------------------------------------------------------- boot */
  async function loadBuild() {
    try {
      const response = await fetch('build.json', { cache: 'no-store' });
      if (response.ok) state.build = { ...state.build, ...(await response.json()) };
    } catch (error) {
      // running from the source tree without a manifest is fine
    }
  }

  async function boot() {
    restore();
    applyTheme();
    applyLanguage();
    renderSettings();
    bindEvents();
    await loadBuild();
    $('buildVersion').textContent = state.build.version || '—';
    preconnectApi();
    setupPwa();
    setupNetwork();

    const domains = await loadDomains(true);
    const account = activeAccount() || state.accounts[0];
    const savedDomain = account ? (account.address.split('@').pop() || '').toLowerCase() : '';
    if (!state.accounts.length || (domains.length && !domains.includes(savedDomain))) {
      await createAccount();
    } else {
      state.activeId = account.id;
      state.token = account.token || null;
      renderAddress();
      renderAccounts();
      await refreshInbox({ initial: true });
    }

    scheduleRefresh();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot, { once: true });
  } else {
    boot();
  }
})();
