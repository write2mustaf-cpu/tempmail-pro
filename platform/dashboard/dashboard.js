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

  const state = { platform: null, deployments: null, site: null, mail: null, activeLog: null, pollTimer: null };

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
    const response = await fetch(`${API}${path}`, {
      headers: { Accept: 'application/json', ...(options.body ? { 'Content-Type': 'application/json' } : {}) },
      ...options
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
    const count = (mail.domains || []).length;
    badge.className = 'status success';
    badge.textContent = primary.active ? `Mail.tm · ${count}` : `${count} نطاقًا فعّالًا`;
    if (primary.active) {
      $('#mailSummary').textContent = `Mail.tm يعلن ${primary.domains.length} نطاقًا نشطًا، والبريد يعمل عبره.`;
    } else {
      $('#mailSummary').textContent = 'النطاقات تعمل الآن عبر مزوّد متوافق مع Mail.tm. لا يعلن Mail.tm نطاقًا حاليًا، وتتم العودة إليه تلقائيًا عند توفره.';
    }
    $('#mailDetails').textContent = [
      `النطاقات الفعالة: ${(mail.domains || []).join(', ') || '—'}`,
      primary.error ? `ملاحظة Mail.tm: ${primary.error}` : '',
      `آخر فحص: ${formatTime(primary.checkedAt)}`
    ].filter(Boolean).join(' · ');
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
      web: platform.site.activeVersion || (platform.site.versions[0] || '1.9.10'),
      android: platform.android.activeVersion || platform.android.versions[0] || '1.9.10',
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
    fetch(`${API}/backend/env`)
      .then((response) => response.json())
      .then((payload) => {
        $('#envEditor').value = JSON.stringify(payload.env || {}, null, 2);
        $('#envStatus').textContent = `الصورة الحالية: ${payload.image}`;
      })
      .catch(() => {
        $('#envStatus').textContent = 'تعذّر قراءة متغيّرات البيئة';
      });
  }

  async function load() {
    try {
      const [platform, deployments, site, mail] = await Promise.all([
        api('/platform'),
        api('/deployments'),
        api('/site'),
        api('/mail/status')
      ]);
      state.platform = platform;
      state.deployments = deployments;
      state.site = site;
      state.mail = mail;
      renderLinks(platform);
      renderSite(site);
      renderMail(mail);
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
      const payload = await api('/deployments', { method: 'POST', body: JSON.stringify({}) });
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
