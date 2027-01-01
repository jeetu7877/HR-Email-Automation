/* HR Connect AI SaaS — Client Helpers (CSRF, Fetch, Toasts, Modals, Drawer) */
function getCookie(name) {
  const m = document.cookie.match(new RegExp('(?:^|; )' + name.replace(/([.$?*|{}()\[\]\\\/\+^])/g, '\\$1') + '=([^;]*)'));
  return m ? decodeURIComponent(m[1]) : '';
}

function csrfToken() {
  return getCookie('hc_csrf');
}

function toast(message, type = 'info') {
  let wrap = document.getElementById('hc-toast-wrap');
  if (!wrap) {
    wrap = document.createElement('div');
    wrap.id = 'hc-toast-wrap';
    wrap.className = 'hc-toast-wrap';
    document.body.appendChild(wrap);
  }
  const el = document.createElement('div');
  el.className = 'hc-toast ' + type;
  el.textContent = message;
  wrap.appendChild(el);
  setTimeout(() => el.remove(), 3800);
}

async function apiFetch(url, options = {}) {
  const headers = Object.assign({}, options.headers || {});
  const method = (options.method || 'GET').toUpperCase();
  if (method !== 'GET' && method !== 'HEAD') {
    headers['X-CSRF-Token'] = csrfToken();
  }
  if (options.json !== undefined) {
    headers['Content-Type'] = 'application/json';
    options.body = JSON.stringify(options.json);
    delete options.json;
  }
  const resp = await fetch(url, Object.assign({}, options, { headers, credentials: 'same-origin' }));
  let data = null;
  const ct = resp.headers.get('content-type') || '';
  if (ct.includes('application/json')) {
    data = await resp.json();
  } else {
    data = { detail: await resp.text() };
  }
  if (!resp.ok) {
    const errMsg = (data && (data.detail || data.error)) || ('Request failed (HTTP ' + resp.status + ')');
    throw new Error(errMsg);
  }
  return data;
}

function esc(s) {
  const d = document.createElement('div');
  d.textContent = s == null ? '' : String(s);
  return d.innerHTML;
}

function toggleDrawer(open) {
  const d = document.getElementById('hc-drawer');
  const b = document.getElementById('hc-drawer-backdrop');
  if (!d || !b) return;
  if (open) { d.classList.add('open'); b.classList.add('open'); document.body.style.overflow = 'hidden'; }
  else { d.classList.remove('open'); b.classList.remove('open'); document.body.style.overflow = ''; }
}

function openModal(id) {
  const m = document.getElementById(id);
  if (m) m.classList.add('open');
}

function closeModal(id) {
  const m = document.getElementById(id);
  if (m) m.classList.remove('open');
}

// Auto-inject CSRF token into all traditional POST forms
document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('form[method="post"], form[method="POST"]').forEach(f => {
    if (!f.querySelector('input[name="csrf_token"]')) {
      const inp = document.createElement('input');
      inp.type = 'hidden';
      inp.name = 'csrf_token';
      inp.value = csrfToken();
      f.appendChild(inp);
    }
  });
});

function formatBytes(b) {
  if (!b) return '0 B';
  if (b < 1024) return b + ' B';
  if (b < 1024 * 1024) return Math.round(b / 1024) + ' KB';
  return (b / (1024 * 1024)).toFixed(1) + ' MB';
}

function togglePw(id, btn) {
  const inp = document.getElementById(id);
  if (!inp) return;
  const showing = inp.type === 'text';
  inp.type = showing ? 'password' : 'text';
  btn.textContent = showing ? 'Show' : 'Hide';
}
