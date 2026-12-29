const $ = (id) => document.getElementById(id);
const icons = {
  plus: '<path d="M12 5v14M5 12h14"/>',
  close: '<path d="m6 6 12 12M6 18 18 6"/>',
  'arrow-up': '<path d="M12 19V5m-6 6 6-6 6 6"/>',
  chat: '<path d="M20 11.5a8 8 0 0 1-8 8H5l-3 2v-10a9 9 0 0 1 18 0Z"/><path d="M7 10h8M7 14h5"/>',
  file: '<path d="M14 3H5v18h14V8Zm0 0v6h5M8 13h8M8 17h5"/>',
  files: '<path d="M14 6H5v15h14V11Zm0 0v5h5M9 3h8l5 5v10"/>',
  search: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/>',
  chart: '<path d="M4 3v18h17M8 16v-5m5 5V6m5 10V9"/>',
  sparkle: '<path d="M12 3c0 6-3 9-9 9 6 0 9 3 9 9 0-6 3-9 9-9-6 0-9-3-9-9ZM19 2v4m-2-2h4"/>',
  shield: '<path d="m12 3 8 3v5c0 5-4 8-8 10-4-2-8-5-8-10V6Z"/><path d="m8 12 3 3 5-6"/>',
  settings: '<path d="m9 3-.6 2.5-2 .9L4 6l-2 4 2 1.5v2L2 15l2 4 2.4-.4 2 .9L9 22h6l.6-2.5 2-.9L20 19l2-4-2-1.5v-2L22 10l-2-4-2.4.4-2-.9L15 3Z"/><circle cx="12" cy="12.5" r="3"/>',
  upload: '<path d="M12 16V3m-5 5 5-5 5 5M4 15v6h16v-6"/>',
  book: '<path d="M12 5c-3-2-6-2-10-1v15c4-1 7-1 10 1 3-2 6-2 10-1V4c-4-1-7-1-10 1Zm0 0v15"/>',
  grid: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
  quote: '<path d="M10 5H4v8h6v-3H7c0-2 1-3 3-5ZM21 5h-6v8h6v-3h-3c0-2 1-3 3-5Z"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7v.1"/>',
  refresh: '<path d="M20 10a8 8 0 0 0-14-4L3 9m0-6v6h6M4 14a8 8 0 0 0 14 4l3-3m0 6v-6h-6"/>',
};
function icon(name) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  node.setAttribute('viewBox', '0 0 24 24');
  node.setAttribute('aria-hidden', 'true');
  node.innerHTML = icons[name] || icons.file; // Only the fixed icon definitions above become markup.
  return node;
}
document.querySelectorAll('[data-icon]').forEach((node) => node.replaceChildren(icon(node.dataset.icon)));
function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = String(text);
  return node;
}
const state = {
  config: null, token: '', identity: '', view: 'chat', operations: new Set(),
  uploaded: [], searchResults: null, searchQuery: '', usageLoaded: false,
  upload: null,
};
let toastTimer;
function toast(message, error = false) {
  clearTimeout(toastTimer);
  $('toast').textContent = message;
  $('toast').classList.toggle('error', error);
  $('toast').hidden = false;
  toastTimer = setTimeout(() => { $('toast').hidden = true; }, 7000);
}
function feedback(id, message, error = false) {
  $(id).textContent = message;
  $(id).classList.toggle('error', error);
}
function begin(operation) { state.operations.add(operation); updateControls(); }
function end(operation) { state.operations.delete(operation); updateControls(); }
function updateControls() {
  const mutating = state.operations.has('chat') || state.operations.has('upload');
  $('send-button').disabled = mutating || !state.token || !state.config?.agent_configured || !$('message').value.trim();
  $('new-chat').disabled = mutating;
  ['top-upload', 'composer-upload', 'documents-upload'].forEach((id) => { $(id).disabled = mutating; });
  $('connection-button').disabled = state.operations.size > 0;
  $('save-settings').disabled = state.operations.size > 0;
  $('search-button').disabled = state.operations.has('search');
  $('search-query').disabled = state.operations.has('search');
  $('refresh-usage').disabled = state.operations.has('usage');
  $('usage-days').disabled = state.operations.has('usage');
  $('message').disabled = state.operations.has('chat');
  $('upload-submit').disabled = state.operations.has('upload');
  $('document-title').disabled = state.operations.has('upload');
  $('upload-file').disabled = state.operations.has('upload');
  $('upload-dialog').querySelectorAll('.close-dialog').forEach((node) => { node.disabled = state.operations.has('upload'); });
  const count = $('message').value.length;
  $('character-count').textContent = `${count.toLocaleString()} / 4,000`;
}
async function api(path, options = {}) {
  const { json, auth = true, timeout = 20000, ...request } = options;
  if (auth && !state.token) throw new Error('Connect an account in workspace settings to continue.');
  const headers = new Headers(request.headers);
  if (auth) headers.set('Authorization', `Bearer ${state.token}`);
  if (json !== undefined) { headers.set('Content-Type', 'application/json'); request.body = JSON.stringify(json); }
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeout);
  try {
    const response = await fetch(path, { ...request, headers, cache: 'no-store', signal: controller.signal });
    let data;
    try { data = await response.json(); }
    catch { throw new Error('The server returned an unexpected response. Check that the document platform is running at this address.'); }
    if (!response.ok) {
      if (response.status === 401) throw new Error('Your access token was rejected. Open workspace settings to connect again.');
      if (response.status === 502) throw new Error('The model provider could not complete this run. Check your model credentials and configuration. Inspect document state before retrying.');
      const detail = typeof data.detail === 'string' ? data.detail : `The request failed (HTTP ${response.status}).`;
      throw new Error(detail);
    }
    return data;
  } catch (error) {
    if (error.name === 'AbortError') throw new Error('The request timed out. Check document state before retrying an upload or agent request.');
    if (error instanceof TypeError) throw new Error('Cannot reach the API. Check that the server is running, then try again.');
    throw error;
  } finally { clearTimeout(timer); }
}
function showView(view) {
  state.view = view;
  document.querySelectorAll('.view').forEach((node) => { node.hidden = node.id !== `view-${view}`; });
  document.querySelectorAll('[data-view]').forEach((node) => {
    node.classList.toggle('active', node.dataset.view === view);
    if (node.dataset.view === view) node.setAttribute('aria-current', 'page');
    else node.removeAttribute('aria-current');
  });
  $('page-name').textContent = { chat: 'Conversation', documents: 'Documents', usage: 'Usage & insights' }[view];
  if (view === 'documents') renderDocuments();
  if (view === 'usage' && !state.usageLoaded && !state.operations.has('usage')) loadUsage();
}
function showSettings() {
  $('local-identity-field').hidden = !state.config?.local_auth;
  $('local-identity').value = state.config?.local_auth && state.identity !== 'custom' ? state.identity : 'custom';
  $('bearer-token').value = state.identity === 'custom' ? state.token : '';
  $('token-field').hidden = state.config?.local_auth && $('local-identity').value !== 'custom';
  const model = state.config?.model || 'the configured model';
  $('model-config-description').textContent = state.config?.agent_configured
    ? `${model} has provider credentials configured. The provider is contacted when you send a message.`
    : `Add GOOGLE_API_KEY to the project’s .env file and restart the server to enable chat. Current model: ${model}.\n\nDocument uploads, search, and usage work without a model key.`;
  feedback('settings-feedback', '');
  if (!$('settings-dialog').open) $('settings-dialog').showModal();
}
function updateIdentity() {
  const users = {
    'dev-alice': ['Alice', 'tenant-a · Full local access', 'AL'],
    'dev-bob': ['Bob', 'tenant-a · Legal reader', 'BO'],
    'dev-mallory': ['Mallory', 'tenant-b · Local account', 'MA'],
    custom: ['Bearer token', 'Access checked per request', 'BT'],
  };
  const [name, subtitle, initials] = state.token ? users[state.identity] : ['Connect your account', 'Workspace settings', '?'];
  $('profile-name').textContent = name;
  $('profile-subtitle').textContent = subtitle;
  $('profile-avatar').textContent = initials;
  const hour = new Date().getHours();
  const greeting = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening';
  $('greeting').textContent = state.token && state.identity !== 'custom'
    ? `${greeting}, ${name}. LET’S MAKE THINGS CLEARER.`
    : 'A LITTLE LESS SEARCHING. A LOT MORE KNOWING.';
  let notice = '';
  if (!state.config) notice = 'Start the document platform server, then reload this page to connect.';
  else if (!state.token) notice = 'Connect an account to start working with your documents.';
  else if (!state.config.agent_configured) notice = 'Chat needs a model connection. Upload and search are available now.';
  $('setup-notice').hidden = !notice;
  $('setup-notice-text').textContent = notice;
  updateControls();
}
function ensureAccount() {
  if (state.token) return true;
  showSettings();
  return false;
}
function clearChat() {
  $('messages').replaceChildren();
  $('welcome').hidden = false;
  $('view-chat').classList.remove('has-messages');
  $('message').value = '';
  updateControls();
}
function addMessage(kind, text, runId) {
  const article = element('article', `message message-${kind}`);
  if (kind !== 'user') {
    const header = element('div', 'message-header');
    const badge = element('span', 'message-badge');
    badge.append(icon('sparkle'));
    header.append(badge, element('span', '', 'Document orchestrator'));
    article.append(header);
  } else article.setAttribute('aria-label', 'Your message');
  article.append(element('div', 'message-body', text));
  if (runId) article.append(element('div', 'message-meta', `Run ${runId}`));
  $('messages').append(article);
  return article;
}
async function sendMessage(event) {
  event.preventDefault();
  const message = $('message').value.trim();
  if (!message || state.operations.has('chat') || state.operations.has('upload')) return;
  if (!ensureAccount()) return;
  if (!state.config?.agent_configured) { showSettings(); return; }
  $('welcome').hidden = true;
  $('view-chat').classList.add('has-messages');
  addMessage('user', message);
  $('message').value = '';
  begin('chat');
  const pending = addMessage('agent', '');
  pending.querySelector('.message-body').append(element('div', 'thinking', 'Your document team is working on it…'));
  pending.scrollIntoView({ block: 'nearest' });
  try {
    const result = await api('/v1/agent/runs', { method: 'POST', json: { message }, timeout: 100000 });
    pending.remove();
    addMessage('agent', result.answer, result.run_id);
  } catch (error) {
    pending.remove();
    addMessage('error', error.message);
  } finally {
    state.usageLoaded = false;
    end('chat');
    if (state.view === 'chat') $('message').focus({ preventScroll: true });
  }
}
function emptyState(target, heading, description, symbol = 'files') {
  const box = element('div', 'empty-state');
  const emblem = element('span');
  emblem.append(icon(symbol));
  box.append(emblem, element('h3', '', heading), element('p', '', description));
  target.replaceChildren(box);
}
function renderDocuments() {
  const items = state.searchResults === null ? state.uploaded : state.searchResults;
  $('results-title').textContent = state.searchResults === null ? 'Documents uploaded this session' : `Results for “${state.searchQuery}”`;
  $('results-count').textContent = `${items.length} document${items.length === 1 ? '' : 's'}`;
  if (state.searchResults === null) $('search-note').textContent = 'Search your workspace to find documents from earlier sessions.';
  const target = $('document-results');
  if (!items.length) {
    emptyState(target, state.searchResults === null ? 'A little knowledge goes a long way.' : 'No documents found.',
      state.searchResults === null ? 'Upload your first text document, or search for something already in your workspace.' : 'Try another phrase. Results include only the documents your current account can read.');
    return;
  }
  target.replaceChildren();
  for (const doc of items) {
    const card = element('button', 'document-card');
    card.type = 'button';
    const emblem = element('span', 'agent-icon sage');
    emblem.append(icon('file'));
    const copy = element('div', 'document-copy');
    copy.append(element('strong', '', doc.title), element('p', '', doc.excerpt));
    const revision = doc.revision == null ? 'Uploaded this session' : `Revision ${doc.revision}`;
    copy.append(element('small', '', `${revision} · ${doc.document_id}`));
    card.append(emblem, copy, element('span', 'suggestion-arrow', '↗'));
    card.addEventListener('click', () => readDocument(doc.document_id));
    target.append(card);
  }
}
async function searchDocuments(event) {
  event.preventDefault();
  const query = $('search-query').value.trim();
  if (!query || state.operations.has('search') || !ensureAccount()) return;
  begin('search');
  $('search-button').textContent = 'Searching…';
  try {
    const result = await api('/v1/search', { method: 'POST', json: { query } });
    state.searchResults = result.items;
    state.searchQuery = query;
    renderDocuments();
    $('search-note').textContent = result.source === 'local_sql'
      ? 'Local text search · Every result is checked against your current document permissions.'
      : 'Elasticsearch · Every result is checked against your current document permissions. Index updates may be pending.';
  } catch (error) { toast(error.message, true); }
  finally { $('search-button').textContent = 'Search'; end('search'); }
}
async function readDocument(id) {
  const operation = `read:${id}`;
  if (state.operations.has(operation)) return;
  begin(operation);
  try {
    const doc = await api(`/v1/documents/${encodeURIComponent(id)}`);
    $('document-title-heading').textContent = doc.title;
    $('document-metadata').textContent = `${doc.document_id} · Revision ${doc.revision}`;
    $('document-text').textContent = doc.text;
    $('document-truncation').hidden = !doc.truncated;
    if (!$('document-dialog').open) $('document-dialog').showModal();
  } catch (error) { toast(error.message, true); }
  finally { end(operation); }
}
function openUpload() {
  if (!ensureAccount()) return;
  if (state.operations.has('chat') || state.operations.has('upload')) return;
  $('upload-form').reset();
  state.upload = { file: null, key: null, session: null, bytesSent: false, title: '' };
  $('file-label').textContent = 'Choose a text document';
  $('file-description').textContent = `or drop it here · .txt · up to ${((state.config?.max_upload_bytes || 1048576) / 1048576).toLocaleString()} MiB`;
  feedback('upload-feedback', '');
  $('upload-submit').textContent = 'Upload document';
  $('upload-dialog').showModal();
}
function chooseFile(file) {
  if (!file || !state.upload) return;
  state.upload = { file, key: null, session: null, bytesSent: false, title: '' };
  $('file-label').textContent = file.name;
  $('file-description').textContent = `${(file.size / 1024).toLocaleString(undefined, { maximumFractionDigits: 1 })} KiB · UTF-8 text`;
  if (!$('document-title').value.trim()) $('document-title').value = file.name.replace(/\.txt$/i, '').slice(0, 200);
  feedback('upload-feedback', '');
}
function uniqueId() {
  if (crypto.randomUUID) return crypto.randomUUID();
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, '0')).join('');
}
async function uploadDocument(event) {
  event.preventDefault();
  if (state.operations.has('upload') || state.operations.has('chat') || !ensureAccount()) return;
  const upload = state.upload;
  const title = $('document-title').value.trim();
  if (!upload?.file || !title) { feedback('upload-feedback', 'Choose a file and add a document title.', true); return; }
  const limit = state.config?.max_upload_bytes || 1048576;
  if (upload.file.size > limit) { feedback('upload-feedback', `Choose a text document up to ${(limit / 1048576).toLocaleString()} MiB.`, true); return; }
  begin('upload');
  try {
    const bytes = await upload.file.arrayBuffer();
    let text;
    try { text = new TextDecoder('utf-8', { fatal: true }).decode(bytes); }
    catch { throw new Error('Choose a UTF-8 text file. This file could not be decoded.'); }
    if (text.includes('\0')) throw new Error('This file contains binary data. Choose a plain UTF-8 text document.');
    if (upload.title !== title) {
      upload.title = title;
      upload.key = uniqueId();
      upload.session = null;
      upload.bytesSent = false;
    }
    if (!upload.session) {
      feedback('upload-feedback', 'Creating an upload session…');
      upload.session = await api('/v1/documents/upload-sessions', {
        method: 'POST', json: { title }, headers: { 'Idempotency-Key': upload.key },
      });
    }
    const id = upload.session.document_id;
    if (!upload.bytesSent) {
      feedback('upload-feedback', 'Sending your document…');
      await api(`/v1/documents/${encodeURIComponent(id)}/content`, {
        method: 'PUT', headers: { 'Content-Type': 'text/plain; charset=utf-8' }, body: bytes,
      });
      upload.bytesSent = true;
    }
    feedback('upload-feedback', 'Completing the upload…');
    await api(`/v1/documents/${encodeURIComponent(id)}/complete`, { method: 'POST' });
    state.uploaded = state.uploaded.filter((doc) => doc.document_id !== id);
    state.uploaded.unshift({ document_id: id, title, excerpt: 'Upload complete. External search indexes may still be updating.' });
    state.searchResults = null;
    state.usageLoaded = false;
    $('upload-dialog').close();
    showView('documents');
    toast('Document uploaded. Your agents can now read it. Search indexing may still be pending.');
  } catch (error) {
    const reference = upload.session ? `\nDocument ID: ${upload.session.document_id}. Retrying resumes this upload.` : '';
    feedback('upload-feedback', error.message + reference, true);
    $('upload-submit').textContent = 'Retry upload';
  } finally { end('upload'); }
}
async function loadUsage() {
  if (state.operations.has('usage')) return;
  if (!state.token) {
    emptyState($('usage-results'), 'Connect to see your activity.', 'Choose an account in workspace settings. Usage is available to accounts with the analyst role.', 'chart');
    return;
  }
  begin('usage');
  $('usage-results').replaceChildren(element('p', 'view-note', 'Loading workspace activity…'));
  try {
    const days = $('usage-days').value;
    const result = await api(`/v1/analytics/usage?days=${encodeURIComponent(days)}`);
    const target = $('usage-results');
    target.replaceChildren();
    const total = result.rows.reduce((sum, row) => sum + Number(row.count), 0);
    const summary = element('div', 'usage-total');
    summary.append(element('p', '', `DOCUMENT EVENTS · LAST ${days} DAYS`), element('strong', '', total.toLocaleString()), element('small', '', 'events in your tenant'));
    target.append(summary);
    if (result.rows.length) {
      const table = element('table', 'usage-table');
      const head = element('thead');
      const header = element('tr');
      header.append(element('th', '', 'EVENT TYPE'), element('th', '', 'COUNT'));
      head.append(header);
      const body = element('tbody');
      const names = { DocumentAvailable: 'Documents made available', PermissionsChanged: 'Permission updates', DocumentDeleted: 'Documents deleted' };
      for (const row of result.rows) {
        const tr = element('tr');
        tr.append(element('td', '', names[row.kind] || row.kind), element('td', '', Number(row.count).toLocaleString()));
        body.append(tr);
      }
      table.append(head, body);
      target.append(table);
    } else emptyState(target.appendChild(element('div')), 'A fresh page.', 'No document events in this period. Upload a document to get started.', 'chart');
    target.append(element('p', 'usage-source', result.source === 'local_outbox'
      ? 'Source: local transactional outbox. These counts cover document availability, permission updates, and deletion events.'
      : 'Source: ClickHouse. Counts are eventually consistent and may lag recent changes.'));
    state.usageLoaded = true;
  } catch (error) { $('usage-results').replaceChildren(element('div', 'inline-error', error.message)); }
  finally { end('usage'); }
}

document.querySelectorAll('[data-view]').forEach((node) => node.addEventListener('click', () => showView(node.dataset.view)));
$('new-chat').addEventListener('click', () => { clearChat(); showView('chat'); $('message').focus(); });
$('connection-button').addEventListener('click', showSettings);
$('setup-button').addEventListener('click', showSettings);
$('local-identity').addEventListener('change', () => { $('token-field').hidden = $('local-identity').value !== 'custom'; });
$('settings-form').addEventListener('submit', (event) => {
  event.preventDefault();
  if (state.operations.size) { feedback('settings-feedback', 'Wait for the current request to finish before changing accounts.', true); return; }
  const identity = state.config?.local_auth ? $('local-identity').value : 'custom';
  const token = identity === 'custom' ? $('bearer-token').value.trim().replace(/^Bearer\s+/i, '') : identity;
  if (!token) { feedback('settings-feedback', 'Enter a bearer token to connect.', true); return; }
  if (/[\r\n]/.test(token)) { feedback('settings-feedback', 'Enter the access token on a single line.', true); return; }
  state.identity = identity;
  state.token = token;
  state.uploaded = [];
  state.searchResults = null;
  state.searchQuery = '';
  state.usageLoaded = false;
  state.upload = null;
  $('upload-form').reset();
  feedback('upload-feedback', '');
  $('file-label').textContent = 'Choose a text document';
  $('search-query').value = '';
  $('document-results').replaceChildren();
  $('usage-results').replaceChildren();
  $('document-text').textContent = '';
  $('document-title-heading').textContent = 'Document';
  $('document-metadata').textContent = '';
  clearChat();
  updateIdentity();
  $('bearer-token').value = '';
  $('settings-dialog').close();
  showView(state.view);
  toast('Account selected. Each request is authorized by the server.');
});
document.querySelectorAll('.close-dialog').forEach((node) => node.addEventListener('click', () => node.closest('dialog').close()));
$('upload-dialog').addEventListener('cancel', (event) => { if (state.operations.has('upload')) event.preventDefault(); });
['top-upload', 'composer-upload', 'documents-upload'].forEach((id) => $(id).addEventListener('click', openUpload));
$('upload-file').addEventListener('change', () => chooseFile($('upload-file').files[0]));
$('file-drop').addEventListener('dragover', (event) => { event.preventDefault(); if (!state.operations.has('upload')) $('file-drop').classList.add('drag-over'); });
$('file-drop').addEventListener('dragleave', () => $('file-drop').classList.remove('drag-over'));
$('file-drop').addEventListener('drop', (event) => {
  event.preventDefault();
  $('file-drop').classList.remove('drag-over');
  if (state.operations.has('upload')) return;
  if (event.dataTransfer.files.length !== 1) { feedback('upload-feedback', 'Choose one text document at a time.', true); return; }
  $('upload-file').files = event.dataTransfer.files;
  chooseFile(event.dataTransfer.files[0]);
});
$('upload-form').addEventListener('submit', uploadDocument);
$('chat-form').addEventListener('submit', sendMessage);
$('message').addEventListener('input', updateControls);
$('message').addEventListener('keydown', (event) => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    if (!$('send-button').disabled) $('chat-form').requestSubmit();
  }
});
document.querySelectorAll('[data-prompt]').forEach((node) => node.addEventListener('click', () => {
  if (state.operations.has('chat')) return;
  showView('chat');
  $('message').value = node.dataset.prompt;
  updateControls();
  $('message').focus();
}));
$('search-form').addEventListener('submit', searchDocuments);
$('usage-days').addEventListener('change', loadUsage);
$('refresh-usage').addEventListener('click', loadUsage);
$('meet-agents').addEventListener('click', () => {
  showView('chat');
  $('agent-panel').classList.add('revealed', 'highlight');
  $('agent-panel').scrollIntoView({ block: 'nearest' });
  setTimeout(() => $('agent-panel').classList.remove('highlight'), 1800);
});
async function boot() {
  renderDocuments();
  try {
    state.config = await api('/ui/config', { auth: false });
    if (state.config.local_auth && !state.token) { state.token = 'dev-alice'; state.identity = 'dev-alice'; }
    $('connection-status').replaceChildren(element('i'), document.createTextNode('API connected'));
    $('connection-status').classList.add('connected');
    $('model-label').textContent = state.config.model;
  } catch {
    $('connection-status').replaceChildren(element('i'), document.createTextNode('API unavailable'));
    $('connection-status').classList.add('offline');
  }
  updateIdentity();
}
boot();
