const API = 'http://127.0.0.1:8080';
let allMessages = [];
let allWAMessages = [];
let currentFilter = 'all';
let currentWAFilter = 'all';
let currentUser = null;
let userTags = [];
let selectedColor = '#7c3aed';
let activeTagFilter = null;

const COLORS = ['#7c3aed','#0f6e56','#b91c1c','#c2410c','#0c447c','#15803d','#854f0b','#9333ea','#0e7490','#be185d'];

const BADGE_LABELS = {
  important: 'Important',
  important_later: 'Important Later',
  opportunity: 'Opportunity',
  unimportant: 'Unimportant',
  noise: 'Noise',
};

// ── Screens ───────────────────────────────────────────────────
function showScreen(id) {
  document.querySelectorAll('.screen').forEach(s => s.style.display = 'none');
  document.getElementById(id).style.display = 'block';
}

// ── Init ──────────────────────────────────────────────────────
async function init() {
  const params = new URLSearchParams(window.location.search);
  const onboard = params.get('onboard');
  window.history.replaceState({}, '', window.location.pathname);
  try {
    const res = await fetch(`${API}/auth/me`, { credentials: 'include' });
    if (!res.ok) { showScreen('screen-landing'); return; }
    currentUser = await res.json();
    userTags = currentUser.tags || [];
    if (onboard === '1' || !currentUser.onboarded) {
      buildOnboardTags();
      showScreen('screen-onboard');
    } else {
      document.getElementById('dash-user').textContent = currentUser.name || currentUser.email;
      showScreen('screen-dashboard');
    }
  } catch { showScreen('screen-landing'); }
}

// ── Request Access ────────────────────────────────────────────
// Opens Gmail compose pre-filled with the user's requested email
function showRequestAccess() {
  const box = document.getElementById('request-box');
  box.style.display = box.style.display === 'none' ? 'block' : 'none';
}

function buildRequestLink() {
  const email = document.getElementById('request-email-input').value.trim();
  if (!email) { alert('Please enter your Gmail address.'); return; }
  const subject = encodeURIComponent('Request Access from QuickBrief');
  const body = encodeURIComponent(
    `Hello,\n\nI would like to request access to QuickBrief.\n\nEmail ID to add in Google Cloud Console: ${email}\n\nPlease approve my access.\n\nThank you.`
  );
  const gmailURL = `https://mail.google.com/mail/?view=cm&fs=1&to=asithakutala@gmail.com&su=${subject}&body=${body}`;
  window.open(gmailURL, '_blank');
}

function showRequestInline() {
  const box = document.getElementById('inline-request-box');
  box.style.display = box.style.display === 'none' ? 'block' : 'none';
}

function buildInlineRequestLink() {
  const email = document.getElementById('inline-request-email').value.trim();
  if (!email) { alert('Please enter your Gmail address.'); return; }
  const subject = encodeURIComponent('Request Access from QuickBrief');
  const body = encodeURIComponent(
    `Hello,\n\nI would like to request access to QuickBrief.\n\nEmail ID to add in Google Cloud Console: ${email}\n\nPlease approve my access.\n\nThank you.`
  );
  const gmailURL = `https://mail.google.com/mail/?view=cm&fs=1&to=asithakutala@gmail.com&su=${subject}&body=${body}`;
  window.open(gmailURL, '_blank');
}

// ── Logout ────────────────────────────────────────────────────
async function doLogout() {
  await fetch(`${API}/auth/logout`, { credentials: 'include' });
  currentUser = null; allMessages = []; userTags = [];
  showScreen('screen-landing');
}

// ── Onboarding ────────────────────────────────────────────────
let obTagCount = 0;
function buildOnboardTags() {
  document.getElementById('ob-tags-list').innerHTML = '';
  obTagCount = 0;
  addOnboardTag('Academic', 'assignment, deadline, exam, faculty, marks, vtop');
  addOnboardTag('Placement', 'internship, placement, hiring, resume, interview, job');
}

function addOnboardTag(name = '', keywords = '') {
  obTagCount++;
  const id = obTagCount;
  const div = document.createElement('div');
  div.className = 'ob-tag-row';
  div.id = `ob-tag-${id}`;
  div.innerHTML = `
    <input type="text" placeholder="Tag name (e.g. Academic)" value="${name}" id="ob-tname-${id}"/>
    <input type="text" placeholder="Keywords, comma separated" value="${keywords}" id="ob-tkw-${id}" style="flex:2"/>
    <button class="ob-remove-btn" onclick="document.getElementById('ob-tag-${id}').remove()">&#10005;</button>
  `;
  document.getElementById('ob-tags-list').appendChild(div);
}

async function doOnboard() {
  const btn = document.querySelector('#screen-onboard .auth-btn');
  setButtonLoading(btn, true, 'Saving…');

  const whatsapp = document.getElementById('ob-whatsapp').value.trim();
  const tags = [];
  document.querySelectorAll('[id^="ob-tag-"]').forEach(row => {
    const id = row.id.split('-')[2];
    const name = document.getElementById(`ob-tname-${id}`)?.value.trim();
    const kw = document.getElementById(`ob-tkw-${id}`)?.value;
    const keywords = kw ? kw.split(',').map(k => k.trim()).filter(Boolean) : [];
    if (name) tags.push({ name, keywords, color: COLORS[tags.length % COLORS.length] });
  });
  try {
    await fetch(`${API}/onboard`, {
      method: 'POST', credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ whatsapp, tags })
    });
    const me = await fetch(`${API}/auth/me`, { credentials: 'include' });
    currentUser = await me.json();
    userTags = currentUser.tags || [];
    document.getElementById('dash-user').textContent = currentUser.name || currentUser.email;
    showScreen('screen-dashboard');
  } catch {
    alert('Could not save. Please try again.');
  } finally {
    setButtonLoading(btn, false, 'Continue to Inbox');
  }
}

// ── Tags Manager ──────────────────────────────────────────────
async function loadTags() {
  showScreen('screen-tags');
  const res = await fetch(`${API}/tags`, { credentials: 'include' });
  const data = await res.json();
  userTags = data.tags;
  renderTagsGrid();
}

function renderTagsGrid() {
  const grid = document.getElementById('tags-grid');
  if (!userTags.length) {
    grid.innerHTML = '<p style="color:var(--lav-400);font-size:14px">No tags yet. Click "+ New Tag" to create one.</p>';
    return;
  }
  grid.innerHTML = `<div class="tags-grid">${userTags.map(tag => `
    <div class="tag-card">
      <div class="tag-card-header">
        <div class="tag-dot" style="background:${tag.color}"></div>
        <div class="tag-card-name">${escapeHtml(tag.name)}</div>
      </div>
      <div class="tag-keywords">
        ${tag.keywords.map(k => `<span class="tag-kw">${escapeHtml(k)}</span>`).join('')}
      </div>
      <div class="tag-actions">
        <button class="tag-edit-btn" onclick="openTagModal(${tag.id})">Edit</button>
        <button class="tag-del-btn" onclick="deleteTag(${tag.id})">Delete</button>
      </div>
    </div>
  `).join('')}</div>`;
}

function openTagModal(tagId = null) {
  document.getElementById('tag-modal').style.display = 'flex';
  document.getElementById('modal-tag-id').value = tagId || '';
  const swatches = document.getElementById('color-swatches');
  swatches.innerHTML = COLORS.map(c =>
    `<div class="color-swatch" style="background:${c}" data-color="${c}" onclick="selectColor('${c}')"></div>`
  ).join('');
  if (tagId) {
    const tag = userTags.find(t => t.id === tagId);
    if (tag) {
      document.getElementById('modal-tag-name').value = tag.name;
      document.getElementById('modal-tag-keywords').value = tag.keywords.join(', ');
      selectColor(tag.color);
      document.querySelector('.modal-title').textContent = 'Edit Tag';
    }
  } else {
    document.getElementById('modal-tag-name').value = '';
    document.getElementById('modal-tag-keywords').value = '';
    selectColor('#7c3aed');
    document.querySelector('.modal-title').textContent = 'Create Tag';
  }
}

function selectColor(c) {
  selectedColor = c;
  document.getElementById('modal-tag-color').value = c;
  document.querySelectorAll('.color-swatch').forEach(s => {
    s.classList.toggle('selected', s.dataset.color === c);
  });
}

function closeTagModal() {
  document.getElementById('tag-modal').style.display = 'none';
}

async function saveTag() {
  const saveBtn = document.querySelector('#tag-modal .auth-btn');
  setButtonLoading(saveBtn, true, 'Saving…');

  const tagId   = document.getElementById('modal-tag-id').value;
  const name    = document.getElementById('modal-tag-name').value.trim();
  const kw      = document.getElementById('modal-tag-keywords').value;
  const keywords = kw.split(',').map(k => k.trim()).filter(Boolean);
  const color   = document.getElementById('modal-tag-color').value || '#7c3aed';

  if (!name) {
    alert('Please enter a tag name.');
    setButtonLoading(saveBtn, false, 'Save Tag');
    return;
  }

  const url    = tagId ? `${API}/tags/${tagId}` : `${API}/tags`;
  const method = tagId ? 'PUT' : 'POST';

  try {
    await fetch(url, {
      method, credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, keywords, color })
    });
    closeTagModal();
    // Refresh userTags so the dashboard "+ Add Group" also sees latest tags
    const res = await fetch(`${API}/tags`, { credentials: 'include' });
    const data = await res.json();
    userTags = data.tags;
    // If on tags screen, re-render grid
    if (document.getElementById('screen-tags').style.display !== 'none') {
      renderTagsGrid();
    }
  } catch {
    alert('Could not save tag. Please try again.');
  } finally {
    setButtonLoading(saveBtn, false, 'Save Tag');
  }
}

async function deleteTag(tagId) {
  if (!confirm('Delete this tag?')) return;
  const card = document.querySelector(`[onclick="deleteTag(${tagId})"]`)?.closest('.tag-card');
  if (card) card.style.opacity = '0.5';
  try {
    await fetch(`${API}/tags/${tagId}`, { method: 'DELETE', credentials: 'include' });
    loadTags();
  } catch {
    alert('Could not delete tag. Please try again.');
    if (card) card.style.opacity = '1';
  }
}

// ── Email Inbox ───────────────────────────────────────────────
async function loadMessages() {
  showScreen('screen-email');
  activeTagFilter = null;
  document.getElementById('email-user').textContent = currentUser?.email || '';
  const list   = document.getElementById('message-list');
  const status = document.getElementById('status');
  list.innerHTML = '<div class="loading">Fetching and classifying your inbox… (may take 15–30 seconds)</div>';
  status.textContent = '';
  buildTagFilterBar();

  try {
    const controller = new AbortController();
    const timeout    = setTimeout(() => controller.abort(), 120000);
    const res = await fetch(`${API}/messages?limit=20`, {
      credentials: 'include',
      signal: controller.signal,
    });
    clearTimeout(timeout);

    if (res.status === 401) { list.innerHTML = '<div class="empty">Session expired. Please log in again.</div>'; return; }
    if (res.status === 403) { list.innerHTML = '<div class="empty">Gmail not connected. Please sign out and sign in again with Google.</div>'; return; }
    if (!res.ok) {
      const d = await res.json().catch(() => ({}));
      list.innerHTML = `<div class="empty">Error: ${d.detail || res.statusText}</div>`;
      return;
    }

    const data = await res.json();
    allMessages = data.messages;
    status.textContent = `${allMessages.length} messages loaded`;
    renderMessages('all');
  } catch (e) {
    list.innerHTML = e.name === 'AbortError'
      ? '<div class="empty">Timed out. Try Refresh.</div>'
      : '<div class="empty">Could not connect to backend.</div>';
  }
}

// ── Tag filter bar ────────────────────────────────────────────
function buildTagFilterBar() {
  const old = document.getElementById('tag-filter-bar');
  if (old) old.remove();
  if (!userTags.length) return;

  const bar = document.createElement('div');
  bar.id        = 'tag-filter-bar';
  bar.className = 'app-filters';
  bar.style.marginTop = '-8px';
  bar.innerHTML = `
    <span style="font-size:11px;color:var(--lav-400);align-self:center;margin-right:4px">Tags:</span>
    <button class="filter-btn tag-filter-btn active" onclick="filterByTag(null, this)">All Tags</button>
    ${userTags.map(tag => `
      <button class="filter-btn tag-filter-btn"
        style="border-color:${tag.color};color:${tag.color}"
        onclick="filterByTag('${escapeHtml(tag.name)}', this)">
        <span style="display:inline-block;width:7px;height:7px;border-radius:50%;background:${tag.color};margin-right:5px;vertical-align:middle"></span>${escapeHtml(tag.name)}
      </button>
    `).join('')}
  `;
  document.getElementById('email-priority-filters').insertAdjacentElement('afterend', bar);
}

function filterByTag(tagName, btn) {
  activeTagFilter = tagName;
  document.querySelectorAll('.tag-filter-btn').forEach(b => b.classList.remove('active'));
  if (btn) btn.classList.add('active');
  applyFilters();
}

function filterMessages(priority, btn) {
  currentFilter = priority;
  document.querySelectorAll('#email-priority-filters .filter-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  applyFilters();
}

function applyFilters() {
  let filtered = allMessages;
  if (currentFilter !== 'all') {
    filtered = filtered.filter(m => m.priority === currentFilter);
  }
  if (activeTagFilter) {
    filtered = filtered.filter(m => m.matched_tags && m.matched_tags.includes(activeTagFilter));
  }
  renderFilteredMessages(filtered);
}

function renderMessages(filter) {
  currentFilter = filter;
  applyFilters();
}

function renderFilteredMessages(filtered) {
  const list   = document.getElementById('message-list');
  const status = document.getElementById('status');

  let label = `${allMessages.length} messages loaded`;
  if (currentFilter !== 'all' || activeTagFilter) {
    label += ` — showing ${filtered.length}`;
    if (activeTagFilter) label += ` in tag "${activeTagFilter}"`;
  }
  status.textContent = label;

  if (!filtered.length) {
    list.innerHTML = '<div class="empty">No messages in this category.</div>';
    return;
  }

  list.innerHTML = filtered.map(msg => `
    <div class="card" id="card-${msg.id}">
      <div class="card-top">
        <span class="sender">${escapeHtml(msg.sender)}</span>
        <span class="badge badge-${msg.priority}">${BADGE_LABELS[msg.priority] || msg.priority}</span>
      </div>
      <div class="subject">${escapeHtml(msg.subject)}</div>
      ${msg.matched_tags && msg.matched_tags.length ? `
        <div class="matched-tags">
          ${msg.matched_tags.map(t => {
            const tag = userTags.find(ut => ut.name === t);
            return `<span class="matched-tag-pill"
              style="background:${tag ? tag.color : '#7c3aed'};cursor:pointer"
              title="Filter by tag: ${escapeHtml(t)}"
              onclick="quickFilterByTag('${escapeHtml(t)}')">${escapeHtml(t)}</span>`;
          }).join('')}
        </div>` : ''}
      <div class="summary">${escapeHtml(msg.summary)}</div>
      <div class="date">${escapeHtml(msg.date)}</div>
      <div class="card-actions">
        <a class="btn-view" href="${escapeHtml(msg.gmail_url)}" target="_blank" rel="noopener">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="currentColor"><path d="M19 19H5V5h7V3H5a2 2 0 00-2 2v14a2 2 0 002 2h14a2 2 0 002-2v-7h-2v7zM14 3v2h3.59l-9.83 9.83 1.41 1.41L19 6.41V10h2V3h-7z"/></svg>
          View in Gmail
        </a>
        <button class="btn-read" onclick="markRead('${msg.id}')">&#10003; Mark as Read</button>
      </div>
    </div>
  `).join('');
}

function quickFilterByTag(tagName) {
  activeTagFilter = tagName;
  document.querySelectorAll('.tag-filter-btn').forEach(b => {
    const label = b.textContent.trim();
    b.classList.toggle('active', label === tagName || (tagName === null && label === 'All Tags'));
  });
  applyFilters();
  const bar = document.getElementById('tag-filter-bar');
  if (bar) bar.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

async function markRead(emailId) {
  await fetch(`${API}/messages/read`, {
    method: 'POST', credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email_id: emailId })
  });
  allMessages = allMessages.filter(m => m.id !== emailId);
  const card = document.getElementById(`card-${emailId}`);
  if (card) {
    card.style.opacity     = '0';
    card.style.transition  = 'opacity .3s';
    setTimeout(() => card.remove(), 300);
  }
  document.getElementById('status').textContent = `${allMessages.length} messages loaded`;
}

// ── WhatsApp (disabled) ───────────────────────────────────────
async function loadWhatsApp() {
  showScreen('screen-whatsapp');
}

// ── Helpers ───────────────────────────────────────────────────
function escapeHtml(str) {
  if (!str) return '';
  return str
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function setButtonLoading(btn, loading, loadingText) {
  if (!btn) return;
  if (loading) {
    btn.dataset.originalText = btn.textContent;
    btn.textContent  = loadingText;
    btn.disabled     = true;
    btn.style.opacity = '0.7';
    btn.style.cursor  = 'not-allowed';
  } else {
    btn.textContent  = btn.dataset.originalText || loadingText;
    btn.disabled     = false;
    btn.style.opacity = '';
    btn.style.cursor  = '';
  }
}

init();