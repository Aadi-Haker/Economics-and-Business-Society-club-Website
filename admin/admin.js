let csrfToken = '';
let mfaChallengeToken = '';
let pendingMfaSession = null;
let currentRole = '';
let currentUserLabel = '';
let currentUserId = null;
let currentPermissions = new Set();
let roleRecords = [];
let permissionCatalog = [];
let managedPermissionRecords = [];
let roleAdminRecords = [];
let activeView = 'applications';
let applicationRecords = [];
let messageRecords = [];
let memberRecords = [];
let memberYearRecords = [];
let memberActiveYear = 2083;
let selectedMemberYear = null;
let eventRecords = [];
let eventGalleryNextOffset = 0;
let eventGalleryTotal = 0;
let registrationRecords = [];
let galleryRecords = [];
let galleryCategories = [];
let announcementRecords = [];
let siteContentRecords = [];
let storedSiteSettingKeys = [];
let adminUserRecords = [];
let auditRecords = [];
let auditDeletableTotal = 0;
let recycleBinRecords = [];
let recycleBinTotal = 0;
let supportTicketRecords = [];
let selectedSupportTicket = null;
let assignmentRecords = [];
let executiveRecords = [];
let taskRecords = [];
let selectedEventSlug = '';
let selectedEventTitle = '';
let selectedMessage = null;
let listOffsets = Object.create(null);
const dashboardPageSize = 50;
const viewListKeys = {
  applications: 'applications',
  messages: 'messages',
  members: 'members',
  events: 'events',
  gallery: 'gallery',
  announcements: 'announcements',
  'site-content': 'siteContent',
  users: 'users',
  roles: 'roles',
  audit: 'audit',
  'recycle-bin': 'recycleBin',
  registrations: 'registrations',
  tickets: 'tickets'
};

const viewPermissions = {
  overview: ['dashboard:view'],
  platform: ['accounts:manage'],
  applications: ['applications:manage'],
  messages: ['contacts:manage'],
  members: ['members:manage', 'members:read'],
  events: ['events:manage', 'events:read', 'events:assigned_read'],
  gallery: ['gallery:manage', 'gallery:read'],
  announcements: ['announcements:manage', 'announcements:read'],
  homepage: ['site_content:manage'],
  'site-content': ['site_content:manage', 'site_content:read'],
  settings: ['settings:manage', 'site_content:manage'],
  users: ['accounts:manage'],
  roles: ['roles:manage'],
  audit: ['audit:read'],
  'recycle-bin': ['members:manage', 'events:manage', 'announcements:manage', 'gallery:manage', 'site_content:manage'],
  tickets: ['accounts:manage']
};

const hasPermission = permission => currentPermissions.has(permission);
const canView = view => view === 'platform' || view === 'users'
  ? currentRole === 'super_administrator' && hasPermission('accounts:manage')
  : (viewPermissions[view] || []).some(hasPermission);
const canManageMembers = () => hasPermission('members:manage');
const canManageEvents = () => hasPermission('events:manage');
const canDeleteEvents = () => hasPermission('events:delete');
const canManageGallery = () => hasPermission('gallery:manage');
const canManageAnnouncements = () => hasPermission('announcements:manage');
const canManageSiteContent = () => hasPermission('site_content:manage');
const isBoardMember = () => hasPermission('events:approve') && !hasPermission('accounts:manage');
const isExecutive = () => hasPermission('tasks:assigned_manage') && !hasPermission('tasks:manage');

async function apiRequest(path, options = {}) {
  const headers = new Headers(options.headers || {});
  if (options.body) headers.set('Content-Type', 'application/json');
  if (options.method && options.method !== 'GET' && csrfToken) headers.set('X-CSRF-Token', csrfToken);
  const response = await fetch(path, { ...options, headers, credentials: 'same-origin' });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(payload.detail || `Request failed (${response.status})`);
    error.status = response.status;
    error.retryAfter = Number(response.headers.get('Retry-After')) || 0;
    throw error;
  }
  if (payload.pagination) return { data: payload.data, pagination: payload.pagination };
  return payload.data;
}

function paginatedPath(path, listKey, filters = {}) {
  const url = new URL(path, window.location.origin);
  Object.entries(filters).forEach(([key, value]) => {
    if (value !== undefined && value !== null && String(value).trim() !== '') url.searchParams.set(key, String(value).trim());
  });
  url.searchParams.set('offset', String(listOffsets[listKey] || 0));
  url.searchParams.set('limit', String(dashboardPageSize));
  return `${url.pathname}${url.search}`;
}

function updatePagination(pagination) {
  const container = document.getElementById('records-pagination');
  const status = document.getElementById('records-page-status');
  if (!pagination) {
    container.hidden = true;
    return;
  }
  const offset = Number(pagination.offset) || 0;
  const limit = Number(pagination.limit) || dashboardPageSize;
  const total = Number(pagination.total) || 0;
  const previous = document.getElementById('records-previous');
  const next = document.getElementById('records-next');
  container.hidden = false;
  status.textContent = total
    ? `Showing ${offset + 1}–${Math.min(offset + limit, total)} of ${total}`
    : 'No matching records';
  previous.disabled = offset <= 0;
  next.disabled = offset + limit >= total;
}

function reloadFilteredList() {
  const listKey = viewListKeys[activeView];
  if (listKey) listOffsets[listKey] = 0;
  loadDashboard().catch(error => setMessage('dashboard-message', error.message));
}

function bindSearchFilter(id) {
  let timer;
  document.getElementById(id).addEventListener('input', () => {
    window.clearTimeout(timer);
    timer = window.setTimeout(reloadFilteredList, 250);
  });
}

const galleryMimeByExtension = {
  jpg: 'image/jpeg', jpeg: 'image/jpeg', png: 'image/png', webp: 'image/webp',
  mp4: 'video/mp4', webm: 'video/webm', ogg: 'video/ogg', ogv: 'video/ogg'
};
const galleryImageMimes = new Set(['image/jpeg', 'image/png', 'image/webp']);
const galleryVideoMimes = new Set(['video/mp4', 'video/webm', 'video/ogg']);

function galleryFileMime(file) {
  if (file.type) return file.type.toLowerCase();
  const extension = file.name.split('.').pop()?.toLowerCase();
  return galleryMimeByExtension[extension] || '';
}

function isSupportedGalleryFile(file, expectedType) {
  const mime = galleryFileMime(file);
  return expectedType === 'photo'
    ? galleryImageMimes.has(mime)
    : expectedType === 'video'
      ? galleryVideoMimes.has(mime)
      : galleryImageMimes.has(mime) || galleryVideoMimes.has(mime);
}

function uploadGalleryFile(path, file, method, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open(method, path);
    xhr.withCredentials = true;
    xhr.setRequestHeader('Content-Type', galleryFileMime(file));
    xhr.setRequestHeader('X-CSRF-Token', csrfToken);
    xhr.upload.addEventListener('progress', event => {
      if (event.lengthComputable) onProgress?.(event.loaded, event.total);
    });
    xhr.addEventListener('load', () => {
      let payload = {};
      try { payload = JSON.parse(xhr.responseText || '{}'); } catch (_) { /* Use the HTTP status message below. */ }
      if (xhr.status < 200 || xhr.status >= 300) {
        reject(new Error(payload.detail || `Upload failed (${xhr.status})`));
        return;
      }
      resolve(payload.data);
    });
    xhr.addEventListener('error', () => reject(new Error('Upload interrupted. Check the connection and try again.')));
    xhr.addEventListener('abort', () => reject(new Error('Upload was cancelled.')));
    xhr.send(file);
  });
}

async function downloadReport(format) {
  const reportType = document.getElementById('report-type').value;
  const fromDate = document.getElementById('report-from-date').value;
  const toDate = document.getElementById('report-to-date').value;
  const button = document.querySelector(`[data-report-format="${format}"]`);
  if (fromDate && toDate && fromDate > toDate) {
    setMessage('report-message', 'The from date must be on or before the through date.');
    document.getElementById('report-from-date').focus();
    return;
  }
  button.disabled = true;
  setMessage('report-message', 'Preparing report…', false);
  try {
    const query = new URLSearchParams({ format });
    if (fromDate) query.set('from_date', fromDate);
    if (toDate) query.set('to_date', toDate);
    const response = await fetch(`/api/v1/admin/reports/${encodeURIComponent(reportType)}?${query}`, {
      credentials: 'same-origin'
    });
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}));
      throw new Error(payload.detail || `Report could not be generated (${response.status}).`);
    }
    const blob = await response.blob();
    const contentDisposition = response.headers.get('Content-Disposition') || '';
    const filename = contentDisposition.match(/filename="?([^";]+)"?/i)?.[1] || `ccrc-${reportType}.${format}`;
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    setMessage('report-message', 'Report downloaded.', false);
  } catch (error) {
    setMessage('report-message', error.message);
  } finally {
    button.disabled = false;
  }
}

function setMessage(id, text, isError = true) {
  const target = document.getElementById(id);
  target.textContent = text;
  target.style.color = isError ? '#a61b1b' : '#166534';
}

function showDashboard(user) {
  ['login-panel', 'mfa-panel', 'reset-password-panel'].forEach(id => {
    document.getElementById(id).classList.add('hidden');
  });
  document.getElementById('dashboard').classList.remove('hidden');
  currentUserLabel = user.name || user.login_id || user.email || 'User';
  document.getElementById('account-label').textContent = `Signed in as ${currentUserLabel} · ${user.role.replaceAll('_', ' ')}`;
  currentRole = user.role;
  currentUserId = user.id;
  currentPermissions = new Set(user.permissions || []);
  const allowedViews = Object.keys(viewPermissions).filter(canView);
  activeView = canView('platform') ? 'platform' : (canView('applications') ? 'applications' : (canView('overview') ? 'overview' : (allowedViews[0] || 'events')));
  document.getElementById('platform-dashboard-root').classList.toggle('hidden', activeView !== 'platform');
  document.body.classList.toggle('platform-mode', activeView === 'platform');
  document.querySelectorAll('[data-view]').forEach(button => {
    button.hidden = !canView(button.dataset.view);
    button.setAttribute('aria-pressed', String(button.dataset.view === activeView));
  });
  document.querySelectorAll('.admin-nav').forEach(nav => {
    const hasVisibleView = [...nav.querySelectorAll('[data-view]')].some(button => !button.hidden);
    nav.hidden = !hasVisibleView;
    if (nav.previousElementSibling?.classList.contains('sidebar-caption')) nav.previousElementSibling.hidden = !hasVisibleView;
  });
  const isOperationalAdmin = hasPermission('dashboard:view');
  document.querySelector('.overview-intro').classList.toggle('hidden', !isOperationalAdmin);
  document.querySelector('.stats').classList.toggle('hidden', !isOperationalAdmin);
  document.getElementById('dashboard-analytics').classList.toggle('hidden', !isOperationalAdmin);
  document.getElementById('report-tools').classList.toggle('hidden', !hasPermission('reports:export'));
  document.getElementById('new-member-button').hidden = !canManageMembers();
  document.getElementById('member-year-admin-controls').hidden = !canManageMembers();
  document.getElementById('activate-member-year').hidden = !canManageMembers();
  document.getElementById('new-event-button').hidden = !canManageEvents();
  document.getElementById('new-gallery-button').hidden = !canManageGallery();
  document.getElementById('new-announcement-button').hidden = !canManageAnnouncements();
  document.getElementById('new-site-content-button').hidden = !canManageSiteContent();
  document.getElementById('preview-homepage-button').hidden = !canManageSiteContent();
  document.querySelector('#gallery-category-form button').hidden = !canManageGallery();
  const allowedReports = isBoardMember() ? ['members', 'events', 'monthly_summary', 'yearly_summary'] : null;
  document.querySelectorAll('#report-type option').forEach(option => { option.hidden = Boolean(allowedReports && !allowedReports.includes(option.value)); });
  document.getElementById('report-tools').querySelector('.muted').textContent = isBoardMember()
    ? 'Download permitted directory and event reports as Excel, PDF, or CSV. Member exports omit private contact details.'
    : 'Download database records as Excel, PDF, or CSV. Exports may contain personal information; store and share them securely.';
}

function showLogin() {
  csrfToken = '';
  mfaChallengeToken = '';
  pendingMfaSession = null;
  document.body.classList.remove('platform-mode');
  document.getElementById('platform-dashboard-root').classList.add('hidden');
  document.getElementById('dashboard').classList.add('hidden');
  currentRole = '';
  currentUserLabel = '';
  ['login-panel', 'mfa-panel', 'reset-password-panel'].forEach(id => {
    document.getElementById(id).classList.toggle('hidden', id !== 'login-panel');
  });
  currentUserId = null;
  currentPermissions = new Set();
}

function showPasswordReset(token) {
  mfaChallengeToken = '';
  pendingMfaSession = null;
  document.body.classList.remove('platform-mode');
  document.getElementById('platform-dashboard-root').classList.add('hidden');
  document.getElementById('dashboard').classList.add('hidden');
  document.getElementById('reset-token').value = token;
  ['login-panel', 'mfa-panel', 'reset-password-panel'].forEach(id => {
    document.getElementById(id).classList.toggle('hidden', id !== 'reset-password-panel');
  });
}


function addCell(row, value) {
  const cell = document.createElement('td');
  cell.textContent = value == null ? '—' : String(value);
  row.append(cell);
  return cell;
}

function addActionCell(row, currentStatus, options, onSave) {
  const cell = document.createElement('td');
  const controls = document.createElement('div');
  controls.className = 'row-action';
  const select = document.createElement('select');
  select.setAttribute('aria-label', 'Update status');
  options.forEach(([value, label]) => {
    const option = document.createElement('option');
    option.value = value;
    option.textContent = label;
    option.selected = value === currentStatus;
    select.append(option);
  });
  const save = document.createElement('button');
  save.type = 'button';
  save.textContent = 'Save status';
  save.disabled = !hasPermission('applications:manage') && !hasPermission('contacts:manage') && !hasPermission('events:approve') && !hasPermission('announcements:approve');
  save.addEventListener('click', () => onSave(select.value));
  controls.append(select, save);
  cell.append(controls);
  row.append(cell);
}

function renderUsers() {
  const head = document.getElementById('records-head');
  const body = document.getElementById('records-body');
  head.replaceChildren();
  body.replaceChildren();
  const heading = document.createElement('tr');
  ['Name / User ID', 'Role', 'Status', 'Created', 'Actions'].forEach(text => {
    const cell = document.createElement('th');
    cell.scope = 'col';
    cell.textContent = text;
    heading.append(cell);
  });
  head.append(heading);
  adminUserRecords.forEach(account => {
    const row = document.createElement('tr');
    const accountCell = addCell(row, account.name || account.login_id || `Account ${account.id}`);
    const accountDetails = document.createElement('span');
    accountDetails.className = 'muted';
    accountDetails.textContent = `User ID: ${account.login_id || '—'}`;
    accountCell.append(document.createElement('br'), accountDetails);
    if (account.email) {
      const email = document.createElement('span');
      email.className = 'muted';
      email.textContent = `Email: ${account.email}`;
      accountCell.append(document.createElement('br'), email);
    }
    const roleCell = document.createElement('td');
    const role = document.createElement('select');
    const accountLabel = account.name || account.login_id || `account ${account.id}`;
    role.setAttribute('aria-label', `Role for ${accountLabel}`);
    const accountRoleOptions = roleRecords.length ? roleRecords : [
      { name: 'super_administrator', label: 'Super Administrator' }, { name: 'administrator', label: 'Administrator' },
      { name: 'bod_member', label: 'BOD Member' }, { name: 'executive_member', label: 'Executive Member' },
      { name: 'member', label: 'Member' }, { name: 'editor', label: 'Legacy Editor' }, { name: 'viewer', label: 'Legacy Viewer' }
    ];
    accountRoleOptions.forEach(({ name: value, label }) => {
      const option = document.createElement('option');
      option.value = value;
      option.textContent = label;
      option.selected = value === account.role;
      role.append(option);
    });
    roleCell.append(role);
    row.append(roleCell);
    const activeCell = document.createElement('td');
    const isDeleted = Boolean(account.deleted_at);
    let active;
    if (isDeleted) {
      const deleted = document.createElement('span');
      deleted.className = 'muted';
      deleted.textContent = `Deleted ${new Date(account.deleted_at).toLocaleDateString()}`;
      activeCell.append(deleted);
    } else {
      active = document.createElement('select');
      active.setAttribute('aria-label', `Activation status for ${accountLabel}`);
      [['true', 'Active'], ['false', 'Inactive']].forEach(([value, label]) => {
        const option = document.createElement('option');
        option.value = value;
        option.textContent = label;
        option.selected = String(Boolean(account.is_active)) === value;
        active.append(option);
      });
    }
    if (account.must_change_password && !isDeleted) {
      const forced = document.createElement('span');
      forced.className = 'muted';
      forced.textContent = 'Password update required';
      activeCell.append(active, forced);
    } else if (!isDeleted) activeCell.append(active);
    row.append(activeCell);
    addCell(row, account.created_at ? new Date(account.created_at).toLocaleDateString() : '—');

    const actions = document.createElement('td');
    const controls = document.createElement('div');
    controls.className = 'row-action';
    const isCurrentAccount = account.id === currentUserId;
    role.disabled = isCurrentAccount || isDeleted;
    if (active) active.disabled = isCurrentAccount;
    const save = document.createElement('button');
    save.type = 'button';
    save.textContent = 'Save account';
    save.disabled = isCurrentAccount || isDeleted;
    save.addEventListener('click', async () => {
      save.disabled = true;
      try {
        await apiRequest(`/api/v1/admin/users/${encodeURIComponent(account.id)}`, {
          method: 'PUT',
          body: JSON.stringify({ role: role.value, is_active: active.value === 'true' })
        });
        setMessage('dashboard-message', 'Account updated; existing sessions were revoked.', false);
        await loadDashboard();
      } catch (error) {
        setMessage('dashboard-message', error.message);
        save.disabled = false;
      }
    });
    const resend = document.createElement('button');
    resend.type = 'button';
    resend.className = 'account-password-button';
    resend.textContent = 'Reset / Change Password';
    resend.setAttribute('aria-label', `Reset / Change Password for ${accountLabel}`);
    resend.disabled = isCurrentAccount || isDeleted;
    resend.addEventListener('click', async () => {
      const form = document.getElementById('account-password-form');
      form.reset();
      form.elements.target_id.value = account.id;
      document.getElementById('account-password-target').textContent = `${account.name || account.login_id} · User ID ${account.login_id}`;
      setMessage('account-password-message', '', false);
      document.getElementById('account-password-dialog').showModal();
      form.elements.new_password.focus();
    });
    controls.append(save);
    if (!isDeleted && !isCurrentAccount) controls.append(resend);
    if (account.mfa_enabled && !isDeleted && !isCurrentAccount) {
      const resetMfa = document.createElement('button');
      resetMfa.type = 'button';
      resetMfa.className = 'account-password-button';
      resetMfa.textContent = 'Reset MFA';
      resetMfa.setAttribute('aria-label', `Reset MFA for ${accountLabel}`);
      resetMfa.addEventListener('click', async () => {
        if (!window.confirm(`Reset the authenticator for ${accountLabel}? Their active sessions will be revoked and they must enroll MFA again at their next sign-in.`)) return;
        resetMfa.disabled = true;
        try {
          await apiRequest(`/api/v1/admin/users/${encodeURIComponent(account.id)}/mfa/reset`, { method: 'POST' });
          setMessage('dashboard-message', `MFA reset for ${accountLabel}; their sessions were revoked and re-enrollment is required.`, false);
          await loadDashboard();
        } catch (error) {
          setMessage('dashboard-message', error.message);
          resetMfa.disabled = false;
        }
      });
      controls.append(resetMfa);
    }
    if (['administrator', 'bod_member', 'executive_member', 'member'].includes(account.role) && !isDeleted && !isCurrentAccount) {
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.className = 'danger-button';
      remove.textContent = 'Delete account';
      remove.setAttribute('aria-label', `Delete account ${accountLabel}`);
      remove.addEventListener('click', async () => {
        const confirmed = window.confirm(
          `Permanently delete ${accountLabel} (${account.role.replaceAll('_', ' ')})? This cannot be undone. The account, sessions, and password-reset links will be removed immediately. Audit history and other historical records will be retained where possible; tasks assigned to this account will be removed.`
        );
        if (!confirmed) return;
        remove.disabled = true;
        try {
          await apiRequest(`/api/v1/admin/users/${encodeURIComponent(account.id)}`, { method: 'DELETE' });
          adminUserRecords = adminUserRecords.filter(item => item.id !== account.id);
          renderUsers();
          setMessage('dashboard-message', 'Account permanently deleted. Sessions and password-reset links were removed.', false);
          await loadDashboard();
        } catch (error) {
          setMessage('dashboard-message', error.message);
          remove.disabled = false;
        }
      });
      controls.append(remove);
    }
    actions.append(controls);
    row.append(actions);
    body.append(row);
  });
  if (!adminUserRecords.length) emptyTable(body, 'No user accounts found.');
}

function renderAudit() {
  const head = document.getElementById('records-head');
  const body = document.getElementById('records-body');
  const clearButton = document.getElementById('clear-audit-log');
  head.replaceChildren();
  body.replaceChildren();
  clearButton.hidden = !hasPermission('accounts:manage') || auditDeletableTotal === 0;
  const heading = document.createElement('tr');
  ['Time', 'Actor', 'Action', 'Record', 'Details', 'Actions'].forEach(text => {
    const cell = document.createElement('th');
    cell.scope = 'col';
    cell.textContent = text;
    heading.append(cell);
  });
  head.append(heading);
  auditRecords.forEach(entry => {
    const row = document.createElement('tr');
    addCell(row, new Date(entry.created_at).toLocaleString());
    addCell(row, entry.actor);
    addCell(row, entry.action);
    addCell(row, `${entry.entity_type}${entry.entity_reference ? ` · ${entry.entity_reference}` : ''}`);
    const metadata = entry.metadata && Object.keys(entry.metadata).length ? JSON.stringify(entry.metadata) : '—';
    addCell(row, metadata).classList.add('audit-metadata');
    const actions = document.createElement('td');
    actions.className = 'row-action';
    const protectedAuditAction = ['delete_audit_record', 'clear_audit_log'].includes(entry.action);
    if (hasPermission('accounts:manage') && entry.can_delete !== false && !protectedAuditAction) {
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.className = 'danger-button';
      remove.textContent = 'Delete permanently';
      remove.setAttribute('aria-label', `Delete audit entry ${entry.id}`);
      remove.addEventListener('click', async () => {
        if (!window.confirm('Permanently delete this audit entry? A record of this deletion will remain in the audit log.')) return;
        remove.disabled = true;
        try {
          await apiRequest(`/api/v1/admin/audit/${encodeURIComponent(entry.id)}`, { method: 'DELETE' });
          await loadDashboard();
          setMessage('dashboard-message', 'Audit record permanently deleted; the cleanup was recorded.', false);
        } catch (error) {
          setMessage('dashboard-message', error.message);
          remove.disabled = false;
        }
      });
      actions.append(remove);
    } else {
      actions.textContent = 'Protected';
      actions.classList.add('muted');
    }
    row.append(actions);
    body.append(row);
  });
  if (!auditRecords.length) emptyTable(body, 'No audit records are available.');
  document.getElementById('records-title').textContent = 'Activity audit log';
}

function renderRecycleBin() {
  const head = document.getElementById('records-head');
  const body = document.getElementById('records-body');
  head.replaceChildren();
  body.replaceChildren();
  const heading = document.createElement('tr');
  ['Item', 'Type', 'Deleted', 'Actions'].forEach(text => {
    const cell = document.createElement('th');
    cell.scope = 'col';
    cell.textContent = text;
    heading.append(cell);
  });
  head.append(heading);
  const canEmptyRecycleBin = [
    'members:manage', 'events:manage', 'announcements:manage', 'gallery:manage', 'site_content:manage'
  ].every(hasPermission);
  const emptyButton = document.getElementById('recycle-bin-empty');
  emptyButton.hidden = !canEmptyRecycleBin || recycleBinTotal === 0;
  recycleBinRecords.forEach(item => {
    const row = document.createElement('tr');
    const itemCell = addCell(row, item.title);
    const reference = document.createElement('small');
    reference.textContent = item.reference;
    itemCell.append(document.createElement('br'), reference);
    addCell(row, item.type.replaceAll('_', ' '));
    addCell(row, item.deleted_at ? new Date(item.deleted_at).toLocaleString() : '—');
    const actions = document.createElement('td');
    actions.className = 'row-action';
    const restore = document.createElement('button');
    restore.type = 'button';
    restore.textContent = 'Restore';
    restore.setAttribute('aria-label', `Restore ${item.type.replaceAll('_', ' ')} ${item.reference}`);
    restore.addEventListener('click', async () => {
      if (!window.confirm(`Restore “${item.title}”? It will remain unpublished or inactive until you explicitly publish or activate it.`)) return;
      restore.disabled = true;
      try {
        await apiRequest(`/api/v1/admin/recycle-bin/${encodeURIComponent(item.type)}/${encodeURIComponent(item.reference)}/restore`, { method: 'POST' });
        setMessage('dashboard-message', 'Item restored safely; review its publication status before making it public.', false);
        await loadDashboard();
      } catch (error) {
        setMessage('dashboard-message', error.message);
        restore.disabled = false;
      }
    });
    const permanentlyDelete = document.createElement('button');
    permanentlyDelete.type = 'button';
    permanentlyDelete.className = 'danger-button';
    permanentlyDelete.textContent = 'Delete permanently';
    permanentlyDelete.setAttribute('aria-label', `Permanently delete ${item.type.replaceAll('_', ' ')} ${item.reference}`);
    permanentlyDelete.addEventListener('click', async () => {
      if (!window.confirm(`Permanently delete “${item.title}”? This cannot be undone.`)) return;
      restore.disabled = true;
      permanentlyDelete.disabled = true;
      try {
        await apiRequest(`/api/v1/admin/recycle-bin/${encodeURIComponent(item.type)}/${encodeURIComponent(item.reference)}`, { method: 'DELETE' });
        await loadDashboard();
        setMessage('dashboard-message', `“${item.title}” was permanently deleted.`, false);
      } catch (error) {
        setMessage('dashboard-message', error.message);
        restore.disabled = false;
        permanentlyDelete.disabled = false;
      }
    });
    actions.append(restore, permanentlyDelete);
    row.append(actions);
    body.append(row);
  });
  if (!recycleBinRecords.length) emptyTable(body, 'The recycle bin is empty.');
  document.getElementById('records-title').textContent = 'Recycle bin';
}

function refreshAssignableRoleOptions() {
  const createSelect = document.getElementById('user-role');
  const eligible = roleRecords.filter(role => ['administrator', 'bod_member', 'member'].includes(role.name));
  if (!eligible.length) return;
  createSelect.replaceChildren();
  eligible.forEach(role => {
    const option = document.createElement('option');
    option.value = role.name;
    option.textContent = role.name === 'administrator' ? 'Admin' : role.label;
    createSelect.append(option);
  });
}

function renderRoles() {
  const body = document.getElementById('role-records');
  const options = document.getElementById('role-permission-options');
  body.replaceChildren();
  options.replaceChildren();
  permissionCatalog.filter(permission => permission.assignable_to_custom_role).forEach(permission => {
    const label = document.createElement('label');
    label.className = 'role-permission-option';
    const checkbox = document.createElement('input');
    checkbox.type = 'checkbox';
    checkbox.name = 'permissions';
    checkbox.value = permission.name;
    checkbox.id = `role-permission-${permission.name.replaceAll(':', '-')}`;
    const text = document.createElement('span');
    text.textContent = `${permission.name} — ${permission.description}`;
    label.append(checkbox, text);
    options.append(label);
  });
  roleRecords.forEach(role => {
    const row = document.createElement('tr');
    addCell(row, role.label);
    addCell(row, role.is_system ? 'Built-in · read only' : 'Custom');
    addCell(row, String(role.user_count));
    addCell(row, role.permissions.join(', ') || 'No module permissions');
    const actions = document.createElement('td');
    if (!role.is_system) {
      const edit = document.createElement('button');
      edit.type = 'button';
      edit.textContent = 'Edit grants';
      edit.addEventListener('click', () => {
        const form = document.getElementById('role-form');
        form.elements.role_id.value = String(role.id);
        form.elements.label.value = role.label;
        form.querySelectorAll('[name="permissions"]').forEach(box => { box.checked = role.permissions.includes(box.value); });
        document.getElementById('role-save-button').textContent = 'Save role';
        form.classList.remove('hidden');
        form.elements.label.focus();
      });
      actions.append(edit);
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.className = 'danger-button';
      remove.textContent = 'Delete permanently';
      remove.setAttribute('aria-label', `Delete custom role ${role.label} permanently`);
      remove.disabled = role.user_count > 0;
      if (remove.disabled) {
        remove.title = 'Reassign or deactivate assigned accounts before deleting this role.';
        const restriction = document.createElement('span');
        restriction.className = 'muted';
        restriction.textContent = 'Reassign users before deletion';
        actions.append(remove, restriction);
      } else {
        remove.addEventListener('click', async () => {
          if (!window.confirm(`Permanently delete the unused custom role “${role.label}”? This cannot be undone.`)) return;
          remove.disabled = true;
          try {
            await apiRequest(`/api/v1/admin/roles/${encodeURIComponent(role.id)}`, { method: 'DELETE' });
            setMessage('role-message', `Role ${role.label} deleted.`, false);
            await loadDashboard();
          } catch (error) {
            setMessage('role-message', error.message);
            remove.disabled = false;
          }
        });
        actions.append(remove);
      }
    }
    row.append(actions);
    body.append(row);
  });
  refreshAssignableRoleOptions();
  if (!roleRecords.length) emptyTable(body, 'No roles are available.');
  renderManagedPermissionRecords();
}

function renderManagedPermissionRecords() {
  const body = document.getElementById('managed-permission-records');
  body.replaceChildren();
  managedPermissionRecords.forEach(permission => {
    const row = document.createElement('tr');
    addCell(row, permission.name);
    addCell(row, permission.description || '—');
    addCell(row, String(permission.role_count));
    const actions = document.createElement('td');
    const remove = document.createElement('button');
    remove.type = 'button';
    remove.className = 'danger-button';
    remove.textContent = 'Delete permission';
    remove.setAttribute('aria-label', `Delete permission ${permission.name}`);
    remove.disabled = permission.role_count > 0;
    if (remove.disabled) {
      remove.title = 'Remove this permission from every role before deleting it.';
    } else {
      remove.addEventListener('click', async () => {
        if (!window.confirm(`Permanently delete unused permission “${permission.name}”? This cannot be undone.`)) return;
        remove.disabled = true;
        try {
          await apiRequest(`/api/v1/admin/permissions/${encodeURIComponent(permission.id)}`, { method: 'DELETE' });
          setMessage('role-message', `Permission ${permission.name} deleted.`, false);
          await loadDashboard();
        } catch (error) {
          setMessage('role-message', error.message);
          remove.disabled = false;
        }
      });
    }
    actions.append(remove);
    row.append(actions);
    body.append(row);
  });
  if (!managedPermissionRecords.length) emptyTable(body, 'No uncatalogued permission records are available.');
}

document.getElementById('new-role-button').addEventListener('click', () => {
  const form = document.getElementById('role-form');
  form.reset();
  form.elements.role_id.value = '';
  document.getElementById('role-save-button').textContent = 'Create role';
  form.classList.remove('hidden');
  form.elements.label.focus();
});
document.getElementById('cancel-role-button').addEventListener('click', () => {
  document.getElementById('role-form').classList.add('hidden');
});
document.getElementById('role-form').addEventListener('submit', async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = document.getElementById('role-save-button');
  const roleId = form.elements.role_id.value;
  const payload = {
    label: form.elements.label.value.trim(),
    permissions: [...form.querySelectorAll('[name="permissions"]:checked')].map(box => box.value),
  };
  button.disabled = true;
  try {
    const result = await apiRequest(roleId ? `/api/v1/admin/roles/${encodeURIComponent(roleId)}` : '/api/v1/admin/roles', {
      method: roleId ? 'PUT' : 'POST', body: JSON.stringify(payload),
    });
    form.classList.add('hidden');
    setMessage('role-message', `Role ${result.label} ${roleId ? 'updated' : 'created'}.`, false);
    await loadDashboard();
  } catch (error) {
    setMessage('role-message', error.message);
  } finally { button.disabled = false; }
});

function renderApplications() {
  const head = document.getElementById('records-head');
  const body = document.getElementById('records-body');
  head.replaceChildren();
  body.replaceChildren();
  const heading = document.createElement('tr');
  ['Applicant', 'Contact', 'Program / Interest', 'Motivation', 'Status / action'].forEach(text => {
    const cell = document.createElement('th');
    cell.scope = 'col';
    cell.textContent = text;
    heading.append(cell);
  });
  head.append(heading);
  applicationRecords.forEach(application => {
    const row = document.createElement('tr');
    addCell(row, `${application.full_name}\n${application.application_id}\n${new Date(application.created_at).toLocaleDateString()}`);
    addCell(row, `${application.email}${application.phone ? `\n${application.phone}` : ''}`);
    addCell(row, [application.academic_program, application.semester, application.interest].filter(Boolean).join(' · ') || '—');
    const motivation = addCell(row, application.motivation || application.experience || '—');
    motivation.style.whiteSpace = 'pre-wrap';
    addActionCell(row, application.status, [
      ['pending', 'Pending'], ['approved', 'Approved'], ['rejected', 'Rejected'], ['information_requested', 'Information requested']
    ], async status => {
      try {
        await apiRequest(`/api/v1/admin/applications/${encodeURIComponent(application.application_id)}/status`, {
          method: 'PUT', body: JSON.stringify({ status, internal_note: application.internal_note || null })
        });
        setMessage('dashboard-message', 'Application status updated.', false);
        await loadDashboard();
      } catch (error) { setMessage('dashboard-message', error.message); }
    });
    const controls = row.lastElementChild.querySelector('.row-action');
    if (hasPermission('applications:manage')) {
      addButton(controls, 'Delete', false, async () => {
        if (!window.confirm(`Permanently delete the application from ${application.full_name} (${application.application_id})? This cannot be undone.`)) return;
        try {
          await apiRequest(`/api/v1/admin/applications/${encodeURIComponent(application.application_id)}`, { method: 'DELETE' });
          setMessage('dashboard-message', 'Application deleted.', false);
          await loadDashboard();
        } catch (error) { setMessage('dashboard-message', error.message); }
      }, true);
      controls.lastElementChild.setAttribute('aria-label', `Delete application ${application.application_id}`);
    }
    body.append(row);
  });
  if (!applicationRecords.length) emptyTable(body, 'No membership applications yet.');
}

function renderMessages() {
  const head = document.getElementById('records-head');
  const body = document.getElementById('records-body');
  head.replaceChildren();
  body.replaceChildren();
  const heading = document.createElement('tr');
  ['Sender', 'Email', 'Subject', 'Message', 'Status / action'].forEach(text => {
    const cell = document.createElement('th');
    cell.scope = 'col';
    cell.textContent = text;
    heading.append(cell);
  });
  head.append(heading);
  messageRecords.forEach(message => {
    const row = document.createElement('tr');
    addCell(row, `${message.full_name}\n${message.reference_id}\n${new Date(message.created_at).toLocaleDateString()}`);
    addCell(row, message.email);
    addCell(row, message.subject);
    addCell(row, message.message);
    addActionCell(row, message.status, [['unread', 'Unread'], ['read', 'Read'], ['replied', 'Replied'], ['archived', 'Archived']], async status => {
      try {
        await apiRequest(`/api/v1/admin/messages/${encodeURIComponent(message.reference_id)}`, {
          method: 'PUT', body: JSON.stringify({ status })
        });
        setMessage('dashboard-message', 'Message status updated.', false);
        await loadDashboard();
      } catch (error) { setMessage('dashboard-message', error.message); }
    });
    const controls = row.lastElementChild.querySelector('.row-action');
    addButton(controls, 'Reply', false, () => openReplyDialog(message));
    if (hasPermission('contacts:manage')) {
      addButton(controls, 'Delete', false, async () => {
        if (!window.confirm(`Permanently delete the message from ${message.full_name} (${message.reference_id})? This cannot be undone.`)) return;
        try {
          await apiRequest(`/api/v1/admin/messages/${encodeURIComponent(message.reference_id)}`, { method: 'DELETE' });
          setMessage('dashboard-message', 'Message deleted.', false);
          await loadDashboard();
        } catch (error) { setMessage('dashboard-message', error.message); }
      }, true);
      controls.lastElementChild.className = 'danger-button';
      controls.lastElementChild.setAttribute('aria-label', `Delete message ${message.reference_id}`);
    }
    body.append(row);
  });
  if (!messageRecords.length) {
    emptyTable(body, messageRecords.length ? 'No messages match your search and status filters.' : 'No contact messages yet.');
  }
}

function renderSupportTickets() {
  const head = document.getElementById('records-head');
  const body = document.getElementById('records-body');
  head.replaceChildren();
  body.replaceChildren();
  const heading = document.createElement('tr');
  ['Reference / member', 'Created', 'Subject', 'Category / priority', 'Status / assignee', 'Action'].forEach(text => {
    const cell = document.createElement('th');
    cell.scope = 'col';
    cell.textContent = text;
    heading.append(cell);
  });
  head.append(heading);
  supportTicketRecords.forEach(ticket => {
    const row = document.createElement('tr');
    addCell(row, `${ticket.reference_id}\n${ticket.owner_email || `Member account ${ticket.owner_user_id || '—'}`}`);
    addCell(row, new Date(ticket.created_at).toLocaleString());
    addCell(row, ticket.subject);
    addCell(row, `${ticket.category}\n${ticket.priority}`);
    addCell(row, `${ticket.status.replaceAll('_', ' ')}\n${ticket.assigned_to ? `Staff #${ticket.assigned_to}` : 'Unassigned'}`);
    const actions = document.createElement('td');
    addButton(actions, 'Review', false, () => { void openSupportTicket(ticket.reference_id); });
    row.append(actions);
    body.append(row);
  });
  if (!supportTicketRecords.length) emptyTable(body, 'No support tickets match this status.');
}

async function openSupportTicket(referenceId) {
  try {
    const ticket = await apiRequest(`/api/v1/support/tickets/${encodeURIComponent(referenceId)}`);
    selectedSupportTicket = ticket;
    document.getElementById('admin-ticket-title').textContent = `${ticket.subject} · ${ticket.reference_id}`;
    document.getElementById('admin-ticket-contact').textContent = `${ticket.owner_email || `Member account ${ticket.owner_user_id || '—'}`} · Category: ${ticket.category}`;
    document.getElementById('admin-ticket-status').value = ticket.status;
    document.getElementById('admin-ticket-priority').value = ticket.priority;
    document.getElementById('admin-ticket-assignee').value = ticket.assigned_to || '';
    document.getElementById('admin-ticket-thread').replaceChildren();
    (ticket.messages || []).forEach(message => {
      const entry = document.createElement('article');
      entry.className = `reply-entry${message.internal ? ' sent' : ''}`;
      const label = document.createElement('strong');
      label.textContent = `${message.internal ? 'Internal staff note' : 'Conversation message'} · ${new Date(message.created_at).toLocaleString()}`;
      const content = document.createElement('p');
      content.textContent = message.body;
      entry.append(label, content);
      document.getElementById('admin-ticket-thread').append(entry);
    });
    document.getElementById('admin-ticket-reply-form').reset();
    document.getElementById('admin-ticket-detail').classList.remove('hidden');
    setMessage('admin-ticket-update-message', '', false);
    setMessage('admin-ticket-reply-message', '', false);
  } catch (error) {
    setMessage('dashboard-message', error.message);
  }
}

function openReplyDialog(message) {
  selectedMessage = message;
  document.getElementById('reply-message-details').textContent = `${message.full_name} · ${message.email} · ${message.reference_id}`;
  const thread = document.getElementById('reply-thread');
  thread.replaceChildren();
  const addEntry = (label, body, sent = false) => {
    const entry = document.createElement('article');
    entry.className = `reply-entry${sent ? ' sent' : ''}`;
    const heading = document.createElement('strong');
    heading.textContent = label;
    const content = document.createElement('p');
    content.textContent = body;
    entry.append(heading, content);
    thread.append(entry);
  };
  addEntry(`Original message · ${message.subject}`, message.message);
  (message.replies || []).forEach(reply => {
    addEntry(`Reply from ${reply.responder} · ${new Date(reply.created_at).toLocaleString()}`, reply.body, true);
  });
  document.getElementById('reply-form').reset();
  setMessage('reply-dialog-message', 'Replies are sent to the visitor using the configured email service.', false);
  document.getElementById('reply-dialog').showModal();
  document.getElementById('reply-body').focus();
}

function addButton(cell, text, disabled, onClick, quiet = false) {
  const button = document.createElement('button');
  button.type = 'button';
  button.textContent = text;
  button.disabled = disabled;
  if (quiet) button.className = 'quiet';
  button.addEventListener('click', onClick);
  cell.append(button);
}

function renderMembers() {
  const head = document.getElementById('records-head');
  const body = document.getElementById('records-body');
  head.replaceChildren();
  body.replaceChildren();
  const heading = document.createElement('tr');
  ['Member', 'Position', 'BS Year', 'Contact', 'Biography', 'Actions'].forEach(text => {
    const cell = document.createElement('th');
    cell.scope = 'col';
    cell.textContent = text;
    heading.append(cell);
  });
  head.append(heading);
  memberRecords.forEach(member => {
    const row = document.createElement('tr');
    addCell(row, `${member.full_name}\n${member.slug}${member.is_active ? '' : '\nInactive'}`);
    addCell(row, member.position);
    addCell(row, `BS ${member.bs_year}`);
    addCell(row, [member.email, member.phone].filter(Boolean).join('\n') || 'Private / not provided');
    addCell(row, member.biography || '—');
    const actions = document.createElement('td');
    const controls = document.createElement('div');
    controls.className = 'row-action';
    if (canManageMembers()) addButton(controls, 'Edit', false, () => editMember(member));
    if (canManageMembers()) {
      const targetYear = Number(document.getElementById('member-copy-target-year').value);
      addButton(controls, 'Copy to selected year', !targetYear || targetYear === member.bs_year, async () => {
        if (!window.confirm(`Copy ${member.full_name} from BS ${member.bs_year} into BS ${targetYear}? The existing year record will remain unchanged.`)) return;
        try {
          await apiRequest(`/api/v1/admin/members/${encodeURIComponent(member.slug)}/clone?target_year=${targetYear}`, { method: 'POST' });
          setMessage('dashboard-message', `${member.full_name} copied to BS ${targetYear}.`, false);
          if (selectedMemberYear === targetYear) await loadDashboard();
        } catch (error) { setMessage('dashboard-message', error.message); }
      });
    }
    if (canManageMembers()) {
      addButton(controls, 'Delete', false, async () => {
        if (!window.confirm(`Delete ${member.full_name} from the directory?`)) return;
        try {
          await apiRequest(`/api/v1/admin/members/${encodeURIComponent(member.slug)}`, { method: 'DELETE' });
          setMessage('dashboard-message', 'Member deleted from the directory.', false);
          await loadDashboard();
        } catch (error) { setMessage('dashboard-message', error.message); }
      });
      controls.lastElementChild.className = 'danger-button';
    }
    actions.append(controls);
    row.append(actions);
    body.append(row);
  });
  if (!memberRecords.length) emptyTable(body, 'No members are available.');
}

function editMember(member) {
  const form = document.getElementById('member-form');
  form.elements.slug.value = member.slug;
  form.elements.bs_year.value = member.bs_year;
  form.dataset.originalBsYear = String(member.bs_year);
  form.elements.full_name.value = member.full_name || '';
  form.elements.position.value = member.position || '';
  form.elements.email.value = member.email || '';
  form.elements.phone.value = member.phone || '';
  form.elements.academic_program.value = member.academic_program || '';
  form.elements.semester.value = member.semester || '';
  form.elements.photo_url.value = member.photo_url || '';
  form.elements.biography.value = member.biography || '';
  form.elements.social_links.value = JSON.stringify(member.social_links || {}, null, 2);
  form.elements.public_contact.checked = Boolean(member.public_contact);
  form.elements.is_active.checked = Boolean(member.is_active);
  document.getElementById('member-email-status').textContent = member.email
    ? member.email_verified_at ? 'This email address is verified.' : 'This existing address is unverified; verify it before publishing.'
    : '';
  form.classList.remove('hidden');
  form.elements.full_name.focus();
}

function renderMemberYearSelectors() {
  const yearSelect = document.getElementById('member-year-filter');
  const copySelect = document.getElementById('member-copy-target-year');
  const editYearSelect = document.getElementById('member-bs-year');
  const previousEditYear = Number(editYearSelect.value);
  yearSelect.replaceChildren();
  copySelect.replaceChildren();
  editYearSelect.replaceChildren();
  memberYearRecords.forEach(year => {
    const option = document.createElement('option');
    option.value = String(year.bs_year);
    option.textContent = `BS ${year.bs_year}${year.is_active ? ' · Public active' : ''} · ${year.member_count} members`;
    option.selected = year.bs_year === selectedMemberYear;
    yearSelect.append(option);
    const copyOption = document.createElement('option');
    copyOption.value = String(year.bs_year);
    copyOption.textContent = `BS ${year.bs_year}`;
    copySelect.append(copyOption);
    const editOption = document.createElement('option');
    editOption.value = String(year.bs_year);
    editOption.textContent = `BS ${year.bs_year}`;
    editYearSelect.append(editOption);
  });
  if (!memberYearRecords.length) {
    const empty = document.createElement('option');
    empty.value = '';
    empty.textContent = 'Create a BS year first';
    yearSelect.append(empty.cloneNode(true));
    copySelect.append(empty);
    editYearSelect.append(empty.cloneNode(true));
  }
  const preferredEditYear = memberYearRecords.some(year => year.bs_year === previousEditYear)
    ? previousEditYear
    : selectedMemberYear || memberActiveYear;
  editYearSelect.value = String(preferredEditYear);
  if (memberYearRecords.some(year => year.bs_year !== selectedMemberYear)) {
    const target = memberYearRecords.find(year => year.bs_year !== selectedMemberYear);
    if (!memberYearRecords.some(year => year.bs_year === Number(copySelect.value) && year.bs_year !== selectedMemberYear)) {
      copySelect.value = String(target.bs_year);
    }
  }
  document.getElementById('activate-member-year').disabled = selectedMemberYear === memberActiveYear;
  const nextYear = memberActiveYear + 1;
  if (!document.getElementById('new-member-year').value) document.getElementById('new-member-year').value = String(nextYear);
}

function renderEvents() {
  const head = document.getElementById('records-head');
  const body = document.getElementById('records-body');
  const eventFilter = document.getElementById('event-time-filter').value;
  head.replaceChildren();
  body.replaceChildren();
  const heading = document.createElement('tr');
  ['Event', 'Date / location', 'Registrations', 'Visibility', 'Actions'].forEach(text => {
    const cell = document.createElement('th');
    cell.scope = 'col';
    cell.textContent = text;
    heading.append(cell);
  });
  head.append(heading);
  eventRecords.forEach(event => {
    const row = document.createElement('tr');
    addCell(row, `${event.title}\n${event.event_category || 'General'} · ${event.slug}`);
    addCell(row, `${new Date(event.starts_at).toLocaleString()}\n${event.location}`);
    addCell(row, `${event.registered_count}${event.capacity == null ? '' : ` / ${event.capacity}`}`);
    const publicationStatus = event.approval_status === 'pending'
      ? 'Awaiting approval'
      : event.status === 'scheduled'
        ? 'Scheduled'
        : event.status === 'archived' ? 'Archived' : event.status === 'published' ? 'Published' : 'Draft';
    addCell(row, publicationStatus);
    const actions = document.createElement('td');
    const controls = document.createElement('div');
    controls.className = 'row-action';
    if (hasPermission('events:approve') && event.approval_status === 'pending') {
      addButton(controls, 'Approve', false, () => decideContentApproval('events', event.slug, 'approved'));
      addButton(controls, 'Reject', false, () => decideContentApproval('events', event.slug, 'rejected'), true);
    } else if (isExecutive()) {
      addButton(controls, 'Registrations', false, () => openEventRegistrations(event));
      addButton(controls, 'Tasks', false, () => openEventTasks(event));
    } else if (canManageEvents()) {
      if (event.approval_status !== 'pending') addButton(controls, 'Edit', false, () => editEvent(event));
      if (hasPermission('registrations:manage')) {
        addButton(controls, 'Registrations', false, () => openEventRegistrations(event));
      }
      if (hasPermission('assignments:manage')) {
        addButton(controls, 'Assignments', false, () => openEventAssignments(event));
        addButton(controls, 'Tasks', false, () => openEventTasks(event));
      } else if (hasPermission('tasks:manage')) {
        addButton(controls, 'Tasks', false, () => openEventTasks(event));
      }
    }
    if (canManageEvents() && canManageGallery() && event.approval_status !== 'pending') {
      addButton(controls, 'Add photos', false, () => openEventGallery(event));
    }
    if (canDeleteEvents() && event.approval_status !== 'pending') {
      addButton(controls, 'Delete', false, async () => {
        if (!window.confirm(`Delete “${event.title}”? Existing registrations will remain in the database.`)) return;
        try {
          await apiRequest(`/api/v1/admin/events/${encodeURIComponent(event.slug)}`, { method: 'DELETE' });
          setMessage('dashboard-message', 'Event deleted. Its registration history has been retained.', false);
          await loadDashboard();
        } catch (error) { setMessage('dashboard-message', error.message); }
      });
      controls.lastElementChild.className = 'danger-button';
    }
    actions.append(controls);
    row.append(actions);
    body.append(row);
  });
  if (!eventRecords.length) {
    const message = eventFilter === 'upcoming' ? 'No upcoming events are available.'
      : eventFilter === 'ongoing' ? 'No ongoing events are available.'
      : eventFilter === 'past' ? 'No past events are available.'
        : 'No events are available.';
    emptyTable(body, message);
  }
}

async function openEventGallery(event) {
  activeView = 'gallery';
  listOffsets.gallery = 0;
  document.querySelectorAll('[data-view]').forEach(button => {
    button.setAttribute('aria-pressed', String(button.dataset.view === 'gallery'));
  });
  ['user-form', 'member-form', 'event-form', 'gallery-form', 'announcement-form', 'site-content-form']
    .forEach(id => document.getElementById(id).classList.add('hidden'));
  await loadDashboard();
  const form = document.getElementById('gallery-form');
  form.reset();
  form.elements.slug.value = '';
  form.elements.type.value = 'photo';
  form.elements.category.value = event.slug;
  document.getElementById('gallery-image-upload-wrapper').classList.remove('hidden');
  form.classList.remove('hidden');
  form.elements.title.focus();
}

function renderGallery() {
  const head = document.getElementById('records-head');
  const body = document.getElementById('records-body');
  head.replaceChildren();
  body.replaceChildren();
  const heading = document.createElement('tr');
  ['Media', 'Type / category', 'Description', 'Visibility', 'Actions'].forEach(text => {
    const cell = document.createElement('th');
    cell.scope = 'col';
    cell.textContent = text;
    heading.append(cell);
  });
  head.append(heading);
  galleryRecords.forEach(item => {
    const row = document.createElement('tr');
    addCell(row, `${item.title}\n${item.slug}`);
    addCell(row, `${item.type} · ${item.category || 'Uncategorized'}`);
    addCell(row, item.description || '—');
    addCell(row, item.is_published ? 'Published' : 'Draft');
    const actions = document.createElement('td');
    const controls = document.createElement('div');
    controls.className = 'row-action';
    if (canManageGallery()) addButton(controls, 'Edit', false, () => editGalleryItem(item));
    if (canManageGallery()) {
      const deleteButton = document.createElement('button');
      deleteButton.type = 'button';
      deleteButton.className = 'danger-button';
      deleteButton.textContent = 'Delete';
      deleteButton.setAttribute('aria-label', `Delete gallery item ${item.slug}`);
      deleteButton.addEventListener('click', async () => {
        if (!window.confirm(`Delete “${item.title}”? It will be hidden from the public gallery.`)) return;
        try {
          await apiRequest(`/api/v1/admin/gallery/${encodeURIComponent(item.slug)}`, { method: 'DELETE' });
          setMessage('dashboard-message', 'Gallery item deleted.', false);
          await loadDashboard();
        } catch (error) { setMessage('dashboard-message', error.message); }
      });
      controls.append(deleteButton);
    }
    actions.append(controls);
    row.append(actions);
    body.append(row);
  });
  if (!galleryRecords.length) emptyTable(body, 'No gallery media is available.');
}

function editGalleryItem(item) {
  const form = document.getElementById('gallery-form');
  form.elements.slug.value = item.slug;
  form.elements.type.value = item.type;
  form.elements.title.value = item.title || '';
  form.elements.category.value = item.category || '';
  form.elements.media_url.value = item.media_url || '';
  form.elements.media_files.value = '';
  form.elements.thumbnail_url.value = item.thumbnail_url || '';
  form.elements.description.value = item.description || '';
  form.elements.is_featured.checked = Boolean(item.is_featured);
  form.elements.is_published.checked = Boolean(item.is_published);
  form.classList.remove('hidden');
  document.getElementById('gallery-image-upload-wrapper').classList.remove('hidden');
  document.getElementById('gallery-upload-progress').hidden = true;
  document.getElementById('gallery-upload-status').textContent = '';
  form.elements.title.focus();
}

function renderGalleryCategories() {
  const list = document.getElementById('gallery-categories-list');
  list.replaceChildren();
  galleryCategories.forEach(category => {
    const wrapper = document.createElement('span');
    wrapper.className = 'toolbar';
    wrapper.style.alignItems = 'center';
    const name = document.createElement('strong');
    name.textContent = category.name;
    const rename = document.createElement('button');
    rename.type = 'button';
    rename.className = 'quiet';
    rename.textContent = 'Rename';
    rename.hidden = !canManageGallery();
    rename.addEventListener('click', async () => {
      const newName = window.prompt('New category name', category.name);
      if (!newName || newName.trim() === category.name) return;
      try {
        await apiRequest(`/api/v1/admin/gallery/categories/${encodeURIComponent(category.slug)}`, {
          method: 'PUT', body: JSON.stringify({ name: newName.trim() })
        });
        setMessage('dashboard-message', 'Gallery category updated.', false);
        await loadDashboard();
      } catch (error) { setMessage('dashboard-message', error.message); }
    });
    const remove = document.createElement('button');
    remove.type = 'button';
    remove.className = 'quiet';
    remove.textContent = 'Delete';
    remove.hidden = !canManageGallery();
    remove.addEventListener('click', async () => {
      if (!window.confirm(`Delete category “${category.name}”? Existing media will become uncategorized.`)) return;
      try {
        await apiRequest(`/api/v1/admin/gallery/categories/${encodeURIComponent(category.slug)}`, { method: 'DELETE' });
        setMessage('dashboard-message', 'Gallery category deleted.', false);
        await loadDashboard();
      } catch (error) { setMessage('dashboard-message', error.message); }
    });
    wrapper.append(name, rename, remove);
    list.append(wrapper);
  });
  if (!galleryCategories.length) {
    const empty = document.createElement('span');
    empty.className = 'muted';
    empty.textContent = 'No gallery categories yet.';
    list.append(empty);
  }
}

function renderAnnouncements() {
  const head = document.getElementById('records-head');
  const body = document.getElementById('records-body');
  head.replaceChildren();
  body.replaceChildren();
  const heading = document.createElement('tr');
  ['Announcement', 'Category / date', 'Summary', 'Visibility', 'Actions'].forEach(text => {
    const cell = document.createElement('th');
    cell.scope = 'col';
    cell.textContent = text;
    heading.append(cell);
  });
  head.append(heading);
  announcementRecords.forEach(item => {
    const row = document.createElement('tr');
    addCell(row, `${item.title}\n${item.slug}${item.is_featured ? '\nFeatured' : ''}`);
    const schedule = item.scheduled_at ? new Date(item.scheduled_at).toLocaleString() : (item.published_at ? new Date(item.published_at).toLocaleDateString() : 'Not published');
    addCell(row, `${item.category}\n${schedule}`);
    addCell(row, item.summary || item.body);
    addCell(row, item.status === 'published' ? (item.scheduled_at && new Date(item.scheduled_at) > new Date() ? 'Scheduled' : 'Published') : 'Draft');
    const actions = document.createElement('td');
    const controls = document.createElement('div');
    controls.className = 'row-action';
    if (hasPermission('announcements:approve') && item.approval_status === 'pending') {
      addButton(controls, 'Approve', false, () => decideContentApproval('announcements', item.slug, 'approved'));
      addButton(controls, 'Reject', false, () => decideContentApproval('announcements', item.slug, 'rejected'), true);
    } else if (canManageAnnouncements()) {
      if (item.approval_status !== 'pending') addButton(controls, 'Edit', false, () => editAnnouncement(item));
    }
    if (canManageAnnouncements()) {
      addButton(controls, 'Delete', false, async () => {
        if (!window.confirm(`Delete “${item.title}”? It will be hidden from the public news page.`)) return;
        try {
          await apiRequest(`/api/v1/admin/announcements/${encodeURIComponent(item.slug)}`, { method: 'DELETE' });
          setMessage('dashboard-message', 'Announcement deleted.', false);
          await loadDashboard();
        } catch (error) { setMessage('dashboard-message', error.message); }
      });
      controls.lastElementChild.className = 'danger-button';
    }
    actions.append(controls);
    row.append(actions);
    body.append(row);
  });
  if (!announcementRecords.length) emptyTable(body, 'No announcements are available.');
}

function renderSiteContent() {
  const head = document.getElementById('records-head');
  const body = document.getElementById('records-body');
  head.replaceChildren();
  body.replaceChildren();
  const heading = document.createElement('tr');
  ['Title / identifier', 'Page placement', 'Type / visibility', 'Content preview', 'Actions'].forEach(text => {
    const cell = document.createElement('th');
    cell.scope = 'col';
    cell.textContent = text;
    heading.append(cell);
  });
  head.append(heading);
  siteContentRecords.forEach(item => {
    const row = document.createElement('tr');
    addCell(row, `${item.title}\n${item.slug}`);
    addCell(row, item.section);
    addCell(row, `${item.content_type} · ${item.is_published ? 'Published' : 'Draft'}`);
    addCell(row, item.body);
    const actions = document.createElement('td');
    const controls = document.createElement('div');
    controls.className = 'row-action';
    if (canManageSiteContent()) addButton(controls, 'Edit', false, () => editSiteContent(item));
    if (canManageSiteContent()) {
      addButton(controls, 'Delete', false, async () => {
        if (!window.confirm(`Delete “${item.title}”? It will be removed from its public page.`)) return;
        try {
          await apiRequest(`/api/v1/admin/site-content/${encodeURIComponent(item.slug)}`, { method: 'DELETE' });
          setMessage('dashboard-message', 'Website content deleted.', false);
          await loadDashboard();
        } catch (error) { setMessage('dashboard-message', error.message); }
      });
      controls.lastElementChild.className = 'danger-button';
    }
    actions.append(controls);
    row.append(actions);
    body.append(row);
  });
  if (!siteContentRecords.length) emptyTable(body, 'No additional website content has been created.');
}

function editSiteContent(item) {
  const form = document.getElementById('site-content-form');
  form.elements.slug.value = item.slug;
  form.elements.section.value = item.section;
  form.elements.content_type.value = item.content_type;
  form.elements.title.value = item.title || '';
  form.elements.image_url.value = item.image_url || '';
  form.elements.sort_order.value = item.sort_order ?? 0;
  form.elements.body.value = item.body || '';
  form.elements.is_published.checked = Boolean(item.is_published);
  form.classList.remove('hidden');
  form.elements.title.focus();
}

function editAnnouncement(item) {
  const form = document.getElementById('announcement-form');
  form.elements.slug.value = item.slug;
  form.elements.title.value = item.title || '';
  form.elements.category.value = item.category || 'News';
  form.elements.cover_image_url.value = item.cover_image_url || '';
  form.elements.scheduled_at.value = item.scheduled_at ? new Date(new Date(item.scheduled_at).getTime() - new Date(item.scheduled_at).getTimezoneOffset() * 60000).toISOString().slice(0, 16) : '';
  form.elements.status.value = item.status;
  form.elements.summary.value = item.summary || '';
  form.elements.body.value = item.body || '';
  form.elements.is_featured.checked = Boolean(item.is_featured);
  form.classList.remove('hidden');
  form.elements.title.focus();
}

function dateTimeLocalValue(value) {
  if (!value) return '';
  const date = new Date(value);
  date.setMinutes(date.getMinutes() - date.getTimezoneOffset());
  return date.toISOString().slice(0, 16);
}

function editEvent(event) {
  const form = document.getElementById('event-form');
  form.elements.slug.value = event.slug;
  form.dataset.galleryEventTitle = event.title || '';
  form.dataset.galleryPublished = String(event.status === 'published');
  form.elements.title.value = event.title || '';
  form.elements.starts_at.value = dateTimeLocalValue(event.starts_at);
  form.elements.ends_at.value = dateTimeLocalValue(event.ends_at);
  form.elements.event_category.value = event.event_category || 'General';
  form.elements.scheduled_at.value = dateTimeLocalValue(event.scheduled_at);
  form.elements.location.value = event.location || '';
  form.elements.time_label.value = event.time_label || '';
  form.elements.image_url.value = event.image_url || '';
  form.elements.capacity.value = event.capacity ?? '';
  form.elements.status.value = event.status;
  form.elements.description.value = event.description || '';
  form.elements.registration_open.checked = Boolean(event.registration_open);
  form.elements.event_gallery_images.value = '';
  document.getElementById('event-gallery-progress').hidden = true;
  document.getElementById('event-gallery-message').textContent = '';
  document.getElementById('event-gallery-tools').classList.toggle('hidden', !canManageGallery());
  form.classList.remove('hidden');
  form.elements.title.focus();
  if (canManageGallery()) loadEventGalleryPhotos(event.slug);
}

async function loadEventGalleryPhotos(eventSlug, append = false) {
  const list = document.getElementById('event-gallery-list');
  const loadMore = document.getElementById('event-gallery-load-more');
  if (!append) {
    list.replaceChildren();
    eventGalleryNextOffset = 0;
    eventGalleryTotal = 0;
    loadMore.hidden = true;
  }
  const offset = append ? eventGalleryNextOffset : 0;
  setMessage('event-gallery-message', 'Loading event media…', false);
  try {
    const result = await apiRequest(
      `/api/v1/admin/gallery?category=${encodeURIComponent(eventSlug)}&offset=${offset}&limit=100`
    );
    const media = (Array.isArray(result?.data) ? result.data : Array.isArray(result) ? result : [])
      .filter(item => ['photo', 'video'].includes(item.type) && item.category === eventSlug);
    eventGalleryTotal = Number(result?.pagination?.total) || 0;
    eventGalleryNextOffset = offset + media.length;
    if (!media.length && !append) {
      setMessage('event-gallery-message', 'No photos or videos have been added to this event yet.', false);
      return true;
    }
    media.forEach(photo => {
      const item = document.createElement('div');
      item.className = 'event-gallery-photo';
      item.setAttribute('role', 'listitem');
      const details = document.createElement('div');
      const title = document.createElement('strong');
      title.className = 'event-gallery-photo-title';
      title.textContent = photo.title;
      const visibility = document.createElement('span');
      visibility.className = 'muted';
      visibility.textContent = `${photo.type === 'video' ? 'Video' : 'Photo'} · ${photo.is_published ? 'Published' : 'Draft'}`;
      details.append(title, visibility);
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.className = 'quiet';
      remove.textContent = 'Delete';
      remove.setAttribute('aria-label', `Delete ${photo.title}`);
      remove.addEventListener('click', async () => {
        if (!window.confirm(`Delete “${photo.title}” from this event gallery? It will be hidden from the public website.`)) return;
        remove.disabled = true;
        try {
          await apiRequest(`/api/v1/admin/gallery/${encodeURIComponent(photo.slug)}`, { method: 'DELETE' });
          const refreshed = await loadEventGalleryPhotos(eventSlug);
          if (refreshed) setMessage('event-gallery-message', 'Event media deleted.', false);
        } catch (error) {
          setMessage('event-gallery-message', error.message);
          remove.disabled = false;
        }
      });
      item.append(details, remove);
      list.append(item);
    });
    loadMore.hidden = eventGalleryNextOffset >= eventGalleryTotal;
    setMessage('event-gallery-message', '', false);
    return true;
  } catch (error) {
    setMessage('event-gallery-message', error.message);
    return false;
  }
}

async function decideContentApproval(kind, slug, decision) {
  try {
    await apiRequest(`/api/v1/admin/${kind}/${encodeURIComponent(slug)}/approval`, {
      method: 'POST',
      body: JSON.stringify({ decision })
    });
    setMessage('dashboard-message', `${kind === 'events' ? 'Event' : 'Announcement'} ${decision}.`, false);
    await loadDashboard();
  } catch (error) { setMessage('dashboard-message', error.message); }
}

async function openEventRegistrations(event) {
  try {
    selectedEventSlug = event.slug;
    selectedEventTitle = event.title;
    activeView = 'registrations';
    await loadDashboard();
    setMessage('dashboard-message', `Registrations for ${event.title}.`, false);
  } catch (error) { setMessage('dashboard-message', error.message); }
}

async function openEventAssignments(event) {
  selectedEventSlug = event.slug;
  selectedEventTitle = event.title;
  activeView = 'assignments';
  document.getElementById('assignment-title').textContent = `Executive assignments · ${event.title}`;
  try { await loadDashboard(); }
  catch (error) { setMessage('dashboard-message', `Executive assignments could not be loaded: ${error.message}`); }
}

async function openEventTasks(event) {
  selectedEventSlug = event.slug;
  selectedEventTitle = event.title;
  activeView = 'tasks';
  document.getElementById('task-title').textContent = `Event tasks · ${event.title}`;
  await loadDashboard();
}

function renderAssignments() {
  const list = document.getElementById('assignment-list');
  const selector = document.getElementById('assignment-user');
  list.replaceChildren();
  selector.replaceChildren();
  const assignedIds = new Set(assignmentRecords.map(item => item.user_id));
  const candidates = executiveRecords.filter(account => !assignedIds.has(account.id));
  const placeholder = document.createElement('option');
  placeholder.value = '';
  placeholder.disabled = true;
  placeholder.selected = true;
  placeholder.textContent = candidates.length ? 'Select an Executive Member' : 'No unassigned Executive Members';
  selector.append(placeholder);
  candidates.forEach(account => {
      const option = document.createElement('option');
      option.value = String(account.id);
      option.textContent = account.email;
      selector.append(option);
    });
  document.getElementById('assignment-form').querySelector('[type="submit"]').disabled = candidates.length === 0;
  const candidateStatus = document.getElementById('assignment-candidate-status');
  if (!executiveRecords.length) {
    candidateStatus.textContent = 'No active Executive Member accounts are available. Ask a Super Administrator to create or activate one in Admin accounts.';
  } else if (!candidates.length) {
    candidateStatus.textContent = 'All active Executive Members are already assigned to this event.';
  } else {
    candidateStatus.textContent = `${candidates.length} active Executive Member account${candidates.length === 1 ? '' : 's'} available.`;
  }
  assignmentRecords.forEach(assignment => {
    const item = document.createElement('span');
    item.className = 'stat';
    item.textContent = assignment.email;
    if (hasPermission('assignments:manage')) {
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.className = 'quiet';
      remove.textContent = 'Remove';
      remove.setAttribute('aria-label', `Remove assignment for ${assignment.email}`);
      remove.addEventListener('click', async () => {
        try {
          await apiRequest(`/api/v1/admin/events/${encodeURIComponent(selectedEventSlug)}/assignments/${assignment.user_id}`, { method: 'DELETE' });
          await loadDashboard();
          setMessage('dashboard-message', 'Executive assignment removed; related tasks were removed.', false);
        } catch (error) { setMessage('dashboard-message', error.message); }
      });
      item.append(remove);
    }
    list.append(item);
  });
  if (!assignmentRecords.length) {
    const empty = document.createElement('span');
    empty.className = 'muted';
    empty.textContent = 'No Executive Members are assigned to this event.';
    list.append(empty);
  }
}

function renderEventTasks() {
  const list = document.getElementById('task-list');
  const selector = document.getElementById('task-assignee');
  list.replaceChildren();
  selector.replaceChildren();
  if (isExecutive()) {
    const option = document.createElement('option');
    option.value = String(currentUserId);
    option.textContent = currentUserLabel;
    selector.append(option);
  } else {
    assignmentRecords.forEach(assignment => {
      const option = document.createElement('option');
      option.value = String(assignment.user_id);
      option.textContent = assignment.email;
      selector.append(option);
    });
  }
  const form = document.getElementById('task-form');
  form.querySelector('[type="submit"]').disabled = selector.options.length === 0;
  taskRecords.forEach(task => {
    const item = document.createElement('article');
    item.className = 'panel';
    const title = document.createElement('strong');
    title.textContent = task.title;
    const detail = document.createElement('p');
    detail.className = 'muted';
    detail.textContent = `${task.description || 'No details'} · ${task.due_at ? new Date(task.due_at).toLocaleString() : 'No due date'}`;
    const status = document.createElement('select');
    status.setAttribute('aria-label', `Task status for ${task.title}`);
    [['open', 'Open'], ['in_progress', 'In progress'], ['completed', 'Completed']].forEach(([value, label]) => {
      const option = document.createElement('option');
      option.value = value;
      option.textContent = label;
      option.selected = value === task.status;
      status.append(option);
    });
    const save = document.createElement('button');
    save.type = 'button';
    save.textContent = 'Update status';
    save.addEventListener('click', async () => {
      try {
        await apiRequest(`/api/v1/admin/events/${encodeURIComponent(selectedEventSlug)}/tasks/${task.id}`, {
          method: 'PUT', body: JSON.stringify({ status: status.value })
        });
        await loadDashboard();
        setMessage('dashboard-message', 'Task status updated.', false);
      } catch (error) { setMessage('dashboard-message', error.message); }
    });
    item.append(title, detail, status, save);
    list.append(item);
  });
  if (!taskRecords.length) {
    const empty = document.createElement('span');
    empty.className = 'muted';
    empty.textContent = 'No tasks have been added to this event.';
    list.append(empty);
  }
}

function renderRegistrations(eventTitle) {
  const head = document.getElementById('records-head');
  const body = document.getElementById('records-body');
  head.replaceChildren();
  body.replaceChildren();
  const heading = document.createElement('tr');
  const columns = isExecutive()
    ? [`${eventTitle} · Attendee`, 'Email', 'Status / action']
    : [`${eventTitle} · Attendee`, 'Email', 'Phone', 'Status / action'];
  columns.forEach(text => {
    const cell = document.createElement('th');
    cell.scope = 'col';
    cell.textContent = text;
    heading.append(cell);
  });
  head.append(heading);
  registrationRecords.forEach(registration => {
    const row = document.createElement('tr');
    addCell(row, `${registration.full_name}\n${registration.reference_id}`);
    addCell(row, registration.email);
    if (!isExecutive()) addCell(row, registration.phone || '—');
    addActionCell(row, registration.status, [['registered', 'Registered'], ['cancelled', 'Cancelled']], async nextStatus => {
      try {
        await apiRequest(`/api/v1/admin/events/${encodeURIComponent(selectedEventSlug)}/registrations/${encodeURIComponent(registration.reference_id)}`, {
          method: 'PUT', body: JSON.stringify({ status: nextStatus })
        });
        const event = eventRecords.find(item => item.slug === selectedEventSlug);
        if (event) await openEventRegistrations(event);
      } catch (error) { setMessage('dashboard-message', error.message); }
    });
    body.append(row);
  });
  if (!registrationRecords.length) emptyTable(body, 'No one has registered for this event yet.');
}

function emptyTable(body, text) {
  const row = document.createElement('tr');
  const cell = document.createElement('td');
  cell.colSpan = Math.max(1, document.getElementById('records-head').querySelectorAll('th').length);
  cell.className = 'muted';
  cell.textContent = text;
  row.append(cell);
  body.append(row);
}

function readSiteNavigationItems() {
  return [...document.querySelectorAll('#site-navigation-items .navigation-item')].map(row => ({
    label: row.querySelector('[data-navigation-label]').value.trim(),
    url: row.querySelector('[data-navigation-url]').value.trim(),
    visible: row.querySelector('[data-navigation-visible]').checked
  }));
}

function renderSiteNavigationItems(items) {
  const container = document.getElementById('site-navigation-items');
  const navigationItems = Array.isArray(items) ? items : [];
  container.replaceChildren();
  navigationItems.forEach((item, index) => {
    const row = document.createElement('div');
    row.className = 'navigation-item';

    const label = document.createElement('label');
    label.textContent = 'Label';
    const labelInput = document.createElement('input');
    labelInput.type = 'text';
    labelInput.maxLength = 50;
    labelInput.required = true;
    labelInput.value = item.label || '';
    labelInput.setAttribute('aria-label', `Navigation label ${index + 1}`);
    labelInput.dataset.navigationLabel = '';
    label.append(labelInput);

    const urlLabel = document.createElement('label');
    urlLabel.textContent = 'Destination';
    const urlInput = document.createElement('input');
    urlInput.type = 'text';
    urlInput.maxLength = 1000;
    urlInput.required = true;
    urlInput.placeholder = '/events or https://example.com';
    urlInput.value = item.url || '';
    urlInput.setAttribute('aria-label', `Navigation URL ${index + 1}`);
    urlInput.dataset.navigationUrl = '';
    urlLabel.append(urlInput);

    const visibilityLabel = document.createElement('label');
    visibilityLabel.className = 'navigation-visibility';
    const visibilityInput = document.createElement('input');
    visibilityInput.type = 'checkbox';
    visibilityInput.checked = item.visible !== false;
    visibilityInput.setAttribute('aria-label', `Show navigation item ${index + 1}`);
    visibilityInput.dataset.navigationVisible = '';
    visibilityLabel.append(visibilityInput, document.createTextNode('Visible'));

    const actions = document.createElement('div');
    actions.className = 'navigation-actions';
    const moveItem = offset => {
      const currentItems = readSiteNavigationItems();
      const [moved] = currentItems.splice(index, 1);
      currentItems.splice(index + offset, 0, moved);
      renderSiteNavigationItems(currentItems);
    };
    const up = document.createElement('button');
    up.type = 'button';
    up.className = 'quiet';
    up.textContent = '↑';
    up.disabled = index === 0;
    up.setAttribute('aria-label', `Move navigation item ${index + 1} up`);
    up.addEventListener('click', () => moveItem(-1));
    const down = document.createElement('button');
    down.type = 'button';
    down.className = 'quiet';
    down.textContent = '↓';
    down.disabled = index === navigationItems.length - 1;
    down.setAttribute('aria-label', `Move navigation item ${index + 1} down`);
    down.addEventListener('click', () => moveItem(1));
    const remove = document.createElement('button');
    remove.type = 'button';
    remove.className = 'quiet';
    remove.textContent = 'Remove';
    remove.setAttribute('aria-label', `Remove navigation item ${index + 1}`);
    remove.addEventListener('click', () => {
      const currentItems = readSiteNavigationItems();
      currentItems.splice(index, 1);
      renderSiteNavigationItems(currentItems);
    });
    actions.append(up, down, remove);
    row.append(label, urlLabel, visibilityLabel, actions);
    container.append(row);
  });
  document.getElementById('add-site-navigation-item').disabled = navigationItems.length >= 12;
}

const homepageSectionLabels = {
  hero: 'Hero banner', intro: 'Introduction', values: 'What we do / feature cards', stats: 'Statistics',
  events: 'Featured events', news: 'Announcements and news', patron: 'Message from the Patron',
  members: 'Member / leadership preview', gallery: 'Gallery preview', join: 'Join call to action', contact: 'Homepage contact',
};

function readHomepageEditor() {
  const sections = [...document.querySelectorAll('[data-home-section-editor]')].map(editor => {
    const sectionKey = editor.dataset.homeSectionEditor;
    const read = name => editor.querySelector(`[data-home-field="${name}"]`);
    return {
      key: sectionKey,
      visible: read('visible').checked,
      order: Math.max(0, Number(read('order').value) || 0),
      layout: read('layout').value,
      eyebrow: read('eyebrow').value.trim(),
      title: read('title').value.trim(),
      body: read('body').value.trim(),
      image_url: read('keepImage').checked ? read('image_url').value.trim() || null : null,
      image_alt: read('image_alt').value.trim(),
      primary_cta_label: read('primary_cta_label').value.trim(),
      primary_cta_url: read('primary_cta_url').value.trim() || null,
      secondary_cta_label: read('secondary_cta_label').value.trim(),
      secondary_cta_url: read('secondary_cta_url').value.trim() || null,
      cards: [...editor.querySelectorAll('.homepage-card-editor')].map(card => {
        const cardData = {
          title: card.querySelector('[data-home-card-field="title"]').value.trim(),
          body: card.querySelector('[data-home-card-field="body"]').value.trim(),
          metric: card.querySelector('[data-home-card-field="metric"]')?.value || null,
        };
        if (sectionKey === 'values') {
          const keepImage = card.querySelector('[data-home-card-field="keepImage"]');
          cardData.image_url = keepImage.checked ? card.querySelector('[data-home-card-field="image_url"]').value.trim() || null : null;
          cardData.image_alt = card.querySelector('[data-home-card-field="image_alt"]').value.trim();
        }
        return cardData;
      }),
    };
  });
  return { sections };
}

function homepageField(parent, sectionKey, name, labelText, value, multiline = false) {
  const label = document.createElement('label');
  label.textContent = labelText;
  const input = document.createElement(multiline ? 'textarea' : 'input');
  if (!multiline) input.type = 'text';
  input.value = value || '';
  input.dataset.homeField = name;
  input.setAttribute('aria-label', `${homepageSectionLabels[sectionKey]} ${labelText}`);
  if (name.endsWith('_url') || name === 'image_url') input.maxLength = 1000;
  if (name === 'image_url') input.placeholder = '/assets/hero.webp or /media/upload.jpg';
  label.append(input);
  parent.append(label);
  return input;
}

function renderHomepageEditor(record) {
  const container = document.getElementById('homepage-section-editors');
  const config = record?.draft || { sections: [] };
  const sections = [...(config.sections || [])].sort((a, b) => a.order - b.order);
  container.replaceChildren();
  sections.forEach((section, index) => {
    const editor = document.createElement('article');
    editor.className = 'homepage-section-editor';
    editor.dataset.homeSectionEditor = section.key;
    const heading = document.createElement('div');
    heading.className = 'homepage-editor-heading';
    const title = document.createElement('h3');
    title.textContent = homepageSectionLabels[section.key] || section.key;
    const visibility = document.createElement('label');
    visibility.className = 'homepage-visibility';
    const visible = document.createElement('input');
    visible.type = 'checkbox';
    visible.checked = section.visible !== false;
    visible.dataset.homeField = 'visible';
    visible.setAttribute('aria-label', `Show ${homepageSectionLabels[section.key] || section.key}`);
    visibility.append(visible, document.createTextNode('Visible on public site'));
    const reorder = document.createElement('div');
    reorder.className = 'homepage-reorder';
    const move = offset => {
      const current = readHomepageEditor();
      const position = current.sections.findIndex(item => item.key === section.key);
      const target = position + offset;
      if (target < 0 || target >= current.sections.length) return;
      [current.sections[position], current.sections[target]] = [current.sections[target], current.sections[position]];
      current.sections.forEach((item, order) => { item.order = order; });
      renderHomepageEditor({ ...(record || {}), draft: current });
      renderHomepagePreview(current);
    };
    const up = document.createElement('button');
    up.type = 'button'; up.className = 'quiet'; up.textContent = '↑'; up.disabled = index === 0;
    up.setAttribute('aria-label', `Move ${homepageSectionLabels[section.key]} up`);
    up.addEventListener('click', () => move(-1));
    const down = document.createElement('button');
    down.type = 'button'; down.className = 'quiet'; down.textContent = '↓'; down.disabled = index === sections.length - 1;
    down.setAttribute('aria-label', `Move ${homepageSectionLabels[section.key]} down`);
    down.addEventListener('click', () => move(1));
    const removeSection = document.createElement('button');
    removeSection.type = 'button'; removeSection.className = 'danger-button'; removeSection.textContent = 'Remove section';
    removeSection.disabled = sections.length <= 1;
    removeSection.setAttribute('aria-label', `Remove ${homepageSectionLabels[section.key]} from the public homepage`);
    removeSection.title = removeSection.disabled ? 'At least one homepage section must remain.' : '';
    removeSection.addEventListener('click', () => {
      if (sections.length <= 1) return;
      if (!window.confirm(`Remove “${homepageSectionLabels[section.key]}” from the homepage draft? It will disappear from the public homepage after the draft is saved and published.`)) return;
      const current = readHomepageEditor();
      current.sections = current.sections.filter(item => item.key !== section.key);
      current.sections.forEach((item, order) => { item.order = order; });
      renderHomepageEditor({ ...(record || {}), draft: current });
      renderHomepagePreview(current);
      setMessage('homepage-message', 'Section removed from the draft. Save the draft, then publish to update the public homepage.', false);
    });
    reorder.append(up, down, removeSection);
    heading.append(title, visibility, reorder);
    editor.append(heading);
    const orderLabel = document.createElement('label');
    orderLabel.textContent = 'Display order';
    const order = document.createElement('input');
    order.type = 'number'; order.min = '0'; order.max = '10000'; order.value = String(section.order ?? index);
    order.dataset.homeField = 'order';
    order.setAttribute('aria-label', `${homepageSectionLabels[section.key]} display order`);
    orderLabel.append(order); editor.append(orderLabel);
    const layoutLabel = document.createElement('label'); layoutLabel.textContent = 'Layout style';
    const layout = document.createElement('select'); layout.dataset.homeField = 'layout';
    layout.setAttribute('aria-label', `${homepageSectionLabels[section.key]} layout style`);
    [['standard', 'Standard'], ['centered', 'Centered'], ['split', 'Split']].forEach(([value, labelText]) => {
      const option = document.createElement('option'); option.value = value; option.textContent = labelText; option.selected = (section.layout || 'standard') === value; layout.append(option);
    });
    layoutLabel.append(layout); editor.append(layoutLabel);
    const fields = document.createElement('div'); fields.className = 'homepage-fields-grid';
    homepageField(fields, section.key, 'eyebrow', 'Eyebrow / overline', section.eyebrow);
    homepageField(fields, section.key, 'title', 'Heading', section.title);
    homepageField(fields, section.key, 'body', 'Description / copy', section.body, true);
    const imageUrl = homepageField(fields, section.key, 'image_url', 'Image URL or path', section.image_url);
    homepageField(fields, section.key, 'image_alt', 'Image alternative text', section.image_alt);
    homepageField(fields, section.key, 'primary_cta_label', 'Primary button label', section.primary_cta_label);
    homepageField(fields, section.key, 'primary_cta_url', 'Primary button destination', section.primary_cta_url);
    homepageField(fields, section.key, 'secondary_cta_label', 'Secondary button label', section.secondary_cta_label);
    homepageField(fields, section.key, 'secondary_cta_url', 'Secondary button destination', section.secondary_cta_url);
    editor.append(fields);
    const uploadLabel = document.createElement('label');
    uploadLabel.textContent = 'Upload section image (JPEG, PNG, or WebP)';
    const uploadControls = document.createElement('div'); uploadControls.className = 'homepage-upload-controls';
    const file = document.createElement('input'); file.type = 'file'; file.accept = 'image/jpeg,image/png,image/webp';
    file.dataset.homeUpload = section.key;
    file.setAttribute('aria-label', `Upload ${homepageSectionLabels[section.key]} image`);
    const upload = document.createElement('button'); upload.type = 'button'; upload.textContent = 'Upload image';
    upload.addEventListener('click', () => uploadHomepageImage(section.key, file, editor));
    const progress = document.createElement('progress'); progress.max = 100; progress.value = 0; progress.hidden = true;
    const status = document.createElement('span'); status.className = 'muted'; status.dataset.homeUploadStatus = '';
    uploadControls.append(file, upload, progress, status); uploadLabel.append(uploadControls); editor.append(uploadLabel);
    const keepPhotoLabel = document.createElement('label'); keepPhotoLabel.className = `homepage-visibility${section.image_url ? '' : ' hidden'}`;
    const keepPhoto = document.createElement('input'); keepPhoto.type = 'checkbox'; keepPhoto.checked = Boolean(section.image_url);
    keepPhoto.dataset.homeField = 'keepImage';
    keepPhoto.setAttribute('aria-label', `Keep ${homepageSectionLabels[section.key]} photo`);
    keepPhotoLabel.append(keepPhoto, document.createTextNode('Keep current photo')); editor.append(keepPhotoLabel);
    keepPhoto.addEventListener('change', () => renderHomepagePreview(readHomepageEditor()));
    imageUrl.addEventListener('input', () => {
      if (imageUrl.value.trim()) {
        keepPhoto.checked = true;
        keepPhotoLabel.classList.remove('hidden');
      } else if (!section.image_url) keepPhotoLabel.classList.add('hidden');
      renderHomepagePreview(readHomepageEditor());
    });
    if (Array.isArray(section.cards) && (section.cards.length || ['hero', 'values', 'stats', 'contact'].includes(section.key))) {
      const cardGroup = document.createElement('fieldset'); cardGroup.className = 'homepage-card-list';
      const legend = document.createElement('legend'); legend.textContent = section.key === 'stats' ? 'Statistic labels and value sources' : 'Cards and content items';
      cardGroup.append(legend);
      (section.cards || []).forEach((item, cardIndex) => {
        const card = document.createElement('div'); card.className = 'homepage-card-editor';
        const cardFields = document.createElement('div'); cardFields.className = 'homepage-fields-grid';
        const cardFieldDefinitions = section.key === 'stats'
          ? [['metric', 'Statistic value source'], ['title', 'Statistic label'], ['body', 'Configured value (manual source only)']]
          : [['title', 'Card heading'], ['body', 'Card description']];
        cardFieldDefinitions.forEach(([name, labelText]) => {
          const label = document.createElement('label'); label.textContent = labelText;
          const input = document.createElement(name === 'body' ? 'textarea' : name === 'metric' ? 'select' : 'input');
          if (name === 'metric') {
            [['members', 'Live committee member count'], ['events', 'Live upcoming event count'], ['gallery', 'Live gallery item count'], ['manual', 'Manually configured value']].forEach(([value, optionLabel]) => {
              const option = document.createElement('option'); option.value = value; option.textContent = optionLabel; option.selected = (item.metric || 'manual') === value; input.append(option);
            });
          } else if (name !== 'body') input.type = 'text';
          input.value = item[name] || ''; input.dataset.homeCardField = name;
          input.setAttribute('aria-label', `${homepageSectionLabels[section.key]} card ${cardIndex + 1} ${labelText}`);
          label.append(input); cardFields.append(label);
        });
        if (section.key === 'values') {
          const imageUrlLabel = document.createElement('label'); imageUrlLabel.textContent = 'Photo URL or path';
          const imageUrl = document.createElement('input'); imageUrl.type = 'text'; imageUrl.maxLength = 1000;
          imageUrl.placeholder = '/media/community-service.webp'; imageUrl.value = item.image_url || '';
          imageUrl.dataset.homeCardField = 'image_url';
          imageUrl.setAttribute('aria-label', `${homepageSectionLabels[section.key]} card ${cardIndex + 1} Photo URL or path`);
          imageUrlLabel.append(imageUrl); cardFields.append(imageUrlLabel);
          const imageAltLabel = document.createElement('label'); imageAltLabel.textContent = 'Photo alternative text';
          const imageAlt = document.createElement('input'); imageAlt.type = 'text'; imageAlt.maxLength = 240;
          imageAlt.value = item.image_alt || ''; imageAlt.dataset.homeCardField = 'image_alt';
          imageAlt.setAttribute('aria-label', `${homepageSectionLabels[section.key]} card ${cardIndex + 1} Photo alternative text`);
          imageAltLabel.append(imageAlt); cardFields.append(imageAltLabel);

          const uploadLabel = document.createElement('label'); uploadLabel.textContent = 'Upload card photo (JPEG, PNG, or WebP)';
          const uploadControls = document.createElement('div'); uploadControls.className = 'homepage-upload-controls';
          const file = document.createElement('input'); file.type = 'file'; file.accept = 'image/jpeg,image/png,image/webp';
          file.dataset.homeCardUpload = '';
          file.setAttribute('aria-label', `Upload ${homepageSectionLabels[section.key]} card ${cardIndex + 1} photo`);
          const upload = document.createElement('button'); upload.type = 'button'; upload.textContent = 'Upload photo';
          upload.dataset.homeCardUploadButton = '';
          upload.setAttribute('aria-label', `Upload ${homepageSectionLabels[section.key]} card ${cardIndex + 1} photo`);
          upload.addEventListener('click', () => uploadHomepageCardImage(file, card));
          const progress = document.createElement('progress'); progress.max = 100; progress.value = 0; progress.hidden = true;
          progress.dataset.homeCardUploadProgress = '';
          const status = document.createElement('span'); status.className = 'muted'; status.dataset.homeCardUploadStatus = '';
          uploadControls.append(file, upload, progress, status); uploadLabel.append(uploadControls);
          const keepPhotoLabel = document.createElement('label'); keepPhotoLabel.className = `homepage-visibility${item.image_url ? '' : ' hidden'}`;
          const keepPhoto = document.createElement('input'); keepPhoto.type = 'checkbox'; keepPhoto.checked = Boolean(item.image_url);
          keepPhoto.dataset.homeCardField = 'keepImage';
          keepPhoto.setAttribute('aria-label', `Keep ${homepageSectionLabels[section.key]} card ${cardIndex + 1} photo`);
          keepPhotoLabel.append(keepPhoto, document.createTextNode('Keep current photo'));
          keepPhoto.addEventListener('change', () => renderHomepagePreview(readHomepageEditor()));
          imageUrl.addEventListener('input', () => {
            if (imageUrl.value.trim()) {
              keepPhoto.checked = true;
              keepPhotoLabel.classList.remove('hidden');
            } else if (!item.image_url) keepPhotoLabel.classList.add('hidden');
            renderHomepagePreview(readHomepageEditor());
          });
          card.append(cardFields, uploadLabel, keepPhotoLabel);
        } else card.append(cardFields);
        const remove = document.createElement('button'); remove.type = 'button'; remove.className = 'quiet'; remove.textContent = 'Remove card';
        remove.addEventListener('click', () => {
          const current = readHomepageEditor();
          const currentSection = current.sections.find(item => item.key === section.key);
          currentSection.cards.splice(cardIndex, 1);
          renderHomepageEditor({ ...(record || {}), draft: current }); renderHomepagePreview(current);
        });
        card.append(remove); cardGroup.append(card);
      });
      const addCard = document.createElement('button'); addCard.type = 'button'; addCard.className = 'quiet'; addCard.textContent = 'Add card';
      addCard.disabled = (section.cards || []).length >= 8;
      addCard.addEventListener('click', () => {
        const current = readHomepageEditor();
        current.sections.find(item => item.key === section.key).cards.push({ title: '', body: '', metric: section.key === 'stats' ? 'manual' : null });
        renderHomepageEditor({ ...(record || {}), draft: current }); renderHomepagePreview(current);
      });
      cardGroup.append(addCard); editor.append(cardGroup);
    }
    container.append(editor);
  });
  const published = record?.is_published ? 'A published homepage is live. Draft edits stay private until you publish.' : 'No managed homepage has been published yet; existing public defaults remain live.';
  document.getElementById('homepage-publish-status').textContent = published;
  renderHomepagePreview(config);
}

function renderHomepagePreview(config) {
  const container = document.getElementById('homepage-preview-content');
  if (!container) return;
  container.replaceChildren();
  [...(config?.sections || [])].sort((a, b) => a.order - b.order).filter(section => section.visible !== false).forEach(section => {
    const card = document.createElement('article'); card.className = 'homepage-preview-section';
    const eyebrow = document.createElement('p'); eyebrow.className = 'muted'; eyebrow.textContent = section.eyebrow || homepageSectionLabels[section.key] || section.key;
    const heading = document.createElement('h4'); heading.textContent = section.title || 'Untitled section';
    const body = document.createElement('p'); body.textContent = section.body || '';
    card.append(eyebrow, heading, body);
    if (section.image_url) { const image = document.createElement('img'); image.src = section.image_url; image.alt = section.image_alt || ''; image.loading = 'lazy'; card.append(image); }
    (section.cards || []).forEach(item => {
      if (item.image_url) {
        const image = document.createElement('img'); image.src = item.image_url; image.alt = item.image_alt || ''; image.loading = 'lazy'; card.append(image);
      }
      const itemElement = document.createElement('p'); itemElement.textContent = `${item.title}${item.body ? ` — ${item.body}` : ''}`; card.append(itemElement);
    });
    const actions = [section.primary_cta_label, section.secondary_cta_label].filter(Boolean);
    if (actions.length) { const actionList = document.createElement('p'); actionList.className = 'muted'; actionList.textContent = `Buttons: ${actions.join(' · ')}`; card.append(actionList); }
    container.append(card);
  });
}

async function saveHomepageDraft() {
  const config = readHomepageEditor();
  const saved = await apiRequest('/api/v1/admin/public-homepage/draft', { method: 'PUT', body: JSON.stringify(config) });
  renderHomepagePreview(saved);
  setMessage('homepage-message', 'Draft saved privately. It is not public until published.', false);
  return saved;
}

async function uploadHomepageImage(sectionKey, fileInput, editor) {
  const file = fileInput.files?.[0];
  const uploadButton = [...editor.querySelectorAll('button')].find(button => button.textContent === 'Upload image');
  const progress = editor.querySelector('progress');
  const status = editor.querySelector('[data-home-upload-status]');
  if (!file) { status.textContent = 'Choose an image first.'; return; }
  if (!isSupportedGalleryFile(file, 'photo')) { status.textContent = 'Choose a JPEG, PNG, or WebP image.'; return; }
  uploadButton.disabled = true; progress.hidden = false; progress.value = 0; status.textContent = 'Uploading…';
  try {
    const result = await uploadGalleryFile('/api/v1/admin/public-homepage/media', file, 'POST', (loaded, total) => { progress.value = Math.round(loaded / total * 100); });
    editor.querySelector('[data-home-field="image_url"]').value = result.media_url;
    editor.querySelector('[data-home-field="keepImage"]').checked = true;
    editor.querySelector('[data-home-field="keepImage"]').closest('label').classList.remove('hidden');
    status.textContent = 'Image uploaded and attached to this draft section.';
    renderHomepagePreview(readHomepageEditor());
  } catch (error) { status.textContent = error.message; }
  finally { uploadButton.disabled = false; fileInput.value = ''; }
}

async function uploadHomepageCardImage(fileInput, card) {
  const file = fileInput.files?.[0];
  const uploadButton = card.querySelector('[data-home-card-upload-button]');
  const progress = card.querySelector('[data-home-card-upload-progress]');
  const status = card.querySelector('[data-home-card-upload-status]');
  if (!file) { status.textContent = 'Choose an image first.'; return; }
  if (!isSupportedGalleryFile(file, 'photo')) { status.textContent = 'Choose a JPEG, PNG, or WebP image.'; return; }
  uploadButton.disabled = true; progress.hidden = false; progress.value = 0; status.textContent = 'Uploading…';
  try {
    const result = await uploadGalleryFile('/api/v1/admin/public-homepage/media', file, 'POST', (loaded, total) => { progress.value = Math.round(loaded / total * 100); });
    card.querySelector('[data-home-card-field="image_url"]').value = result.media_url;
    const keepPhoto = card.querySelector('[data-home-card-field="keepImage"]');
    keepPhoto.checked = true;
    keepPhoto.closest('label').classList.remove('hidden');
    status.textContent = 'Photo uploaded and attached to this draft card.';
    renderHomepagePreview(readHomepageEditor());
  } catch (error) { status.textContent = error.message; }
  finally { uploadButton.disabled = false; fileInput.value = ''; }
}

async function uploadSiteSettingImage(inputId, settingName, buttonId, progressId, statusId) {
  const fileInput = document.getElementById(inputId);
  const button = document.getElementById(buttonId);
  const progress = document.getElementById(progressId);
  const status = document.getElementById(statusId);
  const file = fileInput.files?.[0];
  if (!file) { status.textContent = 'Choose an image first.'; return; }
  if (!isSupportedGalleryFile(file, 'photo')) { status.textContent = 'Choose a JPEG, PNG, or WebP image.'; return; }
  button.disabled = true; progress.hidden = false; progress.value = 0; status.textContent = 'Uploading…';
  try {
    const result = await uploadGalleryFile('/api/v1/admin/public-homepage/media', file, 'POST', (loaded, total) => { progress.value = Math.round(loaded / total * 100); });
    document.getElementById('site-settings-form').elements[settingName].value = result.media_url;
    status.textContent = 'Uploaded. Save website settings to publish this image.';
  } catch (error) { status.textContent = error.message; }
  finally { button.disabled = false; fileInput.value = ''; }
}

function applySiteSettings(settings) {
  const form = document.getElementById('site-settings-form');
  Object.entries(settings).forEach(([key, value]) => {
    if (key === 'navigation_items') renderSiteNavigationItems(value);
    else if (key === 'footer_links') renderSiteFooterItems(value);
    else if (form.elements[key]) form.elements[key].value = value || '';
  });
  storedSiteSettingKeys = Array.isArray(settings.stored_keys) ? settings.stored_keys : [];
  renderStoredSettingOverrides();
}

function renderStoredSettingOverrides() {
  const body = document.getElementById('stored-setting-records');
  body.replaceChildren();
  storedSiteSettingKeys.forEach(key => {
    const row = document.createElement('tr');
    addCell(row, key);
    const actions = document.createElement('td');
    const reset = document.createElement('button');
    reset.type = 'button';
    reset.className = 'danger-button';
    reset.textContent = 'Reset to default';
    reset.setAttribute('aria-label', `Reset saved setting ${key} to its default`);
    reset.addEventListener('click', async () => {
      if (!window.confirm(`Remove the saved override for “${key}”? The built-in default will become active.`)) return;
      reset.disabled = true;
      try {
        await apiRequest(`/api/v1/admin/settings/${encodeURIComponent(key)}`, { method: 'DELETE' });
        const settings = await apiRequest('/api/v1/admin/settings');
        applySiteSettings(settings);
        setMessage('settings-message', `Saved override for ${key} removed; the default is active.`, false);
      } catch (error) {
        setMessage('settings-message', error.message);
        reset.disabled = false;
      }
    });
    actions.append(reset);
    row.append(actions);
    body.append(row);
  });
  if (!storedSiteSettingKeys.length) emptyTable(body, 'No saved setting overrides are stored.');
}

function readSiteFooterItems() {
  return [...document.querySelectorAll('#site-footer-items .navigation-item')].map(row => ({
    label: row.querySelector('[data-footer-label]').value.trim(),
    url: row.querySelector('[data-footer-url]').value.trim(),
    visible: row.querySelector('[data-footer-visible]').checked,
  }));
}

function renderSiteFooterItems(items) {
  const container = document.getElementById('site-footer-items');
  const footerItems = Array.isArray(items) ? items : [];
  container.replaceChildren();
  footerItems.forEach((item, index) => {
    const row = document.createElement('div'); row.className = 'navigation-item';
    const addInput = (text, value, key, aria) => {
      const label = document.createElement('label'); label.textContent = text;
      const input = document.createElement('input'); input.type = 'text'; input.maxLength = key === 'url' ? 1000 : 50;
      input.required = true; input.value = value || ''; input.setAttribute('aria-label', aria); input.dataset[key] = '';
      label.append(input); return label;
    };
    const label = addInput('Label', item.label, 'footerLabel', `Footer link label ${index + 1}`);
    const url = addInput('Destination', item.url, 'footerUrl', `Footer link URL ${index + 1}`);
    const visibleLabel = document.createElement('label'); visibleLabel.className = 'navigation-visibility';
    const visible = document.createElement('input'); visible.type = 'checkbox'; visible.checked = item.visible !== false; visible.dataset.footerVisible = '';
    visible.setAttribute('aria-label', `Show footer link ${index + 1}`); visibleLabel.append(visible, document.createTextNode('Visible'));
    const actions = document.createElement('div'); actions.className = 'navigation-actions';
    const move = offset => { const current = readSiteFooterItems(); const [moved] = current.splice(index, 1); current.splice(index + offset, 0, moved); renderSiteFooterItems(current); };
    [['↑', -1], ['↓', 1]].forEach(([text, offset]) => {
      const button = document.createElement('button'); button.type = 'button'; button.className = 'quiet'; button.textContent = text;
      button.disabled = offset < 0 ? index === 0 : index === footerItems.length - 1;
      button.setAttribute('aria-label', `Move footer link ${index + 1} ${offset < 0 ? 'up' : 'down'}`); button.addEventListener('click', () => move(offset)); actions.append(button);
    });
    const remove = document.createElement('button'); remove.type = 'button'; remove.className = 'quiet'; remove.textContent = 'Remove';
    remove.setAttribute('aria-label', `Remove footer link ${index + 1}`);
    remove.addEventListener('click', () => { const current = readSiteFooterItems(); current.splice(index, 1); renderSiteFooterItems(current); });
    actions.append(remove); row.append(label, url, visibleLabel, actions); container.append(row);
  });
  document.getElementById('add-site-footer-item').disabled = footerItems.length >= 8;
}

async function loadDashboard() {
  if (activeView === 'platform') return;
  const loading = document.getElementById('records-loading');
  const refresh = document.getElementById('refresh-button');
  const table = document.querySelector('.table-wrap');
  document.getElementById('recycle-bin-empty').hidden = true;
  document.getElementById('clear-audit-log').hidden = true;
  loading.hidden = false;
  refresh.disabled = true;
  table.setAttribute('aria-busy', 'true');
  try {
    const operationalAdmin = hasPermission('dashboard:view');
    const requests = {};
    const request = (key, path) => { requests[key] = apiRequest(path); };
    const list = (key, path, filters = {}) => request(key, paginatedPath(path, key, filters));
    const needsEvents = ['events', 'registrations', 'assignments', 'tasks'].includes(activeView);
    if (needsEvents) {
      list('events', '/api/v1/admin/events', {
        period: activeView === 'events' ? document.getElementById('event-time-filter').value : undefined,
        status_filter: activeView === 'events' && document.getElementById('event-status-filter').value !== 'pending'
          ? document.getElementById('event-status-filter').value || undefined
          : undefined,
        approval_status: activeView === 'events' && document.getElementById('event-status-filter').value === 'pending'
          ? 'pending'
          : undefined,
        search: activeView === 'events' ? document.getElementById('event-search').value : undefined
      });
    }
    if (['applications', 'overview'].includes(activeView)) {
      request('dashboard', '/api/v1/admin/dashboard');
      requests.health = apiRequest('/api/v1/health').catch(error => ({ status: 'unavailable', detail: error.message }));
    }
    if (activeView === 'applications') {
      list('applications', '/api/v1/admin/applications', {
        status_filter: document.getElementById('application-status-filter').value,
        search: document.getElementById('application-search').value
      });
      list('unreadMessages', '/api/v1/admin/messages', { status_filter: 'unread' });
    }
    if (activeView === 'messages') {
      list('messages', '/api/v1/admin/messages', {
        status_filter: document.getElementById('message-status-filter').value,
        search: document.getElementById('message-search').value
      });
      list('unreadMessages', '/api/v1/admin/messages', { status_filter: 'unread' });
    }
    if (activeView === 'tickets') {
      list('tickets', '/api/v1/support/tickets', { status: document.getElementById('ticket-status-filter').value });
    }
    if (activeView === 'members') {
      request('memberYears', '/api/v1/admin/member-years');
      list('members', '/api/v1/admin/members', {
        bs_year: selectedMemberYear || undefined,
        search: document.getElementById('member-search').value
      });
    }
    if (activeView === 'users') {
      list('users', '/api/v1/admin/users', { search: document.getElementById('account-search').value });
    }
    if (activeView === 'assignments' && hasPermission('assignments:manage')) {
      request('executives', '/api/v1/admin/executives');
    }
    if ((activeView === 'users' || activeView === 'roles') && hasPermission('roles:manage')) request('roles', '/api/v1/admin/roles');
    if (activeView === 'audit') {
      list('audit', '/api/v1/admin/audit', {
        search: document.getElementById('audit-search').value,
        actor: document.getElementById('audit-actor').value,
        action: document.getElementById('audit-action').value,
        entity_type: document.getElementById('audit-entity').value,
        from_date: document.getElementById('audit-from-date').value,
        to_date: document.getElementById('audit-to-date').value
      });
    }
    if (activeView === 'recycle-bin') list('recycleBin', '/api/v1/admin/recycle-bin');
    if (activeView === 'gallery') {
      list('gallery', '/api/v1/admin/gallery', {
        search: document.getElementById('gallery-search').value,
        type: document.getElementById('gallery-type-filter').value,
        is_published: document.getElementById('gallery-status-filter').value
      });
      request('categories', '/api/v1/admin/gallery/categories');
    }
    if (activeView === 'announcements') {
      list('announcements', '/api/v1/admin/announcements', {
        search: document.getElementById('announcement-search').value,
        status_filter: document.getElementById('announcement-status-filter').value
      });
    }
    if (activeView === 'site-content') {
      list('siteContent', '/api/v1/admin/site-content', {
        section: document.getElementById('site-content-filter').value,
        search: document.getElementById('site-content-search').value
      });
    }
    if (activeView === 'homepage') request('homepage', '/api/v1/admin/public-homepage');
    if (activeView === 'settings') request('settings', '/api/v1/admin/settings');
    if (activeView === 'registrations' && selectedEventSlug) {
      list('registrations', `/api/v1/admin/events/${encodeURIComponent(selectedEventSlug)}/registrations`);
    }
    if (activeView === 'assignments' && selectedEventSlug) {
      request('assignments', `/api/v1/admin/events/${encodeURIComponent(selectedEventSlug)}/assignments`);
    }
    if (activeView === 'tasks' && selectedEventSlug) {
      request('tasks', `/api/v1/admin/events/${encodeURIComponent(selectedEventSlug)}/tasks`);
      if (hasPermission('tasks:manage')) {
        request('assignments', `/api/v1/admin/events/${encodeURIComponent(selectedEventSlug)}/assignments`);
      }
    }
    const loaded = Object.keys(requests).length
      ? Object.fromEntries(await Promise.all(Object.entries(requests).map(async ([key, promise]) => [key, await promise])))
      : {};
    const listKey = viewListKeys[activeView];
    const page = listKey ? loaded[listKey]?.pagination : null;
    if (page && page.offset > 0 && page.offset >= page.total) {
      listOffsets[listKey] = Math.max(0, page.offset - page.limit);
      return await loadDashboard();
    }

  if (loaded.events) {
    eventRecords = loaded.events.data;
    document.getElementById('event-total').textContent = String(loaded.events.pagination.total);
  }
  if (loaded.dashboard) {
    const overview = loaded.dashboard;
    document.getElementById('member-total').textContent = String(overview.total_members);
    document.getElementById('active-member-total').textContent = String(overview.active_members);
    document.getElementById('application-total').textContent = String(overview.total_applications);
    document.getElementById('application-pending').textContent = String(overview.pending_applications);
    document.getElementById('application-decisions').textContent = `${overview.approved_applications} / ${overview.rejected_applications}`;
    document.getElementById('application-new-month').textContent = String(overview.new_applications_this_month);
    document.getElementById('user-total').textContent = String(overview.total_users);
    document.getElementById('member-account-total').textContent = String(overview.registered_members);
    document.getElementById('user-active-inactive').textContent = `${overview.active_users} / ${overview.inactive_users}`;
    document.getElementById('user-new-month').textContent = String(overview.new_accounts_this_month);
    document.getElementById('record-total').textContent = String(overview.total_records);
    document.getElementById('event-total').textContent = String(overview.total_events);
    document.getElementById('upcoming-event-total').textContent = String(overview.upcoming_events);
    document.getElementById('registration-total').textContent = String(overview.event_registrations);
    document.getElementById('message-total').textContent = String(overview.total_messages);
    document.getElementById('message-unread').textContent = String(overview.unread_messages);
    document.getElementById('gallery-total').textContent = String(overview.gallery_items);
    document.getElementById('announcement-total').textContent = String(overview.announcements);
    window.dispatchEvent(new CustomEvent('ccrc:admin-dashboard-updated', { detail: overview }));
  }
  if (loaded.health) {
    const health = loaded.health;
    const summary = health.status === 'ok'
      ? `API: healthy · Database: ${health.database} · Shared rate limiter: ${health.cache === 'not_configured' ? 'local process mode' : health.cache}`
      : `Health check unavailable: ${health.detail || 'Service temporarily unavailable'}`;
    document.getElementById('system-health-summary').textContent = summary;
  }
  if (loaded.applications) applicationRecords = loaded.applications.data;
  if (loaded.messages) messageRecords = loaded.messages.data;
  if (loaded.tickets) supportTicketRecords = loaded.tickets.data;
  if (loaded.unreadMessages) {
    const unreadCount = loaded.unreadMessages.pagination.total;
    const badge = document.getElementById('nav-message-count');
    badge.textContent = String(unreadCount);
    badge.classList.toggle('hidden', unreadCount === 0);
  }
  if (loaded.memberYears) {
    memberYearRecords = Array.isArray(loaded.memberYears.years) ? loaded.memberYears.years : [];
    memberActiveYear = Number(loaded.memberYears.active_year) || 2083;
    if (!selectedMemberYear || !memberYearRecords.some(year => year.bs_year === selectedMemberYear)) {
      selectedMemberYear = memberActiveYear;
    }
    renderMemberYearSelectors();
  }
  if (loaded.members) {
    memberRecords = loaded.members.data;
    document.getElementById('member-total').textContent = String(loaded.members.pagination.total);
  }
  if (loaded.users) adminUserRecords = loaded.users.data;
  if (loaded.executives) executiveRecords = loaded.executives;
  if (loaded.roles) {
    roleRecords = loaded.roles.roles;
    permissionCatalog = loaded.roles.permissions;
    managedPermissionRecords = loaded.roles.managed_permissions || [];
    refreshAssignableRoleOptions();
  }
  if (loaded.audit) {
    auditRecords = loaded.audit.data;
    auditDeletableTotal = loaded.audit.pagination.deletable_total ?? loaded.audit.pagination.total;
  }
  if (loaded.recycleBin) {
    recycleBinRecords = loaded.recycleBin.data;
    recycleBinTotal = loaded.recycleBin.pagination.total;
  }
  if (loaded.gallery) {
    galleryRecords = loaded.gallery.data;
    document.getElementById('gallery-total').textContent = String(loaded.gallery.pagination.total);
  }
  if (loaded.categories) galleryCategories = loaded.categories;
  if (loaded.announcements) {
    announcementRecords = loaded.announcements.data;
    document.getElementById('announcement-total').textContent = String(loaded.announcements.pagination.total);
  }
  if (loaded.siteContent) siteContentRecords = loaded.siteContent.data;
  if (loaded.homepage) renderHomepageEditor(loaded.homepage);
  if (loaded.settings) applySiteSettings(loaded.settings);
  if (loaded.registrations) registrationRecords = loaded.registrations.data;
  if (loaded.assignments) {
    assignmentRecords = Array.isArray(loaded.assignments.data)
      ? loaded.assignments.data
      : Array.isArray(loaded.assignments) ? loaded.assignments : [];
  }
  if (loaded.tasks) {
    taskRecords = Array.isArray(loaded.tasks.data)
      ? loaded.tasks.data
      : Array.isArray(loaded.tasks) ? loaded.tasks : [];
  }

  const isOverview = ['applications', 'overview'].includes(activeView) && operationalAdmin;
  const reportsVisible = hasPermission('reports:export') && (
    (operationalAdmin && isOverview) || (isBoardMember() && ['events', 'members', 'announcements'].includes(activeView))
  );
  document.querySelector('.overview-intro').classList.toggle('hidden', !isOverview);
  document.querySelector('.stats').classList.toggle('hidden', !isOverview);
  document.getElementById('dashboard-analytics').classList.toggle('hidden', !isOverview);
  document.getElementById('system-health').classList.toggle('hidden', !isOverview);
  document.getElementById('report-tools').classList.toggle('hidden', !reportsVisible);
  document.getElementById('applications-tools').classList.toggle('hidden', activeView !== 'applications');
  document.getElementById('tickets-tools').classList.toggle('hidden', activeView !== 'tickets');
  document.getElementById('admin-ticket-detail').classList.toggle('hidden', activeView !== 'tickets' || !selectedSupportTicket);
  document.getElementById('audit-tools').classList.toggle('hidden', activeView !== 'audit');
  document.getElementById('member-tools').classList.toggle('hidden', activeView !== 'members');
  document.getElementById('user-tools').classList.toggle('hidden', activeView !== 'users');
  document.getElementById('roles-tools').classList.toggle('hidden', activeView !== 'roles');
  const hideRecordsTable = ['roles', 'overview', 'homepage', 'settings'].includes(activeView);
  document.querySelector('#records-head').closest('.table-wrap').classList.toggle('hidden', hideRecordsTable);
  document.getElementById('records-pagination').hidden = hideRecordsTable;
  document.getElementById('event-tools').classList.toggle('hidden', !['events', 'registrations', 'assignments', 'tasks'].includes(activeView));
  document.getElementById('assignment-tools').classList.toggle('hidden', activeView !== 'assignments');
  document.getElementById('assignment-form').classList.toggle('hidden', !hasPermission('assignments:manage'));
  document.getElementById('task-tools').classList.toggle('hidden', activeView !== 'tasks');
  document.getElementById('gallery-tools').classList.toggle('hidden', activeView !== 'gallery');
  document.getElementById('announcement-tools').classList.toggle('hidden', activeView !== 'announcements');
  document.getElementById('site-content-tools').classList.toggle('hidden', activeView !== 'site-content');
  document.getElementById('homepage-tools').classList.toggle('hidden', activeView !== 'homepage');
  document.getElementById('messages-tools').classList.toggle('hidden', activeView !== 'messages');
  document.getElementById('settings-tools').classList.toggle('hidden', activeView !== 'settings');
  document.getElementById('task-form').classList.toggle('hidden', !(isExecutive() || hasPermission('tasks:manage')));
  document.getElementById('task-assignee-wrapper').classList.toggle('hidden', isExecutive());

  renderGalleryCategories();
  if (activeView === 'applications') renderApplications();
  else if (activeView === 'overview') {
    document.getElementById('records-head').replaceChildren();
    document.getElementById('records-body').replaceChildren();
  }
  else if (activeView === 'messages') renderMessages();
  else if (activeView === 'tickets') renderSupportTickets();
  else if (activeView === 'members') renderMembers();
  else if (activeView === 'users') renderUsers();
  else if (activeView === 'roles') renderRoles();
  else if (activeView === 'audit') renderAudit();
  else if (activeView === 'recycle-bin') renderRecycleBin();
  else if (activeView === 'events') renderEvents();
  else if (activeView === 'gallery') renderGallery();
  else if (activeView === 'announcements') renderAnnouncements();
  else if (activeView === 'site-content') renderSiteContent();
  else if (activeView === 'registrations') {
    const selectedEvent = eventRecords.find(item => item.slug === selectedEventSlug);
    if (selectedEvent) renderRegistrations(selectedEvent.title);
    else renderEvents();
  } else if (activeView === 'assignments') renderAssignments();
  else if (activeView === 'tasks') renderEventTasks();
  else if (activeView === 'settings') {
    const body = document.getElementById('records-body');
    document.getElementById('records-head').replaceChildren();
    body.replaceChildren();
    emptyTable(body, 'Manage public branding, header/footer navigation, and contact details in the settings form above.');
  }
  updatePagination(page);
  } finally {
    loading.hidden = true;
    refresh.disabled = false;
    table.removeAttribute('aria-busy');
  }
}

async function openSession(user) {
  showDashboard(user);
  const csrf = await apiRequest('/api/v1/auth/csrf');
  csrfToken = csrf.csrf_token;
  await loadDashboard();
}

function showMfaChallenge(challenge) {
  mfaChallengeToken = challenge.challenge_token;
  pendingMfaSession = null;
  document.getElementById('dashboard').classList.add('hidden');
  document.getElementById('login-panel').classList.add('hidden');
  document.getElementById('reset-password-panel').classList.add('hidden');
  document.getElementById('mfa-panel').classList.remove('hidden');
  document.getElementById('mfa-back-to-login').hidden = false;
  const setupDetails = document.getElementById('mfa-setup-details');
  setupDetails.hidden = !challenge.setup_required;
  if (challenge.setup_required) {
    document.getElementById('mfa-qr-code').src = challenge.qr_code_data_uri;
    document.getElementById('mfa-secret').textContent = challenge.secret;
    document.getElementById('mfa-intro').textContent = 'Set up an authenticator app, then enter its current six-digit code to finish signing in.';
  } else {
    document.getElementById('mfa-qr-code').removeAttribute('src');
    document.getElementById('mfa-secret').textContent = '';
    document.getElementById('mfa-intro').textContent = 'Enter a code from your authenticator app or an unused recovery code.';
  }
  document.getElementById('mfa-form').hidden = false;
  document.getElementById('mfa-recovery-panel').hidden = true;
  document.getElementById('mfa-recovery-codes').textContent = '';
  document.getElementById('mfa-recovery-codes').hidden = false;
  document.getElementById('mfa-recovery-instructions').textContent = 'Save these recovery codes in a secure place. Each code can be used once; they cannot be displayed again.';
  document.getElementById('mfa-continue').textContent = 'I saved my recovery codes';
  document.getElementById('mfa-continue').hidden = true;
  document.getElementById('mfa-code').value = '';
  setMessage('mfa-message', '', false);
  document.getElementById('mfa-code').focus();
}

async function continueMfaSession(session) {
  pendingMfaSession = session;
  try {
    await openSession(session.user);
    pendingMfaSession = null;
  } catch (error) {
    document.getElementById('dashboard').classList.add('hidden');
    document.getElementById('mfa-panel').classList.remove('hidden');
    document.getElementById('mfa-form').hidden = true;
    document.getElementById('mfa-recovery-panel').hidden = false;
    const recoveryCodes = document.getElementById('mfa-recovery-codes');
    recoveryCodes.hidden = !Array.isArray(session.recovery_codes) || !session.recovery_codes.length;
    document.getElementById('mfa-recovery-instructions').textContent = recoveryCodes.hidden
      ? 'Your authenticator code was accepted, but the dashboard could not load. Retry safely without signing in again.'
      : 'Keep these recovery codes safe. The dashboard could not load yet; the codes remain visible while you retry.';
    document.getElementById('mfa-continue').textContent = 'Retry dashboard access';
    document.getElementById('mfa-continue').hidden = false;
    setMessage('mfa-message', `Sign-in was verified, but the dashboard could not load: ${error.message}`);
  }
}

document.getElementById('login-form').addEventListener('submit', async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('button[type="submit"]');
  button.disabled = true;
  setMessage('login-message', 'Signing in…', false);
  let session;
  try {
    session = await apiRequest('/api/v1/auth/login', {
      method: 'POST',
      body: JSON.stringify({ login_id: form.elements.login_id.value, password: form.elements.password.value })
    });
    form.reset();
    if (session.mfa_required) {
      showMfaChallenge(session);
      return;
    }
    csrfToken = session.csrf_token;
    if (session.user.role === 'member') {
      window.location.assign('/member');
      return;
    }
  } catch (error) {
    showLogin();
    const retryAfter = Number(error.retryAfter);
    const retryDelay = retryAfter < 60
      ? `${retryAfter} second${retryAfter === 1 ? '' : 's'}`
      : `${Math.ceil(retryAfter / 60)} minute${Math.ceil(retryAfter / 60) === 1 ? '' : 's'}`;
    const message = error.status === 429 && retryAfter > 0
      ? `Too many sign-in attempts. Please try again in ${retryDelay}.`
      : error.status ? error.message : 'Unable to reach the sign-in service. Check your connection and try again.';
    setMessage('login-message', message);
    button.disabled = false;
    return;
  }

  try {
    await openSession(session.user);
  } catch (error) {
    setMessage('dashboard-message', `Signed in, but the dashboard could not load: ${error.message}`);
  } finally { button.disabled = false; }
});

document.getElementById('mfa-form').addEventListener('submit', async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('button[type="submit"]');
  button.disabled = true;
  setMessage('mfa-message', 'Verifying code…', false);
  try {
    const session = await apiRequest('/api/v1/auth/mfa/verify', {
      method: 'POST',
      body: JSON.stringify({ challenge_token: mfaChallengeToken, code: form.elements.code.value })
    });
    form.reset();
    mfaChallengeToken = '';
    if (Array.isArray(session.recovery_codes) && session.recovery_codes.length) {
      pendingMfaSession = session;
      form.hidden = true;
      document.getElementById('mfa-recovery-codes').textContent = session.recovery_codes.join('\n');
      document.getElementById('mfa-recovery-panel').hidden = false;
      document.getElementById('mfa-continue').hidden = false;
      document.getElementById('mfa-back-to-login').hidden = true;
      setMessage('mfa-message', 'Administrator MFA is enabled.', false);
      document.getElementById('mfa-continue').focus();
      return;
    }
    pendingMfaSession = session;
    document.getElementById('mfa-back-to-login').hidden = true;
    await continueMfaSession(session);
  } catch (error) {
    setMessage('mfa-message', error.status ? error.message : 'Unable to reach the sign-in service. Check your connection and try again.');
  } finally {
    button.disabled = false;
  }
});

document.getElementById('mfa-continue').addEventListener('click', async () => {
  if (!pendingMfaSession) return;
  const session = pendingMfaSession;
  await continueMfaSession(session);
});

document.getElementById('mfa-back-to-login').addEventListener('click', showLogin);
document.getElementById('reset-back-to-login').addEventListener('click', showLogin);

document.getElementById('reset-password-form').addEventListener('submit', async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('[type="submit"]');
  if (form.elements.new_password.value !== form.elements.confirm_password.value) {
    setMessage('reset-password-message', 'The passwords do not match.');
    return;
  }
  button.disabled = true;
  setMessage('reset-password-message', 'Updating password…', false);
  try {
    await apiRequest('/api/v1/auth/reset-password', {
      method: 'POST',
      body: JSON.stringify({ token: form.elements.token.value, new_password: form.elements.new_password.value })
    });
    form.reset();
    showLogin();
    setMessage('login-message', 'Password updated. Sign in with your new password.', false);
  } catch (error) {
    setMessage('reset-password-message', error.message);
  } finally { button.disabled = false; }
});

document.getElementById('logout-button').addEventListener('click', async event => {
  const button = event.currentTarget;
  button.disabled = true;
  let message = 'You have been logged out.';
  try { await apiRequest('/api/v1/auth/logout', { method: 'POST' }); }
  catch (_) { message = 'This dashboard session has ended. Sign in again to continue.'; }
  showLogin();
  setMessage('login-message', message, false);
  button.disabled = false;
});

const sessionSecurityDialog = document.getElementById('session-security-dialog');
function formatSessionDate(value) {
  const date = new Date(value);
  return Number.isNaN(date.valueOf()) ? 'Unknown' : date.toLocaleString();
}

async function loadOwnSessions() {
  const body = document.getElementById('session-records');
  const message = document.getElementById('session-security-message');
  body.replaceChildren();
  setMessage('session-security-message', 'Loading active sessions…', false);
  try {
    const result = await apiRequest('/api/v1/auth/sessions');
    result.forEach(session => {
      const row = document.createElement('tr');
      addCell(row, formatSessionDate(session.created_at));
      addCell(row, formatSessionDate(session.expires_at));
      addCell(row, session.is_current ? 'This session' : 'Other session');
      const actions = document.createElement('td');
      if (session.is_current) {
        actions.textContent = 'Current';
      } else {
        const revoke = document.createElement('button');
        revoke.type = 'button';
        revoke.className = 'quiet';
        revoke.textContent = 'Sign out';
        revoke.dataset.revokeSession = String(session.id);
        actions.append(revoke);
      }
      row.append(actions);
      body.append(row);
    });
    if (!result.length) setMessage('session-security-message', 'No active sessions were found.', false);
    else setMessage('session-security-message', `${result.length} active session${result.length === 1 ? '' : 's'} found.`, false);
  } catch (error) {
    setMessage('session-security-message', error.message);
  }
}

document.getElementById('session-security-open').addEventListener('click', async () => {
  sessionSecurityDialog.showModal();
  await loadOwnSessions();
});
document.getElementById('close-session-security').addEventListener('click', () => {
  sessionSecurityDialog.close();
});
document.getElementById('revoke-other-sessions').addEventListener('click', async event => {
  const button = event.currentTarget;
  button.disabled = true;
  try {
    const result = await apiRequest('/api/v1/auth/sessions/revoke-others', { method: 'POST' });
    await loadOwnSessions();
    setMessage('session-security-message', `${result.revoked} other session${result.revoked === 1 ? '' : 's'} signed out.`, false);
  } catch (error) {
    setMessage('session-security-message', error.message);
  } finally { button.disabled = false; }
});
document.getElementById('session-records').addEventListener('click', async event => {
  const button = event.target.closest('[data-revoke-session]');
  if (!button) return;
  button.disabled = true;
  try {
    const result = await apiRequest(`/api/v1/auth/sessions/${encodeURIComponent(button.dataset.revokeSession)}`, { method: 'DELETE' });
    if (result.current_session) {
      sessionSecurityDialog.close();
      showLogin();
      setMessage('login-message', 'This session was signed out. Sign in again to continue.', false);
      return;
    }
    await loadOwnSessions();
  } catch (error) {
    setMessage('session-security-message', error.message);
    button.disabled = false;
  }
});

document.querySelectorAll('[data-view]').forEach(button => button.addEventListener('click', () => {
  activeView = button.dataset.view;
  const isPlatformView = activeView === 'platform';
  document.getElementById('platform-dashboard-root').classList.toggle('hidden', !isPlatformView);
  document.body.classList.toggle('platform-mode', isPlatformView);
  selectedSupportTicket = null;
  document.getElementById('admin-ticket-detail').classList.add('hidden');
  document.querySelectorAll('[data-view]').forEach(item => item.setAttribute('aria-pressed', String(item === button)));
  ['user-form', 'member-form', 'event-form', 'gallery-form', 'announcement-form', 'site-content-form'].forEach(id => document.getElementById(id).classList.add('hidden'));
  if (!isPlatformView) loadDashboard().catch(error => setMessage('dashboard-message', error.message));
}));

window.addEventListener('ccrc:platform-exit', platformEvent => {
  const requestedView = platformEvent instanceof CustomEvent ? platformEvent.detail?.view : undefined;
  const requestedButton = requestedView
    ? document.querySelector(`[data-view="${CSS.escape(requestedView)}"]:not([hidden])`)
    : null;
  const fallbackView = document.querySelector('[data-view="applications"]:not([hidden])')
    || document.querySelector('[data-view="overview"]:not([hidden])');
  (requestedButton || fallbackView)?.click();
});

window.addEventListener('error', event => {
  const failedAsset = event.target;
  const isPlatformAsset = failedAsset instanceof HTMLScriptElement
    ? failedAsset.src.includes('/admin/admin-analytics.js')
    : failedAsset instanceof HTMLLinkElement && failedAsset.href.includes('/admin/admin-analytics.css');
  if (!isPlatformAsset) return;
  document.getElementById('platform-dashboard-loading').hidden = true;
  document.getElementById('platform-dashboard-error').hidden = false;
}, true);

document.getElementById('platform-dashboard-retry').addEventListener('click', () => window.location.reload());
document.getElementById('platform-dashboard-return').addEventListener('click', () => {
  window.dispatchEvent(new Event('ccrc:platform-exit'));
});

document.getElementById('member-year-filter').addEventListener('change', event => {
  selectedMemberYear = Number(event.currentTarget.value);
  listOffsets.members = 0;
  document.getElementById('member-form').classList.add('hidden');
  loadDashboard().catch(error => setMessage('dashboard-message', error.message));
});

document.getElementById('member-copy-target-year').addEventListener('change', renderMembers);

document.getElementById('member-year-create-form').addEventListener('submit', async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('[type="submit"]');
  const bsYear = Number(form.elements.bs_year.value);
  button.disabled = true;
  try {
    await apiRequest('/api/v1/admin/member-years', {
      method: 'POST',
      body: JSON.stringify({ bs_year: bsYear, make_active: form.elements.make_active.checked })
    });
    selectedMemberYear = bsYear;
    form.reset();
    await loadDashboard();
    setMessage('member-year-message', `BS year ${bsYear} created.`, false);
  } catch (error) {
    setMessage('member-year-message', error.message);
  } finally { button.disabled = false; }
});

document.getElementById('activate-member-year').addEventListener('click', async () => {
  if (!selectedMemberYear || selectedMemberYear === memberActiveYear) return;
  if (!window.confirm(`Make BS ${selectedMemberYear} the active year shown by default on the public website?`)) return;
  const button = document.getElementById('activate-member-year');
  button.disabled = true;
  try {
    await apiRequest(`/api/v1/admin/member-years/${selectedMemberYear}/activate`, { method: 'PUT' });
    await loadDashboard();
    setMessage('member-year-message', `BS ${selectedMemberYear} is now the public active year.`, false);
  } catch (error) {
    setMessage('member-year-message', error.message);
  } finally { button.disabled = selectedMemberYear === memberActiveYear; }
});

document.getElementById('export-member-year').addEventListener('click', async () => {
  const bsYear = selectedMemberYear;
  if (!bsYear) return;
  const button = document.getElementById('export-member-year');
  button.disabled = true;
  try {
    const response = await fetch(`/api/v1/admin/member-years/${bsYear}/export.csv`, { credentials: 'same-origin' });
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}));
      throw new Error(payload.detail || `Export failed (${response.status})`);
    }
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement('a');
    link.href = url;
    link.download = `members-${bsYear}.csv`;
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    setMessage('member-year-message', `BS ${bsYear} CSV exported.`, false);
  } catch (error) {
    setMessage('member-year-message', error.message);
  } finally { button.disabled = false; }
});

document.getElementById('import-member-year').addEventListener('click', async () => {
  const input = document.getElementById('import-member-year-file');
  const file = input.files[0];
  const bsYear = selectedMemberYear;
  if (!file || !bsYear) {
    setMessage('member-year-message', 'Choose a CSV file and BS year before importing.');
    return;
  }
  const button = document.getElementById('import-member-year');
  button.disabled = true;
  try {
    const response = await fetch(`/api/v1/admin/member-years/${bsYear}/import`, {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'text/csv; charset=utf-8', 'X-CSRF-Token': csrfToken },
      body: await file.text()
    });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(result.detail || `Import failed (${response.status})`);
    input.value = '';
    await loadDashboard();
    setMessage('member-year-message', `${result.data.imported} member record${result.data.imported === 1 ? '' : 's'} imported into BS ${bsYear}.`, false);
  } catch (error) {
    setMessage('member-year-message', error.message);
  } finally { button.disabled = false; }
});

[
  'application-search', 'account-search', 'member-search', 'event-search', 'gallery-search',
  'announcement-search', 'site-content-search', 'message-search', 'audit-search',
  'audit-actor', 'audit-action', 'audit-entity'
].forEach(bindSearchFilter);
[
  'application-status-filter', 'event-time-filter', 'event-status-filter', 'gallery-type-filter', 'gallery-status-filter',
  'announcement-status-filter', 'message-status-filter', 'ticket-status-filter', 'site-content-filter'
].forEach(id => document.getElementById(id).addEventListener('change', reloadFilteredList));

document.getElementById('filter-audit-button').addEventListener('click', reloadFilteredList);
document.getElementById('clear-audit-filters').addEventListener('click', () => {
  ['audit-search', 'audit-actor', 'audit-action', 'audit-entity', 'audit-from-date', 'audit-to-date']
    .forEach(id => { document.getElementById(id).value = ''; });
  reloadFilteredList();
});

document.getElementById('records-previous').addEventListener('click', () => {
  const listKey = viewListKeys[activeView];
  if (!listKey) return;
  listOffsets[listKey] = Math.max(0, (listOffsets[listKey] || 0) - dashboardPageSize);
  loadDashboard().catch(error => setMessage('dashboard-message', error.message));
});

document.getElementById('records-next').addEventListener('click', () => {
  const listKey = viewListKeys[activeView];
  if (!listKey) return;
  listOffsets[listKey] = (listOffsets[listKey] || 0) + dashboardPageSize;
  loadDashboard().catch(error => setMessage('dashboard-message', error.message));
});

document.getElementById('close-reply-dialog').addEventListener('click', () => {
  document.getElementById('reply-dialog').close();
});

document.getElementById('admin-ticket-close').addEventListener('click', () => {
  selectedSupportTicket = null;
  document.getElementById('admin-ticket-detail').classList.add('hidden');
});

document.getElementById('admin-ticket-update-form').addEventListener('submit', async event => {
  event.preventDefault();
  if (!selectedSupportTicket) return;
  const form = event.currentTarget;
  const button = form.querySelector('[type="submit"]');
  const payload = { status: form.elements.status.value, priority: form.elements.priority.value };
  if (form.elements.assigned_to.value) payload.assigned_to = Number(form.elements.assigned_to.value);
  button.disabled = true;
  setMessage('admin-ticket-update-message', 'Saving ticket updates…', false);
  try {
    await apiRequest(`/api/v1/support/tickets/${encodeURIComponent(selectedSupportTicket.reference_id)}`, {
      method: 'PATCH', body: JSON.stringify(payload)
    });
    const referenceId = selectedSupportTicket.reference_id;
    await loadDashboard();
    await openSupportTicket(referenceId);
    setMessage('admin-ticket-update-message', 'Ticket status, priority, and assignment were saved.', false);
  } catch (error) {
    setMessage('admin-ticket-update-message', error.message);
  } finally { button.disabled = false; }
});

document.getElementById('admin-ticket-reply-form').addEventListener('submit', async event => {
  event.preventDefault();
  if (!selectedSupportTicket) return;
  const form = event.currentTarget;
  const button = form.querySelector('[type="submit"]');
  const referenceId = selectedSupportTicket.reference_id;
  button.disabled = true;
  setMessage('admin-ticket-reply-message', 'Adding message…', false);
  try {
    await apiRequest(`/api/v1/support/tickets/${encodeURIComponent(referenceId)}/messages`, {
      method: 'POST', body: JSON.stringify({ body: form.elements.body.value, internal: form.elements.internal.checked })
    });
    form.reset();
    await openSupportTicket(referenceId);
    setMessage('admin-ticket-reply-message', 'Message saved to the support conversation.', false);
    await loadDashboard();
  } catch (error) {
    setMessage('admin-ticket-reply-message', error.message);
  } finally { button.disabled = false; }
});

document.getElementById('reply-form').addEventListener('submit', async event => {
  event.preventDefault();
  if (!selectedMessage) return;
  const form = event.currentTarget;
  const button = form.querySelector('[type="submit"]');
  button.disabled = true;
  setMessage('reply-dialog-message', 'Sending reply…', false);
  try {
    await apiRequest(`/api/v1/admin/messages/${encodeURIComponent(selectedMessage.reference_id)}/replies`, {
      method: 'POST', body: JSON.stringify({ body: form.elements.body.value })
    });
    document.getElementById('reply-dialog').close();
    selectedMessage = null;
    setMessage('dashboard-message', 'Reply sent and saved to the conversation.', false);
    await loadDashboard();
  } catch (error) {
    setMessage('reply-dialog-message', error.message);
  } finally { button.disabled = false; }
});

document.getElementById('site-settings-form').addEventListener('submit', async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('[type="submit"]');
  const payload = Object.fromEntries(new FormData(form).entries());
  payload.navigation_items = readSiteNavigationItems();
  payload.footer_links = readSiteFooterItems();
  ['contact_email', 'contact_phone', 'contact_address', 'logo_url', 'facebook_url', 'instagram_url', 'college_url', 'college_logo_url', 'footer_credit_url'].forEach(key => { payload[key] = payload[key].trim() || null; });
  button.disabled = true;
  setMessage('settings-message', 'Saving public site settings…', false);
  try {
    const saved = await apiRequest('/api/v1/admin/settings', { method: 'PUT', body: JSON.stringify(payload) });
    applySiteSettings(saved);
    setMessage('settings-message', 'Website settings saved. Changes are visible on the public website.', false);
  } catch (error) {
    setMessage('settings-message', error.message);
  } finally { button.disabled = false; }
});

document.getElementById('add-site-navigation-item').addEventListener('click', () => {
  renderSiteNavigationItems([...readSiteNavigationItems(), { label: '', url: '', visible: true }]);
  const inputs = document.querySelectorAll('#site-navigation-items [data-navigation-label]');
  inputs[inputs.length - 1]?.focus();
});

document.getElementById('add-site-footer-item').addEventListener('click', () => {
  renderSiteFooterItems([...readSiteFooterItems(), { label: '', url: '', visible: true }]);
  const inputs = document.querySelectorAll('#site-footer-items [data-footer-label]');
  inputs[inputs.length - 1]?.focus();
});

document.getElementById('upload-site-logo').addEventListener('click', () => uploadSiteSettingImage('setting-logo-file', 'logo_url', 'upload-site-logo', 'setting-logo-progress', 'setting-logo-status'));
document.getElementById('upload-college-logo').addEventListener('click', () => uploadSiteSettingImage('setting-college-logo-file', 'college_logo_url', 'upload-college-logo', 'setting-college-logo-progress', 'setting-college-logo-status'));

document.getElementById('homepage-section-editors').addEventListener('input', () => {
  try { renderHomepagePreview(readHomepageEditor()); } catch (_) { /* Keep the last safe preview while the form is incomplete. */ }
});

document.getElementById('homepage-form').addEventListener('submit', async event => {
  event.preventDefault();
  const button = document.getElementById('save-homepage-draft');
  button.disabled = true;
  setMessage('homepage-message', 'Saving private homepage draft…', false);
  try {
    await saveHomepageDraft();
  } catch (error) { setMessage('homepage-message', error.message); }
  finally { button.disabled = false; }
});

document.getElementById('publish-homepage').addEventListener('click', async event => {
  if (!window.confirm('Publish the current homepage draft now? Visitors will see these changes immediately.')) return;
  const button = event.currentTarget;
  button.disabled = true;
  setMessage('homepage-message', 'Saving and publishing homepage…', false);
  try {
    await saveHomepageDraft();
    const result = await apiRequest('/api/v1/admin/public-homepage/publish', { method: 'POST' });
    document.getElementById('homepage-publish-status').textContent = 'The current homepage draft is now published.';
    setMessage('homepage-message', `Homepage published with ${result.homepage.sections.length} managed sections.`, false);
  } catch (error) { setMessage('homepage-message', error.message); }
  finally { button.disabled = false; }
});

document.getElementById('preview-homepage-button').addEventListener('click', async () => {
  const previewWindow = window.open('about:blank', '_blank');
  if (!previewWindow) { setMessage('homepage-message', 'Allow pop-ups to open the protected preview.'); return; }
  previewWindow.opener = null;
  try {
    await saveHomepageDraft();
    previewWindow.location.replace('/?preview=homepage');
    setMessage('homepage-message', 'Draft saved. The protected public-site preview is open in a new tab.', false);
  } catch (error) {
    previewWindow.close();
    setMessage('homepage-message', error.message);
  }
});

document.getElementById('new-user-button').addEventListener('click', () => {
  const form = document.getElementById('user-form');
  form.reset();
  form.elements.role.value = 'administrator';
  form.classList.remove('hidden');
  form.elements.name.focus();
});

document.getElementById('cancel-user-button').addEventListener('click', () => {
  document.getElementById('user-form').classList.add('hidden');
});

document.getElementById('user-form').addEventListener('submit', async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('[type="submit"]');
  button.disabled = true;
  try {
    const result = await apiRequest('/api/v1/admin/users', {
      method: 'POST',
      body: JSON.stringify({
        name: form.elements.name.value,
        login_id: form.elements.login_id.value,
        email: form.elements.email.value.trim() || null,
        role: form.elements.role.value,
        permanent_password: form.elements.permanent_password.value
      })
    });
    form.reset();
    form.classList.add('hidden');
    setMessage('dashboard-message', `${result.name} (${result.login_id}) was created. Share the permanent password securely.`, false);
    await loadDashboard();
  } catch (error) {
    setMessage('dashboard-message', error.message);
  } finally { button.disabled = false; }
});

document.getElementById('close-account-password').addEventListener('click', () => {
  document.getElementById('account-password-dialog').close();
});

document.getElementById('account-password-form').addEventListener('submit', async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('[type="submit"]');
  if (form.elements.new_password.value !== form.elements.confirm_password.value) {
    setMessage('account-password-message', 'The passwords do not match.');
    return;
  }
  button.disabled = true;
  setMessage('account-password-message', 'Updating password…', false);
  try {
    const result = await apiRequest(`/api/v1/admin/users/${encodeURIComponent(form.elements.target_id.value)}/password`, {
      method: 'PUT',
      body: JSON.stringify({
        new_password: form.elements.new_password.value,
        revoke_sessions: form.elements.revoke_sessions.checked,
      }),
    });
    form.reset();
    document.getElementById('account-password-dialog').close();
    setMessage(
      'dashboard-message',
      `Password changed for ${result.name} (${result.login_id}).${result.sessions_revoked ? ' Their active sessions were revoked.' : ''}`,
      false,
    );
    await loadDashboard();
  } catch (error) {
    setMessage('account-password-message', error.message);
  } finally { button.disabled = false; }
});

document.getElementById('assignment-form').addEventListener('submit', async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('[type="submit"]');
  button.disabled = true;
  try {
    await apiRequest(`/api/v1/admin/events/${encodeURIComponent(selectedEventSlug)}/assignments`, {
      method: 'POST',
      body: JSON.stringify({ user_id: Number(form.elements.user_id.value) })
    });
    await loadDashboard();
    setMessage('dashboard-message', 'Executive Member assigned to the event.', false);
  } catch (error) { setMessage('dashboard-message', error.message); }
  finally { button.disabled = false; }
});

document.getElementById('close-assignment-tools').addEventListener('click', async () => {
  activeView = 'events';
  await loadDashboard();
});

document.getElementById('task-form').addEventListener('submit', async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('[type="submit"]');
  button.disabled = true;
  const dueAt = form.elements.due_at.value;
  try {
    await apiRequest(`/api/v1/admin/events/${encodeURIComponent(selectedEventSlug)}/tasks`, {
      method: 'POST',
      body: JSON.stringify({
        assignee_id: Number(form.elements.assignee_id.value),
        title: form.elements.title.value,
        description: form.elements.description.value || null,
        due_at: dueAt ? new Date(dueAt).toISOString() : null
      })
    });
    form.reset();
    await loadDashboard();
    setMessage('dashboard-message', 'Task added to the event.', false);
  } catch (error) { setMessage('dashboard-message', error.message); }
  finally { button.disabled = false; }
});

document.getElementById('close-task-tools').addEventListener('click', async () => {
  activeView = 'events';
  await loadDashboard();
});

document.getElementById('new-member-button').addEventListener('click', () => {
  const form = document.getElementById('member-form');
  form.reset();
  form.elements.slug.value = '';
  form.elements.bs_year.value = selectedMemberYear || memberActiveYear;
  delete form.dataset.originalBsYear;
  form.elements.social_links.value = '{}';
  form.elements.is_active.checked = true;
  form.classList.remove('hidden');
  form.elements.full_name.focus();
});

document.getElementById('cancel-member-button').addEventListener('click', () => {
  document.getElementById('member-form').classList.add('hidden');
});

document.getElementById('member-form').addEventListener('submit', async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('[type="submit"]');
  const slug = form.elements.slug.value;
  const originalBsYear = Number(form.dataset.originalBsYear || form.elements.bs_year.value);
  const payload = Object.fromEntries(new FormData(form).entries());
  payload.email = payload.email || null;
  payload.phone = payload.phone || null;
  payload.photo_url = payload.photo_url || null;
  payload.biography = payload.biography || null;
  payload.academic_program = payload.academic_program || null;
  payload.semester = payload.semester || null;
  try { payload.social_links = JSON.parse(payload.social_links || '{}'); }
  catch (_) {
    setMessage('dashboard-message', 'Social links must be a valid JSON object.');
    return;
  }
  if (!payload.social_links || Array.isArray(payload.social_links) || typeof payload.social_links !== 'object') {
    setMessage('dashboard-message', 'Social links must be a JSON object of labels and URLs.');
    return;
  }
  payload.public_contact = form.elements.public_contact.checked;
  payload.is_active = form.elements.is_active.checked;
  payload.bs_year = Number(payload.bs_year);
  payload.sort_order = 0;
  delete payload.slug;
  const movingYear = Boolean(slug && originalBsYear !== payload.bs_year);
  if (movingYear && !window.confirm(`Move ${form.elements.full_name.value} from BS ${originalBsYear} to BS ${payload.bs_year}? The record will be removed from BS ${originalBsYear}. Use Copy instead to keep a record in both years.`)) return;
  button.disabled = true;
  try {
    await apiRequest(slug ? `/api/v1/admin/members/${encodeURIComponent(slug)}` : '/api/v1/admin/members', {
      method: slug ? 'PUT' : 'POST', body: JSON.stringify(payload)
    });
    if (movingYear) selectedMemberYear = payload.bs_year;
    form.reset();
    form.classList.add('hidden');
    delete form.dataset.originalBsYear;
    await loadDashboard();
    setMessage(
      'dashboard-message',
      movingYear ? `Member moved from BS ${originalBsYear} to BS ${payload.bs_year}.` : (slug ? 'Member updated.' : 'Member added.'),
      false
    );
  } catch (error) { setMessage('dashboard-message', error.message); }
  finally { button.disabled = false; }
});

document.getElementById('new-event-button').addEventListener('click', () => {
  const form = document.getElementById('event-form');
  form.reset();
  form.elements.slug.value = '';
  delete form.dataset.galleryEventTitle;
  delete form.dataset.galleryPublished;
  document.getElementById('event-gallery-tools').classList.add('hidden');
  document.getElementById('event-gallery-message').textContent = '';
  form.elements.status.value = 'draft';
  form.classList.remove('hidden');
  form.elements.title.focus();
});

document.getElementById('cancel-event-button').addEventListener('click', () => {
  document.getElementById('event-form').classList.add('hidden');
});

document.getElementById('event-form').addEventListener('submit', async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('[type="submit"]');
  const slug = form.elements.slug.value;
  const payload = Object.fromEntries(new FormData(form).entries());
  payload.starts_at = new Date(payload.starts_at).toISOString();
  payload.ends_at = payload.ends_at ? new Date(payload.ends_at).toISOString() : null;
  payload.scheduled_at = payload.scheduled_at ? new Date(payload.scheduled_at).toISOString() : null;
  payload.event_category = (payload.event_category || 'General').trim();
  payload.time_label = payload.time_label || null;
  payload.image_url = payload.image_url || null;
  payload.capacity = payload.capacity ? Number(payload.capacity) : null;
  payload.registration_open = form.elements.registration_open.checked;
  delete payload.slug;
  button.disabled = true;
  try {
    const saved = await apiRequest(slug ? `/api/v1/admin/events/${encodeURIComponent(slug)}` : '/api/v1/admin/events', {
      method: slug ? 'PUT' : 'POST', body: JSON.stringify(payload)
    });
    form.reset();
    form.classList.add('hidden');
    setMessage(
      'dashboard-message',
      saved.approval_status === 'pending' ? 'Event submitted for BOD review; it will remain unpublished until approved.' : (slug ? 'Event updated.' : 'Event created.'),
      false
    );
    await loadDashboard();
  } catch (error) { setMessage('dashboard-message', error.message); }
  finally { button.disabled = false; }
});

document.getElementById('upload-event-gallery-images').addEventListener('click', async event => {
  const form = document.getElementById('event-form');
  const input = form.elements.event_gallery_images;
  const files = [...input.files];
  const eventSlug = form.elements.slug.value;
  const button = event.currentTarget;
  if (!eventSlug) {
    setMessage('event-gallery-message', 'Save the event before uploading its gallery media.');
    return;
  }
  if (!files.length) {
    setMessage('event-gallery-message', 'Choose at least one photo or video to upload.');
    return;
  }
  const invalidFile = files.find(file => !isSupportedGalleryFile(file, 'photo') && !isSupportedGalleryFile(file, 'video'));
  if (invalidFile) {
    setMessage('event-gallery-message', `${invalidFile.name} is not a supported JPEG, PNG, WebP, MP4, WebM, or Ogg file.`);
    return;
  }

  button.disabled = true;
  input.disabled = true;
  const progress = document.getElementById('event-gallery-progress');
  progress.hidden = false;
  progress.value = 0;
  let uploaded = 0;
  const failures = [];
  try {
    for (const [index, file] of files.entries()) {
      const fileTitle = file.name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' ').trim();
      const title = `${form.dataset.galleryEventTitle || form.elements.title.value.trim()} - ${fileTitle}`.slice(0, 180);
      const query = new URLSearchParams({
        title,
        category: eventSlug,
        is_published: form.dataset.galleryPublished || String(form.elements.status.value === 'published'),
      });
      try {
        setMessage('event-gallery-message', `Uploading ${index + 1} of ${files.length}: ${file.name}`, false);
        await uploadGalleryFile(`/api/v1/admin/gallery/uploads?${query}`, file, 'POST', (loaded, total) => {
          progress.value = Math.round(((index + loaded / total) / files.length) * 100);
          setMessage('event-gallery-message', `Uploading ${index + 1} of ${files.length}: ${file.name} (${Math.round((loaded / total) * 100)}%)`, false);
        });
        uploaded += 1;
        progress.value = Math.round(((index + 1) / files.length) * 100);
      } catch (error) {
        failures.push(`${file.name}: ${error.message}`);
      }
    }
    input.value = '';
    if (failures.length) {
      setMessage(
        'event-gallery-message',
        `${uploaded} media item${uploaded === 1 ? '' : 's'} uploaded; ${failures.length} failed. ${failures[0]}`
      );
    } else {
      const visibilityMessage = form.dataset.galleryPublished === 'true'
        ? ' They are now visible in the public Event Gallery.'
        : ' They will remain unpublished until approved and published.';
      setMessage('event-gallery-message', `${uploaded} event media item${uploaded === 1 ? '' : 's'} uploaded.${visibilityMessage}`, false);
    }
    const uploadMessage = document.getElementById('event-gallery-message').textContent;
    const uploadHadFailures = failures.length > 0;
    await loadEventGalleryPhotos(eventSlug);
    setMessage('event-gallery-message', uploadMessage, uploadHadFailures);
  } finally {
    button.disabled = false;
    input.disabled = false;
  }
});

document.getElementById('event-gallery-load-more').addEventListener('click', async () => {
  const eventSlug = document.getElementById('event-form').elements.slug.value;
  if (eventSlug) await loadEventGalleryPhotos(eventSlug, true);
});

document.getElementById('new-gallery-button').addEventListener('click', () => {
  const form = document.getElementById('gallery-form');
  form.reset();
  form.elements.slug.value = '';
  document.getElementById('gallery-image-upload-wrapper').classList.remove('hidden');
  document.getElementById('gallery-upload-progress').hidden = true;
  document.getElementById('gallery-upload-status').textContent = '';
  form.classList.remove('hidden');
  form.elements.title.focus();
});

document.getElementById('cancel-gallery-button').addEventListener('click', () => {
  document.getElementById('gallery-form').classList.add('hidden');
});

document.getElementById('gallery-form').addEventListener('submit', async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('[type="submit"]');
  const slug = form.elements.slug.value;
  const files = [...form.elements.media_files.files];
  const payload = Object.fromEntries(new FormData(form).entries());
  payload.description = payload.description || null;
  payload.thumbnail_url = payload.thumbnail_url || null;
  payload.category = payload.category || null;
  payload.is_featured = form.elements.is_featured.checked;
  payload.is_published = form.elements.is_published.checked;
  delete payload.slug;
  delete payload.media_files;
  if (slug && files.length > 1) {
    setMessage('dashboard-message', 'Choose one replacement file when editing an existing gallery item.');
    return;
  }
  const invalidFile = files.find(file => !isSupportedGalleryFile(file, 'photo') && !isSupportedGalleryFile(file, 'video'));
  if (invalidFile) {
    setMessage('dashboard-message', `${invalidFile.name} is not a supported JPEG, PNG, WebP, MP4, WebM, or Ogg file.`);
    return;
  }
  if (!files.length && !payload.media_url) {
    setMessage('dashboard-message', 'Provide a media URL or select a file to upload.');
    return;
  }
  button.disabled = true;
  try {
    if (files.length) {
      const progress = document.getElementById('gallery-upload-progress');
      const status = document.getElementById('gallery-upload-status');
      const failures = [];
      let uploaded = 0;
      progress.hidden = false;
      progress.value = 0;
      for (const [index, file] of files.entries()) {
        const title = files.length > 1
          ? `${payload.title} - ${file.name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' ').trim()}`.slice(0, 180)
          : payload.title;
        const query = new URLSearchParams({
          title,
          is_featured: String(payload.is_featured),
          is_published: String(payload.is_published)
        });
        if (payload.description) query.set('description', payload.description);
        if (payload.category) query.set('category', payload.category);
        const uploadPath = `/api/v1/admin/gallery${slug ? `/${encodeURIComponent(slug)}/media` : '/uploads'}?${query}`;
        status.textContent = `Uploading ${index + 1} of ${files.length}: ${file.name}`;
        try {
          await uploadGalleryFile(uploadPath, file, slug ? 'PUT' : 'POST', (loaded, total) => {
            progress.value = Math.round(((index + loaded / total) / files.length) * 100);
            status.textContent = `Uploading ${index + 1} of ${files.length}: ${file.name} (${Math.round((loaded / total) * 100)}%)`;
          });
          uploaded += 1;
          progress.value = Math.round(((index + 1) / files.length) * 100);
        } catch (error) {
          failures.push(`${file.name}: ${error.message}`);
        }
      }
      if (failures.length) {
        form.elements.media_files.value = '';
        status.textContent = `${uploaded} uploaded; ${failures.length} failed. Select only failed files to retry. ${failures[0]}`;
        if (uploaded) await loadDashboard();
        return;
      }
      setMessage('dashboard-message', `${uploaded} gallery media item${uploaded === 1 ? '' : 's'} uploaded.`, false);
    } else {
      await apiRequest(slug ? `/api/v1/admin/gallery/${encodeURIComponent(slug)}` : '/api/v1/admin/gallery', {
        method: slug ? 'PUT' : 'POST', body: JSON.stringify(payload)
      });
    }
    form.reset();
    form.classList.add('hidden');
    document.getElementById('gallery-upload-progress').hidden = true;
    document.getElementById('gallery-upload-status').textContent = '';
    if (!files.length) setMessage('dashboard-message', slug ? 'Gallery item updated.' : 'Gallery item created.', false);
    await loadDashboard();
  } catch (error) { setMessage('dashboard-message', error.message); }
  finally { button.disabled = false; }
});

document.getElementById('gallery-category-form').addEventListener('submit', async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const name = form.elements.name.value.trim();
  try {
    await apiRequest('/api/v1/admin/gallery/categories', { method: 'POST', body: JSON.stringify({ name }) });
    form.reset();
    setMessage('dashboard-message', 'Gallery category created.', false);
    await loadDashboard();
  } catch (error) { setMessage('dashboard-message', error.message); }
});

document.getElementById('new-announcement-button').addEventListener('click', () => {
  const form = document.getElementById('announcement-form');
  form.reset();
  form.elements.slug.value = '';
  form.elements.category.value = 'News';
  form.elements.status.value = 'draft';
  form.classList.remove('hidden');
  form.elements.title.focus();
});

document.getElementById('cancel-announcement-button').addEventListener('click', () => {
  document.getElementById('announcement-form').classList.add('hidden');
});

document.getElementById('announcement-form').addEventListener('submit', async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('[type="submit"]');
  const slug = form.elements.slug.value;
  const payload = Object.fromEntries(new FormData(form).entries());
  payload.summary = payload.summary || null;
  payload.cover_image_url = payload.cover_image_url || null;
  payload.scheduled_at = payload.scheduled_at ? new Date(payload.scheduled_at).toISOString() : null;
  payload.is_featured = form.elements.is_featured.checked;
  delete payload.slug;
  button.disabled = true;
  try {
    const saved = await apiRequest(slug ? `/api/v1/admin/announcements/${encodeURIComponent(slug)}` : '/api/v1/admin/announcements', {
      method: slug ? 'PUT' : 'POST', body: JSON.stringify(payload)
    });
    form.reset();
    form.classList.add('hidden');
    setMessage(
      'dashboard-message',
      saved.approval_status === 'pending' ? 'Announcement submitted for BOD review; it will remain unpublished until approved.' : (slug ? 'Announcement updated.' : 'Announcement created.'),
      false
    );
    await loadDashboard();
  } catch (error) { setMessage('dashboard-message', error.message); }
  finally { button.disabled = false; }
});

document.getElementById('new-site-content-button').addEventListener('click', () => {
  const form = document.getElementById('site-content-form');
  form.reset();
  form.elements.slug.value = '';
  form.elements.section.value = 'home';
  form.elements.content_type.value = 'section';
  form.elements.sort_order.value = '0';
  form.classList.remove('hidden');
  form.elements.title.focus();
});

document.getElementById('site-content-type').addEventListener('change', event => {
  if (event.currentTarget.value === 'hero') document.getElementById('site-content-section').value = 'home';
});

document.getElementById('site-content-section').addEventListener('change', event => {
  if (event.currentTarget.value !== 'home' && document.getElementById('site-content-type').value === 'hero') {
    document.getElementById('site-content-type').value = 'section';
  }
});

document.getElementById('cancel-site-content-button').addEventListener('click', () => {
  document.getElementById('site-content-form').classList.add('hidden');
});

document.getElementById('filter-site-content-button').addEventListener('click', reloadFilteredList);

document.getElementById('site-content-form').addEventListener('submit', async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('[type="submit"]');
  const slug = form.elements.slug.value;
  const payload = Object.fromEntries(new FormData(form).entries());
  payload.image_url = payload.image_url || null;
  payload.sort_order = Number(payload.sort_order || 0);
  payload.is_published = form.elements.is_published.checked;
  delete payload.slug;
  button.disabled = true;
  try {
    await apiRequest(slug ? `/api/v1/admin/site-content/${encodeURIComponent(slug)}` : '/api/v1/admin/site-content', {
      method: slug ? 'PUT' : 'POST', body: JSON.stringify(payload)
    });
    form.reset();
    form.classList.add('hidden');
    setMessage('dashboard-message', slug ? 'Website content updated.' : 'Website content created.', false);
    await loadDashboard();
  } catch (error) { setMessage('dashboard-message', error.message); }
  finally { button.disabled = false; }
});

document.getElementById('refresh-button').addEventListener('click', async () => {
  try { await loadDashboard(); setMessage('dashboard-message', 'Records refreshed.', false); }
  catch (error) { setMessage('dashboard-message', error.message); }
});

document.getElementById('recycle-bin-empty').addEventListener('click', async event => {
  const button = event.currentTarget;
  if (!recycleBinTotal) return;
  const itemCount = recycleBinTotal;
  if (!window.confirm(`Permanently delete all ${itemCount} items in the recycle bin? This cannot be undone.`)) return;
  button.disabled = true;
  try {
    const result = await apiRequest('/api/v1/admin/recycle-bin', { method: 'DELETE' });
    await loadDashboard();
    const deletedCount = result.deleted_count;
    setMessage('dashboard-message', `Recycle bin emptied; ${deletedCount} item${deletedCount === 1 ? '' : 's'} permanently deleted.`, false);
  } catch (error) {
    setMessage('dashboard-message', error.message);
  } finally {
    button.disabled = false;
  }
});

document.getElementById('clear-audit-log').addEventListener('click', async event => {
  const button = event.currentTarget;
  if (!auditDeletableTotal || !hasPermission('accounts:manage')) return;
  if (!window.confirm('Permanently delete all eligible audit records, not just the current filtered results? This cannot be undone. A protected cleanup entry will remain in the audit log.')) return;
  button.disabled = true;
  try {
    const result = await apiRequest('/api/v1/admin/audit', { method: 'DELETE' });
    await loadDashboard();
    const deletedCount = result.deleted_count;
    setMessage('dashboard-message', `${deletedCount} audit record${deletedCount === 1 ? '' : 's'} permanently deleted; the cleanup was recorded.`, false);
  } catch (error) {
    setMessage('dashboard-message', error.message);
  } finally {
    button.disabled = false;
  }
});

document.querySelectorAll('[data-report-format]').forEach(button => {
  button.addEventListener('click', () => downloadReport(button.dataset.reportFormat));
});

async function invalidateExistingSession() {
  try {
    const sessionCsrf = await apiRequest('/api/v1/auth/csrf');
    csrfToken = sessionCsrf.csrf_token;
    await apiRequest('/api/v1/auth/logout', { method: 'POST' });
  } catch (_) {
    // No active session is expected when the dashboard first opens.
  }
  csrfToken = '';
}

window.addEventListener('pagehide', () => {
  if (!csrfToken) return;
  const token = csrfToken;
  csrfToken = '';
  fetch('/api/v1/auth/logout', {
    method: 'POST',
    credentials: 'same-origin',
    keepalive: true,
    headers: { 'X-CSRF-Token': token }
  }).catch(() => {});
});

window.addEventListener('pageshow', event => {
  if (!event.persisted) return;
  showLogin();
  invalidateExistingSession();
});

(async () => {
  const resetToken = new URLSearchParams(window.location.hash.slice(1)).get('reset_token');
  if (resetToken) window.history.replaceState(null, document.title, window.location.pathname);
  await invalidateExistingSession();
  if (resetToken) showPasswordReset(resetToken);
  else showLogin();
})();
