import { expect, test, type Page } from '@playwright/test';
import { readFile } from 'node:fs/promises';

async function mountAdmin(page: Page, routeApi: (path: string, method: string, body: unknown) => unknown) {
  const adminHtml = await readFile(new URL('../../admin/index.html', import.meta.url), 'utf8');
  const adminScript = await readFile(new URL('../../admin/admin.js', import.meta.url), 'utf8');
  await page.route('**/admin/', route => route.fulfill({ contentType: 'text/html', body: adminHtml }));
  await page.route('**/admin/admin.js', route => route.fulfill({ contentType: 'text/javascript', body: adminScript }));
  await page.route('**/admin/admin-analytics.js', route => route.fulfill({ contentType: 'text/javascript', body: '' }));
  await page.route('**/api/v1/**', async route => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const data = routeApi(path, request.method(), request.postDataJSON?.() ?? {});
    const isPageResult = Boolean(data && typeof data === 'object' && 'data' in data && 'pagination' in data);
    const pagination = Array.isArray(data) && path.startsWith('/api/v1/admin/')
      ? { total: data.length, offset: 0, limit: 100 }
      : undefined;
    const responseBody = isPageResult ? data : { data, ...(pagination ? { pagination } : {}) };
    await route.fulfill({
      contentType: 'application/json',
      body: JSON.stringify(responseBody),
    });
  });
}

const emptyPage = { data: [], pagination: { total: 0, offset: 0, limit: 100 } };
const dashboard = {
  total_members: 0, active_members: 0, pending_applications: 0, total_events: 0,
  upcoming_events: 0, event_registrations: 0, unread_messages: 0,
  monthly_activity: [], recent_activity: [],
};

test('super administrator provisions an admin with a permanent password', async ({ page }) => {
  let created: Record<string, unknown> | null = null;
  let auditRequested = false;
  const users: Array<Record<string, unknown>> = [];
  await mountAdmin(page, (path, method, body) => {
    if (path === '/api/v1/auth/csrf') return { csrf_token: 'csrf-token' };
    if (path === '/api/v1/auth/login') {
      const login = body as { login_id: string; password: string };
      if (login.login_id === 'newadmin2026') {
        return { user: { id: 2, name: 'New Admin', login_id: login.login_id, email: null, role: 'administrator', permissions: ['dashboard:view', 'applications:manage', 'contacts:manage', 'members:manage', 'events:manage', 'events:read', 'gallery:manage', 'announcements:manage', 'site_content:manage', 'reports:export', 'reports:generate'] }, csrf_token: 'csrf-token' };
      }
      return { user: { id: 1, name: 'Super Admin', login_id: 'super2026', email: null, role: 'super_administrator', permissions: ['dashboard:view', 'applications:manage', 'contacts:manage', 'members:manage', 'events:manage', 'events:read', 'gallery:manage', 'announcements:manage', 'site_content:manage', 'reports:export', 'reports:generate', 'accounts:manage', 'roles:manage', 'audit:read', 'settings:manage'] }, csrf_token: 'csrf-token' };
    }
    if (path === '/api/v1/admin/roles') return { roles: [], permissions: [] };
    if (path === '/api/v1/auth/logout') return { status: 'logged_out' };
    if (path === '/api/v1/admin/dashboard') return dashboard;
    if (path === '/api/v1/admin/audit') { auditRequested = true; return emptyPage; }
    if (path === '/api/v1/admin/users' && method === 'POST') {
      created = body as Record<string, unknown>;
      const account = { id: 2, name: created.name, login_id: created.login_id, role: created.role, is_active: true, must_change_password: false };
      users.push(account);
      return account;
    }
    if (path === '/api/v1/admin/users') return { data: users, pagination: { total: users.length, offset: 0, limit: 100 } };
    if (path.startsWith('/api/v1/admin/')) return emptyPage;
    return {};
  });

  await page.goto('/admin/');
  await page.getByLabel('User ID', { exact: true }).fill('super2026');
  await page.getByLabel('Password', { exact: true }).fill('temporary-test-password');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.getByRole('button', { name: 'User management' }).click();
  await page.getByRole('button', { name: 'Create user account' }).click();
  await page.getByLabel('Name', { exact: true }).fill('New Admin');
  await page.getByLabel('Custom User ID').fill('newadmin2026');
  await page.getByLabel('Role', { exact: true }).selectOption('administrator');
  await page.getByLabel('Permanent password', { exact: true }).fill('Issued-Permanent-Password-2026!');
  await page.getByRole('button', { name: 'Create user account', exact: true }).last().click();
  await expect.poll(() => created).toMatchObject({
    name: 'New Admin', login_id: 'newadmin2026', role: 'administrator', permanent_password: 'Issued-Permanent-Password-2026!',
  });

  await page.getByRole('button', { name: 'Logout' }).click();
  await page.getByLabel('User ID', { exact: true }).fill('newadmin2026');
  await page.getByLabel('Password', { exact: true }).fill('Issued-Permanent-Password-2026!');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page.locator('#dashboard')).toBeVisible();
  await page.getByRole('button', { name: 'Logout' }).click();
  await page.getByLabel('User ID', { exact: true }).fill('super2026');
  await page.getByLabel('Password', { exact: true }).fill('temporary-test-password');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.getByRole('button', { name: 'Audit log' }).click();
  await expect.poll(() => auditRequested).toBe(true);
});

test('Super Administrator creates, edits, and deletes a custom role in the permission editor', async ({ page }) => {
  let role = { id: 31, name: 'custom_directory_reader', label: 'Directory Reader', is_system: false, permissions: ['members:read'], user_count: 0 };
  const assignedRole = { id: 32, name: 'custom_assigned_editor', label: 'Assigned Editor', is_system: false, permissions: ['members:read'], user_count: 2 };
  let createdPayload: Record<string, unknown> | null = null;
  let updatedPayload: Record<string, unknown> | null = null;
  let deleted = false;
  const catalog = [
    { name: 'members:read', description: 'Read members', assignable_to_custom_role: true },
    { name: 'members:manage', description: 'Manage members', assignable_to_custom_role: true },
    { name: 'accounts:manage', description: 'Manage accounts', assignable_to_custom_role: false },
  ];
  await mountAdmin(page, (path, method, body) => {
    if (path === '/api/v1/auth/csrf') return { csrf_token: 'csrf-token' };
    if (path === '/api/v1/auth/login') return {
      user: { id: 1, name: 'Super Admin', login_id: 'super2026', email: null, role: 'super_administrator', permissions: ['dashboard:view', 'applications:manage', 'accounts:manage', 'roles:manage'] },
      csrf_token: 'csrf-token',
    };
    if (path === '/api/v1/admin/dashboard') return dashboard;
    if (path === '/api/v1/admin/roles' && method === 'GET') return { roles: [role, assignedRole], permissions: catalog };
    if (path === '/api/v1/admin/roles' && method === 'POST') {
      createdPayload = body as Record<string, unknown>;
      role = { ...role, label: String(createdPayload.label), permissions: createdPayload.permissions as string[] };
      return role;
    }
    if (path === `/api/v1/admin/roles/${role.id}` && method === 'PUT') {
      updatedPayload = body as Record<string, unknown>;
      role = { ...role, label: String(updatedPayload.label), permissions: updatedPayload.permissions as string[] };
      return role;
    }
    if (path === `/api/v1/admin/roles/${role.id}` && method === 'DELETE') { deleted = true; return { deleted: true }; }
    if (path.startsWith('/api/v1/admin/')) return emptyPage;
    return {};
  });

  await page.goto('/admin/');
  await page.getByLabel('User ID', { exact: true }).fill('super2026');
  await page.getByLabel('Password', { exact: true }).fill('temporary-test-password');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.getByRole('button', { name: 'Roles & permissions' }).click();
  const assignedRoleDelete = page.getByRole('button', { name: 'Delete custom role Assigned Editor permanently' });
  await expect(assignedRoleDelete).toBeDisabled();
  await expect(page.getByText('Reassign users before deletion')).toBeVisible();
  await page.getByRole('button', { name: 'Create custom role' }).click();
  await page.getByLabel('Role name').fill('Directory Reader');
  await page.locator('#role-permission-members-read').check();
  await page.getByRole('button', { name: 'Create role' }).click();
  await expect.poll(() => createdPayload).toEqual({ label: 'Directory Reader', permissions: ['members:read'] });
  await page.locator('#role-records tr').filter({ hasText: 'Directory Reader' }).getByRole('button', { name: 'Edit grants' }).click();
  await page.getByLabel('Role name').fill('Directory Editor');
  await page.locator('#role-permission-members-read').uncheck();
  await page.locator('#role-permission-members-manage').check();
  await page.getByRole('button', { name: 'Save role' }).click();
  await expect.poll(() => updatedPayload).toEqual({ label: 'Directory Editor', permissions: ['members:manage'] });
  await page.getByRole('button', { name: 'User management' }).click();
  await page.getByRole('button', { name: 'Create user account' }).click();
  await expect(page.locator('#user-role option')).toHaveText(['Admin', 'BOD Member', 'Member']);
  await page.getByRole('button', { name: 'Cancel' }).click();
  await page.getByRole('button', { name: 'Roles & permissions' }).click();
  page.on('dialog', dialog => dialog.accept());
  await page.getByRole('button', { name: 'Delete custom role Directory Editor permanently' }).click();
  await expect.poll(() => deleted).toBe(true);
});

test('Super Administrator can delete an unused legacy permission but not an assigned one', async ({ page }) => {
  const permissions = [
    { id: 71, name: 'legacy:unused', description: 'Unused legacy grant', role_count: 0 },
    { id: 72, name: 'legacy:assigned', description: 'Assigned legacy grant', role_count: 1 },
  ];
  let deletedPermission = false;
  await mountAdmin(page, (path, method) => {
    if (path === '/api/v1/auth/csrf') return { csrf_token: 'csrf-token' };
    if (path === '/api/v1/auth/login') return {
      user: { id: 1, email: 'super@example.edu', role: 'super_administrator', permissions: ['dashboard:view', 'accounts:manage', 'roles:manage'], must_change_password: false },
      csrf_token: 'csrf-token',
    };
    if (path === '/api/v1/admin/dashboard') return dashboard;
    if (path === '/api/v1/admin/roles' && method === 'GET') return { roles: [], permissions: [], managed_permissions: permissions };
    if (path === '/api/v1/admin/permissions/71' && method === 'DELETE') {
      deletedPermission = true;
      permissions.splice(0, 1);
      return { id: 71, name: 'legacy:unused', deleted: true };
    }
    if (path.startsWith('/api/v1/admin/')) return emptyPage;
    return {};
  });

  await page.goto('/admin/');
  await page.getByLabel('User ID', { exact: true }).fill('super2026');
  await page.getByLabel('Password', { exact: true }).fill('test-password');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.getByRole('button', { name: 'Roles & permissions' }).click();

  const assignedDelete = page.getByRole('button', { name: 'Delete permission legacy:assigned' });
  await expect(assignedDelete).toBeDisabled();
  const unusedDelete = page.getByRole('button', { name: 'Delete permission legacy:unused' });
  page.once('dialog', dialog => {
    expect(dialog.message()).toContain('Permanently delete unused permission');
    return dialog.accept();
  });
  await unusedDelete.click();
  await expect.poll(() => deletedPermission).toBe(true);
  await expect(page.locator('#managed-permission-records')).not.toContainText('legacy:unused');
  await expect(page.locator('#managed-permission-records')).toContainText('legacy:assigned');
});

test('Super Administrator can delete and clear audit records while cleanup entries remain protected', async ({ page }) => {
  const protectedActions = new Set(['delete_audit_record', 'clear_audit_log']);
  let auditEntries = [
    { id: 41, actor: 'super@example.edu', action: 'login', entity_type: 'user', entity_reference: '41', created_at: new Date().toISOString(), metadata: {} },
    { id: 42, actor: 'super@example.edu', action: 'update_member', entity_type: 'member', entity_reference: '42', created_at: new Date().toISOString(), metadata: {} },
  ];
  let nextAuditId = 50;
  let clearedCount = 0;
  await mountAdmin(page, (path, method) => {
    if (path === '/api/v1/auth/csrf') return { csrf_token: 'csrf-token' };
    if (path === '/api/v1/auth/login') return {
      user: { id: 1, email: 'super@example.edu', role: 'super_administrator', permissions: ['dashboard:view', 'accounts:manage', 'roles:manage', 'audit:read'], must_change_password: false },
      csrf_token: 'csrf-token',
    };
    if (path === '/api/v1/admin/dashboard') return dashboard;
    if (path === '/api/v1/admin/audit' && method === 'GET') {
      const deletableTotal = auditEntries.filter(entry => !protectedActions.has(entry.action)).length;
      const data = auditEntries.map(entry => ({ ...entry, can_delete: !protectedActions.has(entry.action) }));
      return { data, pagination: { total: auditEntries.length, deletable_total: deletableTotal, offset: 0, limit: 50 } };
    }
    if (path.startsWith('/api/v1/admin/audit/') && method === 'DELETE') {
      const id = Number(path.split('/').at(-1));
      auditEntries = auditEntries.filter(entry => entry.id !== id);
      auditEntries.push({ id: nextAuditId++, actor: 'super@example.edu', action: 'delete_audit_record', entity_type: 'audit', entity_reference: String(id), created_at: new Date().toISOString(), metadata: {} });
      return { id, deleted: true };
    }
    if (path === '/api/v1/admin/audit' && method === 'DELETE') {
      const eligible = auditEntries.filter(entry => !protectedActions.has(entry.action));
      clearedCount = eligible.length;
      auditEntries = auditEntries.filter(entry => protectedActions.has(entry.action));
      auditEntries.push({ id: nextAuditId++, actor: 'super@example.edu', action: 'clear_audit_log', entity_type: 'audit_log', entity_reference: 'all', created_at: new Date().toISOString(), metadata: { deleted_count: clearedCount } });
      return { deleted_count: clearedCount };
    }
    if (path.startsWith('/api/v1/admin/')) return emptyPage;
    return {};
  });

  await page.goto('/admin/');
  await page.getByLabel('User ID', { exact: true }).fill('super2026');
  await page.getByLabel('Password', { exact: true }).fill('temporary-test-password');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.getByRole('button', { name: 'Audit log' }).click();
  await expect(page.locator('#records-body')).toContainText('update_member');

  page.once('dialog', dialog => {
    expect(dialog.message()).toContain('record of this deletion will remain');
    return dialog.accept();
  });
  await page.getByRole('button', { name: 'Delete audit entry 42' }).click();
  await expect(page.locator('#records-body')).not.toContainText('update_member');
  await expect(page.locator('#records-body')).toContainText('delete_audit_record');

  page.once('dialog', dialog => {
    expect(dialog.message()).toContain('all eligible audit records');
    expect(dialog.message()).toContain('cleanup entry will remain');
    return dialog.accept();
  });
  await page.getByRole('button', { name: 'Clear audit log' }).click();

  await expect.poll(() => clearedCount).toBe(1);
  await expect(page.locator('#records-body')).toContainText('clear_audit_log');
  await expect(page.locator('#records-body').getByRole('button', { name: /Delete audit entry/ })).toHaveCount(0);
  await expect(page.locator('#dashboard-message')).toContainText('1 audit record permanently deleted');
});

test('BOD navigation exposes review actions and never requests operational inbox or account APIs', async ({ page }) => {
  const requested: string[] = [];
  const pendingEvent = {
    slug: 'board-event', title: 'Board event', description: '', starts_at: '2099-07-21T09:00:00Z',
    location: 'Campus Hall', registration_open: false, registered_count: 0, status: 'draft', approval_status: 'pending',
  };
  let eventDecision: Record<string, unknown> | null = null;
  await mountAdmin(page, (path, method, body) => {
    requested.push(`${method} ${path}`);
    if (path === '/api/v1/auth/csrf') return { csrf_token: 'csrf-token' };
    if (path === '/api/v1/auth/login') return { user: { id: 4, email: 'board@example.edu', role: 'bod_member', permissions: ['members:read', 'events:read', 'announcements:read', 'reports:read', 'reports:export', 'events:approve', 'announcements:approve'], must_change_password: false }, csrf_token: 'csrf-token' };
    if (path === '/api/v1/admin/members') return emptyPage;
    if (path === '/api/v1/admin/events') return { data: [pendingEvent], pagination: { total: 1, offset: 0, limit: 100 } };
    if (path.endsWith('/approval') && method === 'POST') { eventDecision = body as Record<string, unknown>; pendingEvent.status = 'published'; pendingEvent.approval_status = 'approved'; return pendingEvent; }
    return emptyPage;
  });

  await page.goto('/admin/');
  await page.getByLabel('User ID', { exact: true }).fill('board2026');
  await page.getByLabel('Password', { exact: true }).fill('temporary-test-password');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page.getByRole('button', { name: 'Inbox' })).toBeHidden();
  await expect(page.locator('#new-member-button')).toBeHidden();
  await page.getByRole('button', { name: 'Events' }).click();
  await page.getByRole('button', { name: 'Approve' }).click();
  await expect.poll(() => eventDecision).toEqual({ decision: 'approved' });
  expect(requested.some(item => item.includes('/admin/applications'))).toBe(false);
  expect(requested.some(item => item.includes('/admin/messages'))).toBe(false);
  expect(requested.some(item => item.includes('/admin/users'))).toBe(false);
  expect(requested.some(item => item.includes('/admin/settings'))).toBe(false);
  expect(requested.some(item => item.includes('/admin/audit'))).toBe(false);
});

test('Executive workspace shows assigned event tools and omits attendee phone data', async ({ page }) => {
  let taskCreated: Record<string, unknown> | null = null;
  const event = {
    slug: 'assigned-event', title: 'Assigned event', description: '', starts_at: '2099-07-21T09:00:00Z',
    location: 'Campus Hall', registration_open: true, registered_count: 1, status: 'draft', approval_status: 'not_required',
  };
  await mountAdmin(page, (path, method, body) => {
    if (path === '/api/v1/auth/csrf') return { csrf_token: 'csrf-token' };
    if (path === '/api/v1/auth/login') return { user: { id: 7, email: 'lead@example.edu', role: 'executive_member', permissions: ['events:assigned_read', 'registrations:assigned_read', 'registrations:assigned_manage', 'tasks:assigned_manage', 'profile:manage'], must_change_password: false }, csrf_token: 'csrf-token' };
    if (path === '/api/v1/admin/events') return { data: [event], pagination: { total: 1, offset: 0, limit: 100 } };
    if (path.endsWith('/registrations')) return {
      data: [{ reference_id: 'EVT-LEAD-1', full_name: 'Guest Attendee', email: 'guest@example.edu', status: 'registered' }],
      pagination: { total: 1, offset: 0, limit: 100 },
    };
    if (path.endsWith('/tasks') && method === 'POST') { taskCreated = body as Record<string, unknown>; return { id: 11, ...taskCreated }; }
    if (path.endsWith('/tasks')) return { data: [] };
    if (path.endsWith('/tasks/11')) return { id: 11, status: 'completed' };
    return emptyPage;
  });

  await page.goto('/admin/');
  await page.getByLabel('User ID', { exact: true }).fill('lead2026');
  await page.getByLabel('Password', { exact: true }).fill('temporary-test-password');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.getByRole('button', { name: 'Registrations' }).click();
  await expect(page.locator('#records-body')).toContainText('Guest Attendee');
  await expect(page.locator('#records-head')).not.toContainText('Phone');
  await page.getByRole('button', { name: 'Events' }).click();
  await page.getByRole('button', { name: 'Tasks' }).click();
  await page.locator('#task-name').fill('Prepare agenda');
  await page.getByRole('button', { name: 'Add task' }).click();
  await expect.poll(() => taskCreated).toMatchObject({ assignee_id: 7, title: 'Prepare agenda' });
});

test('public member signup and password changes are disabled while profile editing remains available', async ({ page }) => {
  let profilePayload: Record<string, unknown> | null = null;
  let registrationRequested = false;
  await page.route('**/api/v1/**', async route => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    let data: unknown = {};
    let status = 200;
    if (path === '/api/v1/site-settings') data = {
      site_name: 'CCRC EBS', site_tagline: 'Learn together.', contact_email: null, contact_phone: null, contact_address: null,
    };
    else if (path === '/api/v1/site-content') data = [];
    else if (path === '/api/v1/auth/me') {
      status = 401;
      data = { detail: 'Authentication required' };
    } else if (path === '/api/v1/auth/register') {
      registrationRequested = true;
      status = 403;
      data = { detail: 'Member accounts are created by a Super Administrator' };
    } else if (path === '/api/v1/auth/login') {
      data = { user: { id: 8, name: 'Regular Member', login_id: 'member2026', email: null, role: 'member' }, csrf_token: 'member-csrf' };
    } else if (path === '/api/v1/auth/csrf') data = { csrf_token: 'member-csrf' };
    else if (path === '/api/v1/auth/profile' && request.method() === 'GET') {
      data = { display_name: 'Regular Member', phone: null, academic_program: 'Economics', semester: '1' };
    } else if (path === '/api/v1/auth/profile' && request.method() === 'PUT') {
      profilePayload = request.postDataJSON() as Record<string, unknown>;
      data = profilePayload;
    }
    await route.fulfill({ status, contentType: 'application/json', body: JSON.stringify({ data }) });
  });

  await page.goto('/member');
  await expect(page.getByRole('heading', { name: 'Member sign in' })).toBeVisible();
  await expect(page.getByRole('button', { name: /register/i })).toHaveCount(0);
  await expect(page.getByRole('button', { name: /forgot/i })).toHaveCount(0);
  await page.getByLabel('User ID', { exact: true }).fill('member2026');
  await page.getByLabel('Password', { exact: true }).fill('Member-Permanent-Password-2026!');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page.getByRole('heading', { name: 'Your member profile' })).toBeVisible();
  await expect(page.getByLabel('User ID', { exact: true }).last()).toHaveValue('member2026');
  await expect(page.getByRole('button', { name: /change password/i })).toHaveCount(0);
  await page.getByLabel('Display name').fill('Updated Member Name');
  await page.getByRole('button', { name: 'Save profile' }).click();
  await expect.poll(() => profilePayload).toMatchObject({ display_name: 'Updated Member Name', academic_program: 'Economics' });
  expect(registrationRequested).toBe(false);
});
