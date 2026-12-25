(() => {
  'use strict';

  const API = '/api/v1';
  const TARGET_LABELS = { web: 'الموقع', android: 'Android', backend: 'الخدمات الخلفية' };
  const STAGE_LABELS = {
    queued: 'في الانتظار', starting: 'بدء', building: 'بناء', packaging: 'تغليف',
    'starting-container': 'تشغيل الحاوية', published: 'منشور', failed: 'فشل', interrupted: 'مقاطَع'
  };
  const STATUS_LABELS = {
    queued: 'في الانتظار', running: 'قيد التنفيذ', success: 'ناجح', failed: 'فشل', idle: 'لم يُنشر بعد'
  };
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  const state = { platform: null, deployments: null, site: null, mail: null, customMail: null, customMailSecret: '', providers: [], activeLog: null, pollTimer: null };

  const esc = (value) => String(value == null ? '' : value).replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  })[c]);

  function toast(message, kind) {
    const node = document.createElement('div');
    node.className = 'toast' + (kind === 'error' ? ' error' : '');
    node.textContent = message;
    $('#toasts').appendChild(node);
    setTimeout(() => node.remove(), 3600);
  }

  function formatBytes(bytes) {
    if (!bytes) return '—';
    const units = ['B', 'KB', 'MB', 'GB'];
    let value = Number(bytes);
    let index = 0;
    while (value >= 1024 && index < units.length - 1) {
      value /= 1024;
      index += 1;
    }
    return `${value.toFixed(value >= 10 || index === 0 ? 0 : 1)} ${units[index]}`;
  }

  function formatTime(value) {
    if (!value) return '—';
    const stamp = /Z$|[+-]\d\d:\d\d$/.test(value) ? value : `${value.replace(' ', 'T')}Z`;
    const date = new Date(stamp);
    return Number.isNaN(date.getTime())
      ? value
      : date.toLocaleString(undefined, { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' });
  }

  async function api(path, options = {}) {
    const admin = $('#adminToken') ? $('#adminToken').value.trim() : '';
    const response = await fetch(`${API}${path}`, {
      ...options,
      headers: {
        Accept: 'application/json',
        ...(options.body ? { 'Content-Type': 'application/json' } : {}),
        ...(admin ? { 'X-Admin-Token': admin } : {}),
        ...(options.headers || {})
      }
    });
    if (!response.ok) {
      let detail = `HTTP ${response.status}`;
      try {
        const payload = await response.json();
        detail = payload.detail || detail;
      } catch (error) {
        // keep the status line
      }
      throw new Error(detail);
    }
    const type = response.headers.get('content-type') || '';
    return type.includes('application/json') ? response.json() : response.text();
  }

  function setStatus(card, status, label) {
    const node = $('[data-role="status"]', card);
    node.className = `status ${status || 'idle'}`;
    node.textContent = label || STATUS_LABELS[status] || status;
  }

  function renderLinks(platform) {
    $('#siteUrl').textContent = platform.site.url;
    $('#siteLink').href = platform.site.url;
    $('#apkUrl').textContent = platform.android.url;
    $('#apkLink').href = platform.android.url;
    $('#backendUrl').textContent = platform.backendPublicUrl;
    $('#backendLink').href = platform.backendPublicUrl;
    $('#apiUrl').textContent = `${platform.apiBase}/mail`;
    $('#apiLink').href = '/docs';
  }

  function renderMail(mail) {
    const badge = $('#mailState');
    const provider = mail.activeProvider || 'unknown';
    const primary = mail.primary || {};
    const linshi = mail.linshi || {};
    const health = mail.health || {};
    const records = mail.domainRecords || [];
    const count = (mail.domains || []).length;
    const quarantined = Number(health.quarantined || 0);
    const labels = {
      linshi: 'Linshi', guerrilla: 'Guerrilla', custom: 'نطاق مخصص', 'mail.tm': 'Mail.tm',
      'tempm.email': 'tempm.email', tempfastmail: 'Temp Fast Mail', dropmail: 'DropMail',
      'mail.gw': 'Mail.gw', 'tempmail.lol': 'TempMail.lol', 'temp-mail.plus': 'Temp-Mail.plus',
      tempinboxtool: 'TempInboxTool', yelmail: 'YelMail', 'tempmail.fish': 'TempMail.fish',
      mailsac: 'Mailsac', mailslurp: 'MailSlurp', 'temp-mail.org': 'Temp-Mail.org'
    };
    badge.className = quarantined ? 'status running' : 'status success';
    badge.textContent = `${labels[provider] || provider} · ${count}${quarantined ? ` · ${quarantined} معزول` : ''}`;
    if (provider === 'linshi') {
      $('#mailSummary').textContent = `Linshi يوفّر ${count} نطاقًا نظيفًا يعمل الآن، ويُستخدم قبل نطاقات Guerrilla المحظورة في كثير من مواقع التسجيل.`;
    } else if (provider === 'custom') {
      $('#mailSummary').textContent = 'البريد يعمل عبر نطاقك المخصص. المواقع تراه نطاقًا حقيقيًا، وتظهر رسائله في الموقع والتطبيق.';
    } else if (provider === 'mail.tm' && primary.active) {
      $('#mailSummary').textContent = `Mail.tm يعلن ${primary.domains.length} نطاقًا نشطًا، والبريد يعمل عبره.`;
    } else if (labels[provider]) {
      $('#mailSummary').textContent = `البريد يعمل عبر ${labels[provider]} (${count} نطاق). عند تعطّل المزوّد ينتقل النظام تلقائيًا إلى المزوّد التالي حسب الأولوية.`;
    } else {
      $('#mailSummary').textContent = 'النطاقات تعمل الآن عبر مزوّد متوافق مع Mail.tm. لا يعلن Mail.tm نطاقًا حاليًا، وتتم العودة إليه تلقائيًا عند توفره.';
    }
    const ranked = records
      .slice()
      .sort((left, right) => (Number(right.score) || 0) - (Number(left.score) || 0))
      .slice(0, 4)
      .map((record) => `${record.domain} (${Math.round(Number(record.score) || 0)})`);
    $('#mailDetails').textContent = [
      `النطاقات الفعالة: ${(mail.domains || []).join(', ') || '—'}`,
      mail.recommendedDomain ? `المُوصى به: ${mail.recommendedDomain}` : '',
      ranked.length ? `الأعلى موثوقية: ${ranked.join('، ')}` : '',
      linshi.api && linshi.api.error ? `ملاحظة Linshi API: ${linshi.api.error}` : '',
      linshi.error ? `ملاحظة Linshi: ${linshi.error}` : '',
      primary.error ? `ملاحظة Mail.tm: ${primary.error}` : '',
      `آخر فحص: ${formatTime(primary.checkedAt || (linshi.api && linshi.api.checkedAt) || linshi.checkedAt)}`
    ].filter(Boolean).join(' · ');
  }

  function renderProviders(payload) {
    const providers = (payload && payload.providers) || [];
    state.providers = providers;
    const body = $('#providersTable tbody');
    if (!body) return;
    if (!providers.length) {
      body.innerHTML = '<tr><td colspan="7">لا توجد بيانات مزوّدات بعد.</td></tr>';
    } else {
      body.innerHTML = providers.map((provider) => {
        const status = provider.status || 'unchecked';
        const statusClass = status === 'healthy' ? 'success'
          : status === 'unhealthy' || status === 'unavailable' ? 'error'
            : status === 'degraded' ? 'running' : 'idle';
        const key = provider.requiresKey
          ? (provider.configured ? 'محفوظ' : 'ناقص')
          : 'لا يحتاج';
        const domainCount = Array.isArray(provider.domains) ? provider.domains.length : 0;
        const keyActions = provider.requiresKey
          ? `<button class="ghost" type="button" data-paction="key">${provider.configured ? 'تغيير المفتاح' : 'إضافة مفتاح'}</button>
             ${provider.configured ? '<button class="ghost" type="button" data-paction="remove-key">حذف المفتاح</button>' : ''}`
          : '';
        return `<tr data-provider="${esc(provider.id)}">
          <td><strong>${esc(provider.name || provider.id)}</strong><br><small dir="ltr">${esc(provider.id)}</small></td>
          <td><span class="status ${statusClass}">${esc(status)}</span>${provider.active ? ' <small>متاح</small>' : ''}${provider.error ? `<br><small title="${esc(provider.error)}">${esc(String(provider.error).slice(0, 60))}</small>` : ''}</td>
          <td>${Number(provider.priority) || 0}</td>
          <td>${key}</td>
          <td>${domainCount}</td>
          <td>${provider.latencyMs == null ? '—' : `${Number(provider.latencyMs)}ms`}</td>
          <td class="provider-actions">
            <button class="ghost" type="button" data-paction="test">اختبار</button>
            ${keyActions}
            <button class="ghost" type="button" data-paction="enable">${provider.enabled === false ? 'تفعيل' : 'تعطيل'}</button>
          </td>
        </tr>`;
      }).join('');
    }
    const healthy = providers.filter((provider) => provider.status === 'healthy').length;
    const active = providers.find((provider) => provider.active);
    const badge = $('#providersState');
    badge.className = `status ${healthy ? 'success' : 'running'}`;
    badge.textContent = `${healthy}/${providers.length} سليم${active ? ` · ${active.name}` : ''}`;
    $('#providersSummary').textContent = active
      ? `المزوّد المفضل: ${active.name} — الأولوية ${active.priority}، النطاقات ${Array.isArray(active.domains) ? active.domains.length : 0}.`
      : 'لا يوجد مزوّد نشط حاليًا؛ سيُستخدم الاحتياطي عند توفر نطاق.';
  }

  async function loadProviders() {
    const payload = await api('/mail/providers/catalog');
    renderProviders(payload);
    return payload;
  }

  async function providerAction(providerId, action) {
    const provider = state.providers.find((item) => item.id === providerId);
    if (!provider) return;
    try {
      if (action === 'test') {
        const result = await api(`/mail/providers/${encodeURIComponent(providerId)}/test?create=1`, { method: 'POST' });
        const sample = result.createdAddress || (result.details && result.details.address);
        toast(`${provider.name}: ${result.status}${sample ? ` — ${sample}` : ''}`);
      } else if (action === 'key') {
        const apiKey = window.prompt(`مفتاح API لمزوّد ${provider.name}`, '');
        if (apiKey === null) return;
        if (!apiKey.trim()) { toast('المفتاح فارغ', 'error'); return; }
        await api(`/mail/providers/${encodeURIComponent(providerId)}/key`, { method: 'POST', body: JSON.stringify({ apiKey: apiKey.trim() }) });
        toast(`حُفظ مفتاح ${provider.name}`);
      } else if (action === 'remove-key') {
        if (!window.confirm(`حذف مفتاح ${provider.name}؟`)) return;
        await api(`/mail/providers/${encodeURIComponent(providerId)}/key`, { method: 'DELETE' });
        toast(`حُذف مفتاح ${provider.name}`);
      } else if (action === 'enable') {
        await api(`/mail/providers/${encodeURIComponent(providerId)}/enable`, {
          method: 'POST',
          body: JSON.stringify({ enabled: provider.enabled === false })
        });
        toast(provider.enabled === false ? `فُعّل ${provider.name}` : `عُطّل ${provider.name}`);
      }
      await loadProviders();
    } catch (error) {
      toast(`تعذّر تنفيذ الإجراء: ${error.message}`, 'error');
    }
  }

  function workerCode(data, secret) {
    const endpoint = data.inboundUrl || `${location.origin}/api/v1/inbound`;
    return [
      'export default {',
      '  async email(message, env, ctx) {',
      '    const raw = await new Response(message.raw).arrayBuffer();',
      '    const response = await fetch(env.INBOUND_URL || ' + JSON.stringify(endpoint) + ', {',
      "      method: 'POST',",
      '      headers: {',
      '        Authorization: `Bearer ${env.INBOUND_SECRET || ' + JSON.stringify(secret || '<SECRET>') + '}`,',
      "        'Content-Type': 'message/rfc822',",
      '      },',
      '      body: raw,',
      '    });',
      "    if (!response.ok) message.setReject('TempMail Pro rejected the message');",
      '  },',
      '};',
    ].join('\n');
  }

  function renderCustomMail(data) {
    if (!data) return;
    const badge = $('#customMailState');
    const configured = Boolean(data.configured);
    badge.className = `status ${configured ? 'success' : 'idle'}`;
    badge.textContent = configured ? `${data.domains.length} نطاق مخصص` : 'غير مهيأ';
    const domains = $('#customDomains');
    if (!domains.dataset.touched) domains.value = (data.domains || []).join(', ');
    if (data.secret) state.customMailSecret = data.secret;
    const secret = data.secret || state.customMailSecret || '';
    const secretInput = $('#inboundSecret');
    if (secret && !secretInput.dataset.touched) secretInput.value = secret;
    $('#inboundUrl').textContent = `Webhook: ${data.inboundUrl || ''}`;
    $('#customMailStatus').textContent = configured
      ? (data.secretConfigured || secret ? 'النطاق والسر محفوظان. وجّه MX عبر Cloudflare Email Routing إلى الـ Worker.' : 'أضف سر الـ Webhook ثم انسخ كود الـ Worker.')
      : 'أضف نطاقًا تملكه أولًا. لن يعمل الاستقبال قبل ربط MX وCloudflare.';
    $('#customMailSecret').textContent = secret
      ? `السر الحالي: ${secret} — احفظه في Worker ولا تشاركه.`
      : (data.secretConfigured ? 'السر محفوظ في الخادم ولن يُعرض مرة أخرى. يمكنك توليد سر جديد.' : '');
    $('#workerSnippet').value = workerCode(data, secret);
    const readiness = (data.records || []).map((record) => {
      const inbound = record.inbound || {};
      return `${record.domain}: استقبال ${record.receiveReady ? '✓' : '—'} · SPF ${record.spf ? '✓' : '—'} · DMARC ${record.dmarc ? '✓' : '—'} · وارد ${inbound.total || 0}`;
    }).join(' · ');
    $('#customDomainReadiness').textContent = readiness;
    renderSending(data.sending || {});
  }

  function renderSending(send) {
    const configured = Boolean(send && send.configured);
    const badge = $('#sendState');
    badge.className = `status ${configured ? 'success' : 'idle'}`;
    badge.textContent = configured ? 'مهيأ' : 'غير مهيأ';
    $('#sendRelay').textContent = configured
      ? `${send.host || '—'}:${send.port || '—'} (${send.security || '—'})`
      : '—';
    $('#sendAuth').textContent = send && send.authConfigured ? 'نعم' : 'لا';
    const limits = (send && send.limits) || {};
    $('#sendLimits').textContent = `${limits.perHour || '—'}/ساعة · ${limits.perDay || '—'}/يوم · ${limits.recipients || '—'} مستلم`;
    $('#sendReadiness').textContent = configured
      ? `النطاقات المسموحة للإرسال: ${(send.allowedDomains || []).join(', ') || 'أضف نطاقًا مخصصًا أولًا'}.`
      : 'أضف SMTP_HOST وSMTP_PORT وSMTP_SECURITY وبيانات الدخول إلى بيئة تشغيل المنصة، ثم أعد تشغيلها.';
    $('#sendEnv').textContent = configured ? '' : `المطلوب: ${(send.requiredEnvironment || []).join(', ')}`;
  }

  async function saveCustomMail(extra = {}) {
    const domains = $('#customDomains').value.split(/[,\s]+/).filter(Boolean);
    const secret = $('#inboundSecret').value.trim();
    const body = { domains, ...extra };
    if (secret && !extra.generateSecret) body.secret = secret;
    try {
      const data = await api('/mail/custom', { method: 'POST', body: JSON.stringify(body) });
      state.customMail = data;
      renderCustomMail(data);
      toast(extra.generateSecret ? 'تم توليد سر جديد — انسخه الآن' : 'حُفظت إعدادات النطاق المخصص');
      await load();
    } catch (error) {
      toast(`تعذّر حفظ إعدادات البريد المخصص: ${error.message}`, 'error');
    }
  }

  function renderSite(site) {
    const input = $('#siteOrigin');
    if (!input.dataset.touched) input.value = site.origin || '';
    const custom = Boolean(site.custom);
    const badge = $('#siteDomainState');
    badge.className = `status ${custom ? 'success' : 'idle'}`;
    badge.textContent = custom ? 'مخصص' : 'افتراضي';
    $('#siteStatus').textContent = custom
      ? `الرابط الحالي: ${site.url} — أعد نشر الموقع لتحديث canonical وbuild.json.`
      : `الرابط الحالي: ${site.url}`;
  }

  async function saveSite(origin) {
    try {
      const site = await api('/site', { method: 'POST', body: JSON.stringify({ origin }) });
      state.site = site;
      renderSite(site);
      toast(origin ? 'حُفظ النطاق — أعد نشر الموقع لتطبيقه' : 'استُعيد النطاق الافتراضي');
      await load();
    } catch (error) {
      toast(`تعذّر حفظ النطاق: ${error.message}`, 'error');
    }
  }

  function renderTargets(data) {
    const platform = state.platform;
    if (!platform) return;
    const defaults = {
      web: platform.site.activeVersion || (platform.site.versions[0] || '1.9.12'),
      android: platform.android.activeVersion || platform.android.versions[0] || '1.10.2',
      backend: (platform.backend.image || 'ghcr.io/write2mustaf-cpu/tempmail-pro:1.9.3').split(':').pop()
    };

    $$('.target').forEach((card) => {
      const target = card.dataset.target;
      const record = data.targets[target];
      const versionInput = $('[data-role="versionInput"]', card);
      if (!versionInput.dataset.touched) versionInput.value = defaults[target];

      if (target === 'backend') {
        const live = data.backendLive || {};
        const running = Boolean(live.running);
        const health = live.health || live.status || 'unknown';
        setStatus(card, running ? (health === 'healthy' ? 'success' : 'running') : (record && record.status === 'failed' ? 'failed' : 'idle'),
          running ? `يعمل · ${health}` : (record ? STATUS_LABELS[record.status] : 'متوقفة'));
        $('[data-role="version"]', card).textContent = live.image || defaults.backend;
        $('[data-role="size"]', card).textContent = live.hostPort ? `${live.hostPort} → 80` : '—';
        $('[data-role="time"]', card).textContent = health;
        $('[data-role="detail"]', card).textContent = running
          ? `الحاوية ${live.container} · إعادة تشغيل ${live.restartCount || 0}`
          : (live.error || 'لم تُشغّل الحاوية بعد');
        $('[data-role="open"]', card).href = platform.backendPublicUrl;
        return;
      }

      if (!record) {
        setStatus(card, 'idle', 'لم يُنشر بعد');
        $('[data-role="version"]', card).textContent = defaults[target];
        $('[data-role="size"]', card).textContent = target === 'android' && platform.android.sizeBytes ? formatBytes(platform.android.sizeBytes) : '—';
        $('[data-role="time"]', card).textContent = '—';
        $('[data-role="detail"]', card).textContent = target === 'web'
          ? 'اضغط «بناء ونشر» لتوليد نسخة الويب وتفعيل رابطها العام.'
          : 'اضغط «بناء ونشر» للتحقق من الحزمة الموقّعة ونشرها للتنزيل.';
        $('[data-role="open"]', card).href = target === 'web' ? platform.site.url : platform.android.url;
        return;
      }

      setStatus(card, record.status, STATUS_LABELS[record.status]);
      $('[data-role="version"]', card).textContent = record.version || defaults[target];
      $('[data-role="size"]', card).textContent = record.size_bytes ? formatBytes(record.size_bytes) : (record.checksum ? record.checksum.slice(0, 12) + '…' : '—');
      $('[data-role="time"]', card).textContent = formatTime(record.finished_at || record.started_at);
      const detail = $('[data-role="detail"]', card);
      detail.textContent = record.detail || record.stage || '';
      detail.dir = 'auto';
      if (record.public_url) $('[data-role="open"]', card).href = record.public_url;
    });
  }

  function renderHistory(data) {
    const rows = data.history || [];
    const body = $('#history tbody');
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="8" class="muted">لا عمليات نشر بعد — ابدأ بأي هدف في الأعلى.</td></tr>';
      return;
    }
    body.innerHTML = rows.map((record) => `
      <tr>
        <td>${record.id}</td>
        <td><span class="tag ${esc(record.target)}">${esc(TARGET_LABELS[record.target] || record.target)}</span></td>
        <td dir="ltr">${esc(record.version || '—')}</td>
        <td><span class="status ${esc(record.status)}">${esc(STATUS_LABELS[record.status] || record.status)}</span></td>
        <td>${esc(STAGE_LABELS[record.stage] || record.stage || '—')}</td>
        <td>${esc(formatTime(record.started_at))}</td>
        <td>${record.public_url ? `<a href="${esc(record.public_url)}" target="_blank" rel="noopener">فتح ↗</a>` : '—'}</td>
        <td><a href="#" data-log="${record.id}">عرض</a></td>
      </tr>`).join('');
  }

  function renderEnv(platform) {
    api('/backend/env')
      .then((payload) => {
        $('#envEditor').value = JSON.stringify(payload.env || {}, null, 2);
        $('#envStatus').textContent = `الصورة الحالية: ${payload.image}`;
      })
      .catch(() => {
        $('#envStatus').textContent = 'تعذّر قراءة متغيّرات البيئة — أدخل رمز الإدارة';
      });
  }

  async function load() {
    try {
      const [platform, deployments, site, mail, customMail, providerCatalog] = await Promise.all([
        api('/platform'),
        api('/deployments'),
        api('/site'),
        api('/mail/status'),
        api('/mail/custom').catch(() => ({ configured: false })),
        api('/mail/providers/catalog').catch(() => ({ providers: [] }))
      ]);
      state.platform = platform;
      state.deployments = deployments;
      state.site = site;
      state.mail = mail;
      state.customMail = customMail;
      renderLinks(platform);
      renderSite(site);
      renderMail(mail);
      renderProviders(providerCatalog);
      renderCustomMail(customMail);
      renderTargets(deployments);
      renderHistory(deployments);
      const active = (deployments.history || []).some((record) => record.status === 'running' || record.status === 'queued');
      if (state.activeLog) refreshLog();
      schedule(active ? 2500 : 8000);
    } catch (error) {
      schedule(10000);
      toast(`تعذّر تحميل حالة المنصة: ${error.message}`, 'error');
    }
  }

  function schedule(delay) {
    clearTimeout(state.pollTimer);
    state.pollTimer = setTimeout(load, delay);
  }

  async function deploy(target) {
    const card = $(`.target[data-target="${target}"]`);
    const version = $('[data-role="versionInput"]', card).value.trim();
    const button = $('[data-action="deploy"]', card);
    button.disabled = true;
    button.innerHTML = '<span class="spin">◌</span> جارٍ النشر';
    try {
      const payload = await api(`/deployments/${target}`, {
        method: 'POST',
        body: JSON.stringify(version ? { version } : {})
      });
      toast(`بدأ نشر ${TARGET_LABELS[target]} (#${payload.deployment.id})`);
      openLogs(payload.deployment.id, `${TARGET_LABELS[target]} — #${payload.deployment.id}`);
      await load();
    } catch (error) {
      toast(`فشل بدء النشر: ${error.message}`, 'error');
    } finally {
      button.disabled = false;
      button.textContent = target === 'backend' ? 'تشغيل ونشر' : 'بناء ونشر';
    }
  }

  async function deployAll() {
    const button = $('#deployAll');
    button.disabled = true;
    button.textContent = 'جارٍ بدء النشر…';
    try {
      const versions = {};
      $$('.target').forEach((card) => {
        const value = $('[data-role="versionInput"]', card).value.trim();
        if (value) versions[card.dataset.target] = value;
      });
      const payload = await api('/deployments', { method: 'POST', body: JSON.stringify({ versions }) });
      toast(`بدأ ${payload.deployments.length} عملية نشر`);
      await load();
    } catch (error) {
      toast(`فشل النشر الكلي: ${error.message}`, 'error');
    } finally {
      button.disabled = false;
      button.textContent = 'نشر الكل';
    }
  }

  function openLogs(id, title) {
    state.activeLog = { id };
    $('#logsTitle').textContent = title || `السجل #${id}`;
    $('#logsMeta').textContent = '';
    $('#logsBody').textContent = '…';
    if (!$('#logsDialog').open) $('#logsDialog').showModal();
    refreshLog();
  }

  async function refreshLog() {
    if (!state.activeLog) return;
    const { id } = state.activeLog;
    try {
      const text = await api(`/deployments/${id}/logs`);
      const body = $('#logsBody');
      const pinned = body.scrollTop + body.clientHeight >= body.scrollHeight - 40;
      body.textContent = text;
      if (pinned) body.scrollTop = body.scrollHeight;
      $('#logsMeta').textContent = `#${id}`;
    } catch (error) {
      $('#logsBody').textContent = `تعذّر قراءة السجل: ${error.message}`;
    }
  }

  function bind() {
    $$('.target').forEach((card) => {
      const target = card.dataset.target;
      $('[data-action="deploy"]', card).addEventListener('click', () => deploy(target));
      $('[data-action="logs"]', card).addEventListener('click', async () => {
        const record = state.deployments && state.deployments.targets[target];
        if (!record) {
          toast('لا يوجد سجل لهذا الهدف بعد', 'error');
          return;
        }
        openLogs(record.id, `${TARGET_LABELS[target]} — #${record.id}`);
      });
      const input = $('[data-role="versionInput"]', card);
      input.addEventListener('input', () => { input.dataset.touched = '1'; });
    });

    $('#history').addEventListener('click', (event) => {
      const link = event.target.closest('[data-log]');
      if (!link) return;
      event.preventDefault();
      openLogs(link.dataset.log, `السجل #${link.dataset.log}`);
    });

    $('#providersTable').addEventListener('click', (event) => {
      const button = event.target.closest('[data-paction]');
      if (!button) return;
      const row = button.closest('[data-provider]');
      if (row) providerAction(row.dataset.provider, button.dataset.paction);
    });

    $('#refreshProviders').addEventListener('click', async () => {
      const button = $('#refreshProviders');
      button.disabled = true;
      try {
        await api('/mail/providers/refresh', { method: 'POST' });
        await loadProviders();
        toast('تم فحص المزوّدات');
      } catch (error) {
        toast(`تعذّر الفحص: ${error.message}`, 'error');
      } finally {
        button.disabled = false;
      }
    });

    $('#providerDiagnosticsBtn').addEventListener('click', async () => {
      const panel = $('#providerDiagnostics');
      panel.hidden = false;
      panel.textContent = 'جارٍ التشخيص…';
      try {
        const result = await api('/mail/providers/diagnostics?create=1', { method: 'POST' });
        panel.textContent = JSON.stringify(result, null, 2);
      } catch (error) {
        panel.textContent = `فشل التشخيص: ${error.message}`;
      }
    });

    $('#providerErrorsCsv').addEventListener('click', async (event) => {
      event.preventDefault();
      try {
        const admin = $('#adminToken').value.trim();
        const response = await fetch(`${API}/mail/providers/errors?format=csv`, {
          headers: admin ? { 'X-Admin-Token': admin } : {}
        });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const blob = await response.blob();
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = 'provider-errors.csv';
        link.click();
        URL.revokeObjectURL(url);
      } catch (error) {
        toast(`تعذّر التصدير: ${error.message}`, 'error');
      }
    });

    $('#deployAll').addEventListener('click', deployAll);
    $('#refresh').addEventListener('click', () => { toast('جارٍ التحديث…'); load(); });
    $('#logsClose').addEventListener('click', () => {
      $('#logsDialog').close();
      state.activeLog = null;
    });
    $('#logsRefresh').addEventListener('click', refreshLog);
    $('#clearFilter').addEventListener('click', () => { renderHistory(state.deployments || { history: [] }); });

    $('#siteOrigin').addEventListener('input', () => { $('#siteOrigin').dataset.touched = '1'; });
    $('#saveSite').addEventListener('click', () => {
      const origin = $('#siteOrigin').value.trim();
      if (!origin) { toast('أدخل رابطًا مثل https://mail.example.com', 'error'); return; }
      saveSite(origin);
    });
    $('#resetSite').addEventListener('click', () => {
      $('#siteOrigin').dataset.touched = '';
      saveSite('');
    });

    $('#customDomains').addEventListener('input', () => { $('#customDomains').dataset.touched = '1'; });
    $('#inboundSecret').addEventListener('input', () => { $('#inboundSecret').dataset.touched = '1'; });
    $('#saveCustomMail').addEventListener('click', () => saveCustomMail());
    $('#generateInboundSecret').addEventListener('click', () => saveCustomMail({ generateSecret: true }));

    $('#saveEnv').addEventListener('click', async () => {
      let env;
      try {
        env = JSON.parse($('#envEditor').value || '{}');
      } catch (error) {
        toast('JSON غير صالح', 'error');
        return;
      }
      try {
        const payload = await api('/backend/env', { method: 'POST', body: JSON.stringify({ env }) });
        $('#envStatus').textContent = `حُفظت ${Object.keys(payload.env).length} متغيّرًا — أعد نشر الخدمات لتطبيقها`;
        toast('حُفظت متغيّرات البيئة');
      } catch (error) {
        toast(`تعذّر الحفظ: ${error.message}`, 'error');
      }
    });

    document.addEventListener('visibilitychange', () => {
      if (!document.hidden) load();
    });
  }

  async function boot() {
    if (window.matchMedia('(prefers-color-scheme: dark)').matches) {
      document.documentElement.dataset.theme = 'dark';
    }
    window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', (event) => {
      document.documentElement.dataset.theme = event.matches ? 'dark' : 'light';
    });
    bind();
    await load();
    renderEnv();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
