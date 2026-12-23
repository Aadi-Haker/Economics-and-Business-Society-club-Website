import { readFile } from 'node:fs/promises';
import { expect, test, type Page } from '@playwright/test';

type SupportTicketFixture = {
  reference_id: string;
  status: string;
  messages: Array<Record<string, unknown>>;
  [key: string]: unknown;
};

const siteSettings = {
  site_name: 'Economics And Business Society',
  site_tagline: 'Learn practical skills, share ideas and build confidence alongside your peers.',
  primary_color: '#10234e',
  accent_color: '#d5a53e',
  navigation_items: [
    { label: 'About', url: '/about', visible: true },
    { label: 'Committee', url: '/committee', visible: true },
    { label: 'Events', url: '/events', visible: true },
    { label: 'Gallery', url: '/gallery', visible: true },
    { label: 'News', url: '/news', visible: true },
    { label: 'Technology Hub', url: '/technology', visible: true },
    { label: 'Member sign in', url: '/member', visible: true },
    { label: 'Join us', url: '/join', visible: true },
  ],
  contact_email: 'ccrcebs25@gmail.com',
  contact_phone: '+977 984-9319082',
  contact_address: 'CCRC, Balkumari, Lalitpur, Nepal',
  logo_url: '/assets/logo.jpeg',
  footer_description: 'Official website of CCRC Economics And Business Society.',
  footer_copyright: '© {year} Economics And Business Society. All rights reserved.',
  footer_navigation_heading: 'Navigation', footer_contact_heading: 'Get in touch',
  footer_credit_text: 'Designed and developed by Aaditya Kumar Pandey', footer_credit_url: 'https://www.instagram.com/aadi_32121/',
  footer_links: [{ label: 'Home', url: '/', visible: true }],
  stored_keys: ['site_name'],
  facebook_url: 'https://www.facebook.com/share/195ZUF37Gx/', instagram_url: 'https://www.instagram.com/ccrc_ebs/',
  college_url: 'https://ccrc.edu.np/', college_logo_url: '/assets/CCRCLogo.webp'
};

async function openDashboard(
  page: Page,
  role: 'administrator' | 'super_administrator' = 'administrator',
  accounts: Array<Record<string, unknown>> = [],
  applications: Array<Record<string, unknown>> = [],
  recycleBin: Array<Record<string, unknown>> = [],
  galleryItems: Array<Record<string, unknown>> = [],
  announcements: Array<Record<string, unknown>> = [],
  loginRetryAfter?: number,
  supportTickets: SupportTicketFixture[] = [],
  platformView = false,
  platformBundleAvailable = true,
  dashboardAvailable = true,
  mfaEnrollment = false
) {
  const adminHtml = await readFile(new URL('../../admin/index.html', import.meta.url), 'utf8');
  const adminScript = await readFile(new URL('../../admin/admin.js', import.meta.url), 'utf8');
  const adminAnalyticsScript = await readFile(new URL('../dist/admin/admin-analytics.js', import.meta.url), 'utf8');
  const adminAnalyticsCss = await readFile(new URL('../dist/admin/admin-analytics.css', import.meta.url), 'utf8');
  const messages = [{
    reference_id: 'MSG-TEST-1', full_name: 'Visitor Example', email: 'visitor@example.edu', subject: 'Club question',
    message: 'Could you share more information?', status: 'unread', created_at: new Date().toISOString(), replies: [] as Array<Record<string, string>>
  }];
  const memberYears = [
    { bs_year: 2083, is_active: true, member_count: 0 },
    { bs_year: 2082, is_active: false, member_count: 1 },
  ];
  const members: Array<Record<string, unknown>> = [{
    slug: 'year-test-member-2082', bs_year: 2082, full_name: 'Year Test Member', position: 'President',
    is_active: true, public_contact: false, social_links: {},
  }];
  const homepageDraft = { sections: ['hero', 'intro', 'values', 'stats', 'events', 'news', 'patron', 'members', 'gallery', 'join', 'contact'].map((key, order) => ({
    key, visible: true, order, layout: 'standard', eyebrow: `${key} eyebrow`, title: `${key} heading`, body: `${key} copy`,
    image_url: key === 'hero' ? '/assets/group.jpeg' : null, image_alt: '',
    primary_cta_label: key === 'hero' ? 'Join today' : '', primary_cta_url: key === 'hero' ? '/join' : null,
    secondary_cta_label: '', secondary_cta_url: null,
    cards: key === 'values' ? [{ icon: 'A', title: 'Card title', body: 'Card body', image_url: '/media/community-service.webp', image_alt: 'Community service volunteers' }] : [],
  })) };
  let publishedHomepage: typeof homepageDraft | null = null;
  const auditEntries: Array<Record<string, unknown>> = [{
    id: 1, actor: 'admin@example.edu', action: 'create_account', entity_type: 'user',
    entity_reference: '42', created_at: new Date().toISOString(),
    metadata: { email: 'staff@example.edu', role: 'administrator' }, can_delete: true,
  }];

  await page.route('**/admin/', route => route.fulfill({ contentType: 'text/html', body: adminHtml }));
  await page.route('**/admin/admin.js', route => route.fulfill({ contentType: 'text/javascript', body: adminScript }));
  await page.route('**/admin/admin-analytics.js', route => platformBundleAvailable
    ? route.fulfill({ contentType: 'text/javascript', body: adminAnalyticsScript })
    : route.abort());
  await page.route('**/admin/admin-analytics.css', route => route.fulfill({ contentType: 'text/css', body: adminAnalyticsCss }));
  await page.route('**/api/v1/**', async route => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path === '/api/v1/admin/dashboard' && !dashboardAvailable) {
      await route.fulfill({ status: 503, contentType: 'application/json', body: JSON.stringify({ detail: 'Dashboard data is temporarily unavailable.' }) });
      return;
    }
    let data: unknown = [];
    let pagination: { total: number; offset: number; limit: number } | undefined;
    if (path === '/api/v1/auth/csrf') data = { csrf_token: 'test-csrf' };
    else if (path === '/api/v1/auth/login') {
      if (loginRetryAfter) {
        await route.fulfill({
          status: 429,
          headers: { 'Retry-After': String(loginRetryAfter) },
          contentType: 'application/json',
          body: JSON.stringify({ detail: 'Too many requests. Please try again later.' })
        });
        return;
      }
      if (mfaEnrollment) {
        data = {
          mfa_required: true,
          setup_required: true,
          challenge_token: 'test-mfa-challenge-token-that-is-long-enough-to-pass-validation',
          secret: 'JBSWY3DPEHPK3PXP',
          provisioning_uri: 'otpauth://totp/CCRC%20EBS%3Aadminaccount?secret=JBSWY3DPEHPK3PXP',
          qr_code_data_uri: 'data:image/png;base64,dGVzdA==',
        };
      } else {
      const permissions = role === 'super_administrator'
        ? ['dashboard:view', 'applications:manage', 'contacts:manage', 'members:manage', 'events:manage', 'events:read', 'gallery:manage', 'announcements:manage', 'site_content:manage', 'reports:export', 'reports:generate', 'accounts:manage', 'roles:manage', 'audit:read', 'settings:manage']
        : ['dashboard:view', 'applications:manage', 'contacts:manage', 'members:manage', 'events:manage', 'events:read', 'gallery:manage', 'announcements:manage', 'site_content:manage', 'reports:export', 'reports:generate', 'audit:read'];
      data = { csrf_token: 'test-csrf', user: { id: 1, name: 'Admin User', email: 'admin@example.edu', login_id: 'adminaccount', role, permissions } };
      }
    } else if (path === '/api/v1/auth/mfa/verify') {
      data = {
        csrf_token: 'test-csrf',
        user: { id: 1, name: 'Admin User', email: 'admin@example.edu', login_id: 'adminaccount', role, permissions: ['dashboard:view', 'applications:manage', 'contacts:manage', 'members:manage', 'events:manage', 'events:read', 'gallery:manage', 'announcements:manage', 'site_content:manage', 'reports:export', 'reports:generate', 'audit:read'] },
        recovery_codes: ['A1B2C3D4E5F60708', '1029384756ABCDEF'],
      };
    } else if (path === '/api/v1/admin/roles') {
      data = { roles: [
        { id: 1, name: 'super_administrator', label: 'Super Administrator', is_system: true, permissions: [], user_count: 1 },
        { id: 2, name: 'administrator', label: 'Administrator', is_system: true, permissions: [], user_count: 0 },
        { id: 3, name: 'bod_member', label: 'BOD Member', is_system: true, permissions: [], user_count: 0 },
        { id: 4, name: 'executive_member', label: 'Executive Member', is_system: true, permissions: [], user_count: 0 },
        { id: 5, name: 'member', label: 'Member', is_system: true, permissions: [], user_count: 0 },
      ], permissions: [] };
    } else if (path === '/api/v1/admin/users' && request.method() === 'POST') {
      const payload = request.postDataJSON() as { name: string; email?: string | null; login_id: string; role: string };
      const account = {
        ...payload, id: accounts.length + 42, is_active: true, must_change_password: false,
        deleted_at: null, created_at: new Date().toISOString()
      };
      accounts.push(account);
      data = { id: account.id, name: account.name, email: account.email, login_id: account.login_id, role: account.role, is_active: true, must_change_password: false };
    } else if (path.startsWith('/api/v1/admin/users/') && path.endsWith('/password') && request.method() === 'PUT') {
      const accountId = Number(path.split('/').at(-2));
      const account = accounts.find(item => item.id === accountId);
      data = { id: accountId, name: account?.name, login_id: account?.login_id, sessions_revoked: (request.postDataJSON() as { revoke_sessions: boolean }).revoke_sessions, revoked_session_count: 2 };
    } else if (path.startsWith('/api/v1/admin/users/') && path.endsWith('/mfa/reset') && request.method() === 'POST') {
      const accountId = Number(path.split('/').at(-3));
      const account = accounts.find(item => item.id === accountId);
      if (account) account.mfa_enabled = false;
      data = { user_id: accountId, mfa_reset: true, sessions_revoked: 2 };
    } else if (path === '/api/v1/admin/users' && request.method() === 'GET') {
      data = accounts;
      pagination = { total: accounts.length, offset: 0, limit: 100 };
    } else if (path.startsWith('/api/v1/admin/users/') && request.method() === 'DELETE') {
      const accountId = Number(path.split('/').at(-1));
      const index = accounts.findIndex(account => account.id === accountId);
      if (index >= 0) accounts.splice(index, 1);
      data = { id: accountId, deleted: true };
    } else if (path === '/api/v1/admin/applications' && request.method() === 'GET') {
      data = applications;
      pagination = { total: applications.length, offset: 0, limit: 100 };
    } else if (path.startsWith('/api/v1/admin/applications/') && request.method() === 'DELETE') {
      const applicationId = decodeURIComponent(path.split('/').at(-1) || '');
      const index = applications.findIndex(application => application.application_id === applicationId);
      if (index >= 0) applications.splice(index, 1);
      data = { application_id: applicationId, deleted: true };
    } else if (path.startsWith('/api/v1/admin/messages/') && request.method() === 'DELETE') {
      const referenceId = decodeURIComponent(path.split('/').at(-1) || '');
      const index = messages.findIndex(message => message.reference_id === referenceId);
      if (index >= 0) messages.splice(index, 1);
      data = { reference_id: referenceId, deleted: true };
    } else if (path === '/api/v1/admin/messages/MSG-TEST-1/replies' && request.method() === 'POST') {
      const { body } = request.postDataJSON() as { body: string };
      messages[0].status = 'replied';
      messages[0].replies.push({ body, responder: 'admin@example.edu', created_at: new Date().toISOString() });
      data = { reference_id: 'MSG-TEST-1', status: 'replied' };
    } else if (path === '/api/v1/admin/messages') {
      data = messages;
      pagination = { total: messages.length, offset: 0, limit: 100 };
    } else if (path === '/api/v1/support/tickets' && request.method() === 'GET') {
      const status = new URL(request.url()).searchParams.get('status');
      const matching = supportTickets.filter(ticket => !status || ticket.status === status);
      data = matching;
      pagination = { total: matching.length, offset: 0, limit: 100 };
    } else if (path.startsWith('/api/v1/support/tickets/') && path.endsWith('/messages') && request.method() === 'POST') {
      const reference = decodeURIComponent(path.split('/').at(-2) || '');
      const ticket = supportTickets.find(item => item.reference_id === reference);
      const payload = request.postDataJSON() as { body: string; internal: boolean };
      ticket?.messages.push({ id: (ticket.messages.length || 0) + 1, body: payload.body, internal: payload.internal, created_at: new Date().toISOString() });
      data = { reference_id: reference, reply_added: true };
    } else if (path.startsWith('/api/v1/support/tickets/') && request.method() === 'PATCH') {
      const reference = decodeURIComponent(path.split('/').at(-1) || '');
      const ticket = supportTickets.find(item => item.reference_id === reference);
      const payload = request.postDataJSON() as { status: string; priority: string; assigned_to?: number };
      if (ticket) Object.assign(ticket, payload);
      data = { reference_id: reference, status: ticket?.status };
    } else if (path.startsWith('/api/v1/support/tickets/') && request.method() === 'GET') {
      const reference = decodeURIComponent(path.split('/').at(-1) || '');
      data = supportTickets.find(item => item.reference_id === reference);
    } else if (path === '/api/v1/admin/gallery' && request.method() === 'GET') {
      data = galleryItems;
      pagination = { total: galleryItems.length, offset: 0, limit: 100 };
    } else if (path === '/api/v1/admin/gallery/categories' && request.method() === 'GET') {
      data = [];
    } else if (path.startsWith('/api/v1/admin/gallery/') && request.method() === 'DELETE') {
      const slug = decodeURIComponent(path.split('/').at(-1) || '');
      const index = galleryItems.findIndex(item => item.slug === slug);
      if (index >= 0) galleryItems.splice(index, 1);
      data = { slug, deleted: true };
    } else if (path === '/api/v1/admin/announcements' && request.method() === 'GET') {
      data = announcements;
      pagination = { total: announcements.length, offset: 0, limit: 100 };
    } else if (path.startsWith('/api/v1/admin/announcements/') && request.method() === 'DELETE') {
      const slug = decodeURIComponent(path.split('/').at(-1) || '');
      const index = announcements.findIndex(item => item.slug === slug);
      if (index >= 0) announcements.splice(index, 1);
      data = { slug, deleted: true };
    } else if (path === '/api/v1/admin/member-years' && request.method() === 'GET') {
      data = { years: memberYears, active_year: memberYears.find(year => year.is_active)?.bs_year || 2083 };
    } else if (path === '/api/v1/admin/member-years' && request.method() === 'POST') {
      const payload = request.postDataJSON() as { bs_year: number; make_active: boolean };
      if (payload.make_active) memberYears.forEach(year => { year.is_active = false; });
      memberYears.push({ bs_year: payload.bs_year, is_active: payload.make_active, member_count: 0 });
      data = memberYears.at(-1);
    } else if (path.startsWith('/api/v1/admin/member-years/') && path.endsWith('/activate')) {
      const bsYear = Number(path.split('/').at(-2));
      memberYears.forEach(year => { year.is_active = year.bs_year === bsYear; });
      data = { bs_year: bsYear, is_active: true };
    } else if (path === '/api/v1/admin/members' && request.method() === 'GET') {
      const url = new URL(request.url());
      const bsYear = Number(url.searchParams.get('bs_year') || 2083);
      const matching = members.filter(member => member.bs_year === bsYear);
      data = matching;
      pagination = { total: matching.length, offset: 0, limit: 100 };
    } else if (path.startsWith('/api/v1/admin/members/') && request.method() === 'DELETE') {
      const slug = decodeURIComponent(path.split('/').at(-1) || '');
      const index = members.findIndex(member => member.slug === slug);
      if (index >= 0) {
        const [deletedMember] = members.splice(index, 1);
        const year = memberYears.find(item => item.bs_year === deletedMember.bs_year);
        if (year) year.member_count = Math.max(0, year.member_count - 1);
      }
      data = { slug, deleted: true };
    } else if (path.startsWith('/api/v1/admin/members/') && path.endsWith('/clone')) {
      const sourceSlug = decodeURIComponent(path.split('/').at(-2) || '');
      const targetYear = Number(new URL(request.url()).searchParams.get('target_year'));
      const source = members.find(member => member.slug === sourceSlug);
      if (!source) {
        await route.fulfill({ status: 404, contentType: 'application/json', body: JSON.stringify({ detail: 'Member not found' }) });
        return;
      }
      const clone = { ...source, slug: `${sourceSlug}-${targetYear}`, bs_year: targetYear };
      members.push(clone);
      memberYears.find(year => year.bs_year === targetYear)!.member_count += 1;
      data = clone;
    } else if (path.startsWith('/api/v1/admin/members/') && request.method() === 'PUT') {
      const slug = decodeURIComponent(path.split('/').at(-1) || '');
      const member = members.find(item => item.slug === slug);
      const payload = request.postDataJSON() as Record<string, unknown>;
      if (!member) {
        await route.fulfill({ status: 404, contentType: 'application/json', body: JSON.stringify({ detail: 'Member not found' }) });
        return;
      }
      const duplicate = members.find(item => item.slug !== slug && item.bs_year === payload.bs_year && item.full_name === payload.full_name);
      if (duplicate) {
        await route.fulfill({ status: 409, contentType: 'application/json', body: JSON.stringify({ detail: `This member already has a record in BS year ${payload.bs_year}; the record was not moved.` }) });
        return;
      }
      const previousYear = member.bs_year as number;
      Object.assign(member, payload);
      const targetYear = member.bs_year as number;
      if (targetYear !== previousYear) {
        const source = memberYears.find(year => year.bs_year === previousYear);
        const target = memberYears.find(year => year.bs_year === targetYear);
        if (source) source.member_count = Math.max(0, source.member_count - 1);
        if (target) target.member_count += 1;
      }
      data = member;
    } else if (path === '/api/v1/admin/settings/site_name' && request.method() === 'DELETE') {
      siteSettings.site_name = 'Economics And Business Society';
      siteSettings.stored_keys = siteSettings.stored_keys.filter(key => key !== 'site_name');
      data = { key: 'site_name', deleted: true };
    } else if (path === '/api/v1/admin/settings' && request.method() === 'PUT') {
      const payload = request.postDataJSON() as Record<string, unknown>;
      Object.assign(siteSettings, payload);
      data = siteSettings;
    } else if (path === '/api/v1/admin/settings') data = siteSettings;
    else if (path === '/api/v1/admin/public-homepage' && request.method() === 'GET') {
      data = { draft: homepageDraft, published: publishedHomepage || homepageDraft, is_published: Boolean(publishedHomepage) };
    } else if (path === '/api/v1/admin/public-homepage/draft' && request.method() === 'PUT') {
      Object.assign(homepageDraft, request.postDataJSON()); data = homepageDraft;
    } else if (path === '/api/v1/admin/public-homepage/publish' && request.method() === 'POST') {
      publishedHomepage = structuredClone(homepageDraft); data = { published: true, homepage: publishedHomepage };
    } else if (path === '/api/v1/admin/public-homepage/preview') {
      data = { ...siteSettings, home_page: homepageDraft, home_page_configured: true, preview_mode: true };
    } else if (path === '/api/v1/site-settings') {
      data = { ...siteSettings, home_page: publishedHomepage || { sections: [] }, home_page_configured: Boolean(publishedHomepage) };
    }
    else if (path === '/api/v1/admin/dashboard') {
      data = {
        total_users: 12, active_users: 10, inactive_users: 2, registered_members: 9, new_accounts_this_month: 3,
        total_applications: 7, pending_applications: 2, approved_applications: 4, rejected_applications: 1,
        new_applications_this_month: 2, total_records: 35, total_members: 5, active_members: 4,
        total_administrators: 3, active_administrators: 2,
        total_messages: 3, total_events: 4, published_events: 2, draft_events: 1, scheduled_events: 1,
        archived_events: 0, upcoming_events: 2, ongoing_events: 1, past_events: 1, event_registrations: 8,
        unread_messages: 1, gallery_items: 6, announcements: 2, site_content_items: 3,
        published_site_content: 2, draft_site_content: 1,
        monthly_activity: [{ month: 'Jan', applications: 2, registrations: 4 }], recent_activity: [],
      };
    } else if (path === '/api/v1/health') {
      data = { status: 'ok', database: 'ok', cache: 'not_configured' };
    } else if (path.startsWith('/api/v1/admin/audit/') && request.method() === 'DELETE') {
      const auditId = Number(path.split('/').at(-1));
      const index = auditEntries.findIndex(entry => entry.id === auditId);
      if (index >= 0) auditEntries.splice(index, 1);
      data = { id: auditId, deleted: true };
    } else if (path === '/api/v1/admin/audit') {
      if (request.method() === 'DELETE') {
        const deletedCount = auditEntries.length;
        auditEntries.splice(0, auditEntries.length);
        data = { deleted_count: deletedCount };
      } else {
        data = auditEntries;
        pagination = { total: auditEntries.length, offset: 0, limit: 50 };
      }
    } else if (path === '/api/v1/admin/recycle-bin' && request.method() === 'GET') {
      data = recycleBin;
      pagination = { total: recycleBin.length, offset: 0, limit: 50 };
    } else if (path === '/api/v1/admin/recycle-bin' && request.method() === 'DELETE') {
      const deletedCount = recycleBin.length;
      recycleBin.splice(0, recycleBin.length);
      data = { deleted_count: deletedCount };
    } else if (path.startsWith('/api/v1/admin/recycle-bin/') && request.method() === 'DELETE') {
      const reference = decodeURIComponent(path.split('/').at(-1) || '');
      const index = recycleBin.findIndex(item => item.reference === reference);
      if (index >= 0) recycleBin.splice(index, 1);
      data = { reference, deleted: true };
    } else if (path.startsWith('/api/v1/admin/recycle-bin/') && request.method() === 'POST') {
      const reference = decodeURIComponent(path.split('/').at(-2) || '');
      const index = recycleBin.findIndex(item => item.reference === reference);
      if (index >= 0) recycleBin.splice(index, 1);
      data = { reference, restored: true };
    } else if (path.startsWith('/api/v1/admin/')) {
      pagination = { total: 0, offset: 0, limit: 100 };
    }
    await route.fulfill({
      status: path === '/api/v1/admin/users' && request.method() === 'POST' || path.endsWith('/replies') || path.endsWith('/messages') && request.method() === 'POST' || (path === '/api/v1/admin/member-years' && request.method() === 'POST') || path.endsWith('/clone') ? 201 : 200,
      contentType: 'application/json',
      body: JSON.stringify({ data, ...(pagination ? { pagination } : {}) })
    });
  });

  await page.goto('/admin/');
  await page.getByLabel('User ID', { exact: true }).fill('adminaccount');
  await page.getByLabel('Password', { exact: true }).fill('test-password');
  await page.getByRole('button', { name: 'Sign in' }).click();
  if (mfaEnrollment) {
    await expect(page.locator('#mfa-panel')).toBeVisible();
    await expect(page.locator('#mfa-setup-details')).toBeVisible();
    await expect(page.locator('#mfa-secret')).toHaveText('JBSWY3DPEHPK3PXP');
    await page.getByLabel('Authenticator or recovery code').fill('123456');
    await page.getByRole('button', { name: 'Verify and continue' }).click();
    await expect(page.locator('#mfa-recovery-panel')).toBeVisible();
    await expect(page.locator('#mfa-recovery-codes')).toContainText('A1B2C3D4E5F60708');
    await page.getByRole('button', { name: 'I saved my recovery codes' }).click();
    await expect(page.locator('#dashboard')).toBeVisible();
  }
  if (role === 'super_administrator' && !platformView) {
    await page.getByRole('button', { name: 'Return to admin workspace' }).click();
    await page.getByRole('button', { name: 'Executive overview' }).click();
    await expect(page.locator('#dashboard-analytics')).toBeVisible();
  }
  return messages;
}

test('administrator completes TOTP setup and saves recovery codes before the dashboard opens', async ({ page }) => {
  await openDashboard(page, 'administrator', [], [], [], [], [], undefined, [], false, true, true, true);

  await expect(page.locator('#login-panel')).toBeHidden();
  await expect(page.locator('#mfa-panel')).toBeHidden();
  await expect(page.locator('#dashboard')).toBeVisible();
});

test('admin can review an inquiry and send a reply from the inbox', async ({ page }) => {
  const pageErrors: string[] = [];
  page.on('pageerror', error => pageErrors.push(error.message));
  const messages = await openDashboard(page);
  await page.getByRole('button', { name: 'Inbox' }).click();
  await expect(page.locator('#records-body')).toContainText('Visitor Example');
  const replyButton = page.getByRole('button', { name: 'Reply' });
  await expect(replyButton).toBeVisible();
  await expect(replyButton).toBeEnabled();
  await expect(replyButton).toHaveCSS('background-color', 'rgb(11, 31, 77)');
  await replyButton.click();
  await expect(page.getByRole('dialog')).toContainText('Could you share more information?');
  await page.getByLabel('Your reply').fill('Thanks for contacting the club.');
  await page.getByRole('button', { name: 'Send reply' }).click();
  await expect(page.locator('#records-body select')).toHaveValue('replied');
  expect(messages[0].replies[0].body).toBe('Thanks for contacting the club.');
  expect(pageErrors).toEqual([]);
});

test('super administrator can reply to a visitor from the inbox', async ({ page }) => {
  const messages = await openDashboard(page, 'super_administrator');
  await page.getByRole('button', { name: 'Inbox' }).click();

  const replyButton = page.getByRole('button', { name: 'Reply' });
  await expect(replyButton).toBeVisible();
  await expect(replyButton).toBeEnabled();
  await expect(replyButton).toHaveCSS('background-color', 'rgb(11, 31, 77)');
  await replyButton.click();
  await page.getByLabel('Your reply').fill('A super administrator response.');
  await page.getByRole('button', { name: 'Send reply' }).click();

  await expect(page.locator('#records-body select')).toHaveValue('replied');
  expect(messages[0].replies[0].body).toBe('A super administrator response.');
});

test('super administrator gets a database-backed website control dashboard on desktop and mobile', async ({ page }) => {
  const pageErrors: string[] = [];
  const consoleErrors: string[] = [];
  const failedRequests: string[] = [];
  const platformAssetStatuses: Record<string, number> = {};
  page.on('pageerror', error => pageErrors.push(error.message));
  page.on('console', message => { if (message.type() === 'error') consoleErrors.push(message.text()); });
  page.on('requestfailed', request => failedRequests.push(request.url()));
  page.on('response', response => {
    const path = new URL(response.url()).pathname;
    if (path.endsWith('/admin/admin-analytics.js') || path.endsWith('/admin/admin-analytics.css')) {
      platformAssetStatuses[path.endsWith('.js') ? 'script' : 'stylesheet'] = response.status();
    }
  });
  await openDashboard(page, 'super_administrator', [], [], [], [], [], undefined, [], true);

  await expect(page.locator('body')).toHaveClass(/platform-mode/);
  await expect(page.getByRole('heading', { name: 'Website overview', exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: /Members 5/ })).toBeVisible();
  await expect(page.getByRole('button', { name: /Events 4/ })).toBeVisible();
  await expect(page.getByText('2 active accounts')).toBeVisible();
  await expect(page.getByText('Database records', { exact: true })).toBeVisible();
  await expect(page.getByText('28,491', { exact: true })).toHaveCount(0);

  await page.getByRole('button', { name: 'Manage events' }).first().click();
  await expect(page.locator('#event-tools')).toBeVisible();
  await expect(page.locator('#event-status-filter')).toBeVisible();
  await page.getByRole('button', { name: 'Platform console' }).click();
  await expect(page.getByRole('heading', { name: 'Website overview', exact: true })).toBeVisible();

  await page.keyboard.press('Control+k');
  const commandDialog = page.getByRole('dialog', { name: 'Quick navigation' });
  await expect(commandDialog).toBeVisible();
  await commandDialog.getByLabel('Search management pages').fill('Manage members');
  await page.keyboard.press('Enter');
  await expect(page.locator('#member-tools')).toBeVisible();
  await page.getByRole('button', { name: 'Platform console' }).click();
  await expect(page.getByRole('heading', { name: 'Website overview', exact: true })).toBeVisible();

  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole('button', { name: 'Open navigation' }).click();
  await expect(page.getByRole('navigation', { name: 'Website operations' })).toBeVisible();
  await page.getByRole('button', { name: 'Manage events' }).first().click();
  await expect(page.locator('#event-tools')).toBeVisible();
  expect(await page.locator('body').evaluate(element => element.scrollWidth <= window.innerWidth)).toBe(true);
  expect(platformAssetStatuses).toEqual({ script: 200, stylesheet: 200 });
  expect(failedRequests).toEqual([]);
  expect(consoleErrors).toEqual([]);
  expect(pageErrors).toEqual([]);
});

test('super administrator sees recovery controls when the platform bundle fails to load', async ({ page }) => {
  await openDashboard(page, 'super_administrator', [], [], [], [], [], undefined, [], true, false);

  await expect(page.getByRole('alert')).toContainText('Platform dashboard could not be loaded');
  await page.getByRole('button', { name: 'Return to CCRC administration' }).click();
  await expect(page.locator('#dashboard')).toBeVisible();
  await expect(page.locator('body')).not.toHaveClass(/platform-mode/);
});

test('super admin dashboard shows a retry state instead of becoming blank when live data fails', async ({ page }) => {
  await openDashboard(page, 'super_administrator', [], [], [], [], [], undefined, [], true, true, false);

  await expect(page.getByRole('alert')).toContainText('Dashboard data is temporarily unavailable.');
  const retry = page.getByRole('button', { name: 'Retry' });
  await expect(retry).toBeVisible();
  await retry.click();
  await expect(page.getByRole('alert')).toContainText('Dashboard data is temporarily unavailable.');
});

test('standard administrator cannot enter the platform console', async ({ page }) => {
  await openDashboard(page);
  await expect(page.getByRole('button', { name: 'Platform console' })).toBeHidden();
  await expect(page.locator('#platform-dashboard-root')).toBeHidden();
  await expect(page.locator('body')).not.toHaveClass(/platform-mode/);
});

test('super administrator can triage a support ticket and save an internal note', async ({ page }) => {
  const supportTickets = [{
    reference_id: 'SUP-TEST-1', subject: 'Unable to access an event', category: 'event', priority: 'high',
    status: 'open', assigned_to: null, owner_user_id: 21, owner_email: 'member@example.edu',
    created_at: new Date().toISOString(), updated_at: new Date().toISOString(),
    messages: [{ id: 1, body: 'The registration form returns an error.', internal: false, created_at: new Date().toISOString() }],
  }];
  await openDashboard(page, 'super_administrator', [], [], [], [], [], undefined, supportTickets);
  await page.getByRole('button', { name: 'Support tickets' }).click();
  await expect(page.locator('#records-body')).toContainText('SUP-TEST-1');
  await expect(page.locator('#records-body')).toContainText('member@example.edu');

  await page.getByRole('button', { name: 'Review' }).click();
  await expect(page.getByRole('heading', { name: /Unable to access an event/ })).toBeVisible();
  await expect(page.locator('#admin-ticket-thread')).toContainText('The registration form returns an error.');
  await page.getByLabel('Status', { exact: true }).selectOption('in_progress');
  await page.getByLabel('Assign to active staff User ID').fill('42');
  await page.getByRole('button', { name: 'Save ticket updates' }).click();
  await expect(page.locator('#records-body')).toContainText('in progress');
  await expect(page.locator('#records-body')).toContainText('Staff #42');

  await page.getByLabel('Reply or internal note').fill('Staff will investigate the form error.');
  await page.getByLabel('Keep this as an internal staff note').check();
  await page.getByRole('button', { name: 'Add message' }).click();
  await expect(page.locator('#admin-ticket-thread')).toContainText('Internal staff note');
  await expect(page.locator('#admin-ticket-thread')).toContainText('Staff will investigate the form error.');
  expect(supportTickets[0].messages.at(-1)).toMatchObject({ body: 'Staff will investigate the form error.', internal: true });
});

test('administrator confirms contact-message deletion and removes it from the inbox', async ({ page }) => {
  const messages = await openDashboard(page);
  await page.getByRole('button', { name: 'Inbox' }).click();
  await expect(page.locator('#records-body')).toContainText('Visitor Example');

  const deleteButton = page.getByRole('button', { name: 'Delete message MSG-TEST-1' });
  await expect(deleteButton).toBeVisible();
  await expect(deleteButton).toBeEnabled();
  await expect(deleteButton).toHaveCSS('background-color', 'rgb(166, 27, 27)');
  page.once('dialog', dialog => {
    expect(dialog.message()).toContain('Visitor Example');
    expect(dialog.message()).toContain('cannot be undone');
    return dialog.accept();
  });
  await deleteButton.click();

  await expect(page.locator('#records-body')).toContainText('No contact messages yet.');
  await expect(page.locator('#dashboard-message')).toContainText('Message deleted.');
  expect(messages).toHaveLength(0);
});

test('administrator confirms application deletion and removes it from the table', async ({ page }) => {
  const applications = [{
    application_id: 'CCRC-TEST-APPLICATION',
    full_name: 'Applicant Example',
    email: 'applicant@example.edu',
    status: 'pending',
    created_at: new Date().toISOString(),
  }];
  await openDashboard(page, 'administrator', [], applications);
  await expect(page.locator('#records-body')).toContainText('Applicant Example');

  const deleteButton = page.getByRole('button', { name: 'Delete application CCRC-TEST-APPLICATION' });
  await expect(deleteButton).toBeVisible();
  page.once('dialog', dialog => {
    expect(dialog.message()).toContain('Applicant Example');
    expect(dialog.message()).toContain('cannot be undone');
    return dialog.accept();
  });
  await deleteButton.click();

  await expect(page.locator('#records-body')).toContainText('No membership applications yet.');
  await expect(page.locator('#dashboard-message')).toContainText('Application deleted.');
  expect(applications).toHaveLength(0);
});

test('administrator can clearly see and confirm deletion of a gallery item', async ({ page }) => {
  const galleryItems = [{
    slug: 'annual-event-photo', title: 'Annual event photo', type: 'photo', category: 'Annual event',
    description: 'A gallery image', is_published: true,
  }];
  await openDashboard(page, 'administrator', [], [], [], galleryItems);
  await expect(page.locator('#records-body')).toContainText('No membership applications yet.');
  await page.getByRole('button', { name: 'Gallery' }).click();
  await expect(page.locator('#records-body')).toContainText('Annual event photo');

  const deleteButton = page.getByRole('button', { name: 'Delete gallery item annual-event-photo' });
  await expect(deleteButton).toBeVisible();
  await expect(deleteButton).toHaveCSS('background-color', 'rgb(166, 27, 27)');
  page.once('dialog', dialog => {
    expect(dialog.message()).toContain('Annual event photo');
    return dialog.accept();
  });
  await deleteButton.click();

  await expect(page.locator('#records-body')).toContainText('No gallery media is available.');
  await expect(page.locator('#dashboard-message')).toContainText('Gallery item deleted.');
  expect(galleryItems).toHaveLength(0);
});

test('administrator can clearly see and confirm announcement deletion', async ({ page }) => {
  const announcements = [{
    slug: 'annual-update', title: 'Annual update', category: 'News', status: 'published',
    approval_status: 'approved', is_featured: false, published_at: new Date().toISOString(),
    scheduled_at: null, summary: 'Society news', body: 'Latest society update',
  }];
  await openDashboard(page, 'administrator', [], [], [], [], announcements);
  await page.getByRole('button', { name: 'Announcements' }).click();
  await expect(page.locator('#records-body')).toContainText('Annual update');

  const deleteButton = page.getByRole('button', { name: 'Delete', exact: true });
  await expect(deleteButton).toBeVisible();
  await expect(deleteButton).toBeEnabled();
  await expect(deleteButton).toHaveCSS('background-color', 'rgb(166, 27, 27)');
  page.once('dialog', dialog => {
    expect(dialog.message()).toContain('Annual update');
    return dialog.accept();
  });
  await deleteButton.click();

  await expect(page.locator('#records-body')).toContainText('No announcements are available.');
  await expect(page.locator('#dashboard-message')).toContainText('Announcement deleted.');
  expect(announcements).toHaveLength(0);
});

test('administrator switches member years and copies a profile without changing the source year', async ({ page }) => {
  const memberRequests: URL[] = [];
  page.on('request', request => {
    const url = new URL(request.url());
    if (url.pathname === '/api/v1/admin/members') memberRequests.push(url);
  });
  await openDashboard(page);
  await page.getByRole('button', { name: 'Members' }).click();
  const yearSelect = page.getByLabel('Browse members by BS year');
  await expect(yearSelect).toHaveValue('2083');
  await expect(page.locator('#records-body')).toContainText('No members are available.');
  await yearSelect.selectOption('2082');
  await expect(page.locator('#records-body')).toContainText('Year Test Member');
  await yearSelect.selectOption('2083');
  await expect.poll(() => memberRequests.at(-1)?.searchParams.get('bs_year')).toBe('2083');
  await expect(page.locator('#records-body')).toContainText('No members are available.');

  await yearSelect.selectOption('2082');
  await expect(page.locator('#records-body')).toContainText('Year Test Member');
  page.once('dialog', dialog => {
    expect(dialog.message()).toContain('BS 2082');
    expect(dialog.message()).toContain('BS 2083');
    return dialog.accept();
  });
  await page.getByRole('button', { name: 'Copy to selected year' }).click();
  await expect(page.locator('#dashboard-message')).toContainText('copied to BS 2083');
  await yearSelect.selectOption('2083');
  await expect(page.locator('#records-body')).toContainText('Year Test Member');
  await expect(page.locator('#records-body')).toContainText('President');

  await yearSelect.selectOption('2082');
  await page.getByRole('button', { name: 'Edit', exact: true }).click();
  await page.locator('#member-bs-year').selectOption('2083');
  page.once('dialog', dialog => dialog.accept());
  await page.getByRole('button', { name: 'Save member' }).click();
  await expect(page.locator('#dashboard-message')).toContainText('already has a record in BS year 2083');
  await expect(page.locator('#records-body')).toContainText('Year Test Member');
  await expect(page.locator('#member-year-filter')).toHaveValue('2082');
});

test('administrator can clearly see and confirm member deletion', async ({ page }) => {
  await openDashboard(page);
  await page.getByRole('button', { name: 'Members' }).click();
  await page.getByLabel('Browse members by BS year').selectOption('2082');

  const deleteButton = page.getByRole('button', { name: 'Delete', exact: true });
  await expect(deleteButton).toBeVisible();
  await expect(deleteButton).toBeEnabled();
  await expect(deleteButton).toHaveCSS('background-color', 'rgb(166, 27, 27)');
  page.once('dialog', dialog => {
    expect(dialog.message()).toContain('Year Test Member');
    return dialog.accept();
  });
  await deleteButton.click();

  await expect(page.locator('#records-body')).toContainText('No members are available.');
  await expect(page.locator('#dashboard-message')).toContainText('Member deleted from the directory.');
});

test('member directory controls align responsively and an administrator can move a member to another BS year', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await openDashboard(page);
  await page.getByRole('button', { name: 'Members' }).click();
  await page.getByLabel('Browse members by BS year').selectOption('2082');
  await expect(page.locator('#records-body')).toContainText('Year Test Member');

  const desktopLayout = await page.evaluate(() => {
    const browse = document.querySelector<HTMLElement>('#member-browse-controls')!;
    const browseControls = [...browse.querySelectorAll<HTMLElement>('input, select, button')];
    const csvControls = document.querySelector<HTMLElement>('#member-csv-controls')!;
    const exportButton = document.querySelector<HTMLElement>('#export-member-year')!;
    const fileInput = document.querySelector<HTMLElement>('#import-member-year-file')!;
    return {
      columns: getComputedStyle(browse).gridTemplateColumns.split(' ').length,
      browseHeights: browseControls.map(control => Math.round(control.getBoundingClientRect().height)),
      exportHeight: Math.round(exportButton.getBoundingClientRect().height),
      fileHeight: Math.round(fileInput.getBoundingClientRect().height),
      csvColumns: getComputedStyle(csvControls).gridTemplateColumns.split(' ').length,
    };
  });
  expect(desktopLayout.columns).toBe(4);
  expect(new Set(desktopLayout.browseHeights).size).toBe(1);
  expect(desktopLayout.exportHeight).toBe(desktopLayout.fileHeight);
  expect(desktopLayout.csvColumns).toBe(3);

  await page.getByRole('button', { name: 'Edit', exact: true }).click();
  const memberYear = page.locator('#member-bs-year');
  await expect(memberYear).toHaveJSProperty('tagName', 'SELECT');
  await expect(memberYear.locator('option')).toHaveCount(2);
  await memberYear.selectOption('2083');
  page.once('dialog', dialog => {
    expect(dialog.message()).toContain('Move Year Test Member from BS 2082 to BS 2083');
    return dialog.accept();
  });
  await page.getByRole('button', { name: 'Save member' }).click();

  await expect(page.locator('#member-year-filter')).toHaveValue('2083');
  await expect(page.locator('#records-body')).toContainText('Year Test Member');
  await expect(page.locator('#dashboard-message')).toContainText('moved from BS 2082 to BS 2083');

  await expect(page.getByRole('button', { name: 'Set selected year as public active year' })).toBeDisabled();
  await expect(page.locator('#member-year-filter')).toContainText('Public active');

  await page.setViewportSize({ width: 390, height: 844 });
  const mobileColumns = await page.locator('#member-browse-controls').evaluate(element => getComputedStyle(element).gridTemplateColumns.split(' ').length);
  expect(mobileColumns).toBe(1);
});

test('administrator can restore a recycle-bin item without publishing it', async ({ page }) => {
  const recycleBin = [{
    type: 'event', reference: 'annual-forum', title: 'Annual Forum', deleted_at: new Date().toISOString()
  }];
  await openDashboard(page, 'administrator', [], [], recycleBin);
  await page.getByRole('button', { name: 'Recycle bin' }).click();
  await expect(page.locator('#records-body')).toContainText('Annual Forum');

  page.once('dialog', dialog => {
    expect(dialog.message()).toContain('unpublished or inactive');
    return dialog.accept();
  });
  await page.getByRole('button', { name: 'Restore event annual-forum' }).click();

  await expect(page.locator('#records-body')).toContainText('The recycle bin is empty.');
  await expect(page.locator('#dashboard-message')).toContainText('restored safely');
  expect(recycleBin).toHaveLength(0);
});

test('administrator can permanently delete a recycle-bin item after confirmation', async ({ page }) => {
  const recycleBin = [{
    type: 'member', reference: 'former-member', title: 'Former Member', deleted_at: new Date().toISOString()
  }];
  await openDashboard(page, 'administrator', [], [], recycleBin);
  await page.getByRole('button', { name: 'Recycle bin' }).click();
  await expect(page.locator('#records-body')).toContainText('Former Member');

  page.once('dialog', dialog => {
    expect(dialog.message()).toContain('Former Member');
    expect(dialog.message()).toContain('cannot be undone');
    return dialog.accept();
  });
  await page.getByRole('button', { name: 'Permanently delete member former-member' }).click();

  await expect(page.locator('#records-body')).toContainText('The recycle bin is empty.');
  await expect(page.locator('#dashboard-message')).toContainText('permanently deleted');
  expect(recycleBin).toHaveLength(0);
});

test('administrator can empty the recycle bin after confirming the item count', async ({ page }) => {
  const recycleBin = [
    { type: 'event', reference: 'old-event', title: 'Old event', deleted_at: new Date().toISOString() },
    { type: 'gallery_item', reference: 'old-photo', title: 'Old photo', deleted_at: new Date().toISOString() },
  ];
  await openDashboard(page, 'administrator', [], [], recycleBin);
  await page.getByRole('button', { name: 'Recycle bin' }).click();
  const emptyButton = page.getByRole('button', { name: 'Empty recycle bin' });
  await expect(emptyButton).toBeVisible();

  page.once('dialog', dialog => {
    expect(dialog.message()).toContain('2 items');
    expect(dialog.message()).toContain('cannot be undone');
    return dialog.accept();
  });
  await emptyButton.click();

  await expect(page.locator('#records-body')).toContainText('The recycle bin is empty.');
  await expect(page.locator('#dashboard-message')).toContainText('2 items permanently deleted');
  expect(recycleBin).toHaveLength(0);
});

test('super administrator can update public website settings', async ({ page }) => {
  const settingsRequests: Array<Record<string, unknown>> = [];
  page.on('request', request => {
    if (request.url().endsWith('/api/v1/admin/settings') && request.method() === 'PUT') {
      settingsRequests.push(request.postDataJSON() as Record<string, unknown>);
    }
  });
  await openDashboard(page, 'super_administrator');
  await page.getByRole('button', { name: 'Site settings' }).click();
  const settingsForm = page.locator('#site-settings-form');
  await expect(page.getByLabel('Website name')).toHaveValue('Economics And Business Society');
  await page.getByLabel('Website name').fill('CCRC Economics Society');
  await settingsForm.getByLabel('Public contact email').fill('hello@example.edu');
  await expect(settingsForm.getByRole('button', { name: 'Send verification code' })).toHaveCount(0);
  await expect(settingsForm.getByLabel('Six-digit email code')).toHaveCount(0);
  await page.getByLabel('Primary brand color').fill('#243f73');
  await page.getByLabel('Accent brand color').fill('#b27d1f');
  await page.getByRole('button', { name: 'Save website settings' }).click();
  await expect(page.locator('#settings-message')).toContainText('Website settings saved');
  expect(siteSettings.site_name).toBe('CCRC Economics Society');
  expect(siteSettings.contact_email).toBe('hello@example.edu');
  expect(settingsRequests.at(-1)).not.toHaveProperty('contact_email_verification_token');
  expect(siteSettings).not.toHaveProperty('contact_email_verification_token');
  expect(siteSettings.primary_color).toBe('#243f73');
  expect(siteSettings.accent_color).toBe('#b27d1f');
});

test('super administrator can reset a saved public setting override with confirmation', async ({ page }) => {
  await openDashboard(page, 'super_administrator');
  await page.getByRole('button', { name: 'Site settings' }).click();
  const reset = page.getByRole('button', { name: 'Reset saved setting site_name to its default' });
  await expect(reset).toBeVisible();
  page.once('dialog', dialog => {
    expect(dialog.message()).toContain('built-in default will become active');
    return dialog.accept();
  });
  await reset.click();
  await expect(page.getByLabel('Website name')).toHaveValue('Economics And Business Society');
  await expect(page.getByRole('button', { name: 'Reset saved setting site_name to its default' })).toHaveCount(0);
  await expect(page.locator('#settings-message')).toContainText('default is active');
});

test('super administrator can add and reorder header navigation items', async ({ page }) => {
  await openDashboard(page, 'super_administrator');
  await page.getByRole('button', { name: 'Site settings' }).click();
  const items = page.locator('#site-navigation-items .navigation-item');
  await expect(items).toHaveCount(8);
  await page.getByRole('button', { name: 'Add navigation item' }).click();
  await expect(items).toHaveCount(9);

  const newItem = items.nth(8);
  await newItem.getByLabel('Navigation label 9').fill('Partner portal');
  await newItem.getByLabel('Navigation URL 9').fill('https://partners.example.edu');
  await newItem.getByRole('button', { name: 'Move navigation item 9 up' }).click();
  await expect(items.nth(7).getByLabel('Navigation label 8')).toHaveValue('Partner portal');

  const saveRequest = page.waitForRequest(request => {
    return new URL(request.url()).pathname === '/api/v1/admin/settings' && request.method() === 'PUT';
  });
  await page.getByRole('button', { name: 'Save website settings' }).click();
  const request = await saveRequest;
  expect(request.postDataJSON().navigation_items[7]).toEqual({
    label: 'Partner portal', url: 'https://partners.example.edu', visible: true,
  });
});

test('administrator can create and publish a homepage hero item', async ({ page }) => {
  await openDashboard(page);
  await page.getByRole('button', { name: 'Page content' }).click();
  await page.getByRole('button', { name: 'Add section or item' }).click();
  const contentForm = page.locator('#site-content-form');
  await contentForm.getByLabel('Content type').selectOption('hero');
  await expect(contentForm.getByLabel('Page placement')).toHaveValue('home');
  await contentForm.getByLabel('Page placement').selectOption('about');
  await expect(contentForm.getByLabel('Content type')).toHaveValue('section');
  await contentForm.getByLabel('Content type').selectOption('hero');
  await contentForm.getByLabel('Title').fill('Ideas into action, together.');
  await contentForm.getByLabel('Image URL or site path (optional)').fill('/assets/homepage-hero.webp');
  await contentForm.getByLabel('Content', { exact: true }).fill('A dashboard-managed homepage introduction.');
  await contentForm.getByLabel('Publish on the public website').check();

  const saveRequest = page.waitForRequest(request => {
    return new URL(request.url()).pathname === '/api/v1/admin/site-content' && request.method() === 'POST';
  });
  await page.getByRole('button', { name: 'Save website content' }).click();
  const request = await saveRequest;

  expect(request.postDataJSON()).toMatchObject({
    section: 'home',
    content_type: 'hero',
    title: 'Ideas into action, together.',
    body: 'A dashboard-managed homepage introduction.',
    image_url: '/assets/homepage-hero.webp',
    is_published: true,
  });
  await expect(page.locator('#dashboard-message')).toContainText('Website content created.');
});

test('administrator can visibly delete page content after confirming', async ({ page }) => {
  const content = [{
    slug: 'homepage-extra-section',
    section: 'home',
    content_type: 'section',
    title: 'Homepage extra section',
    body: 'Content that should be removed',
    is_published: true,
  }];
  await openDashboard(page);
  await page.route('**/api/v1/admin/site-content**', async route => {
    const request = route.request();
    if (request.method() === 'DELETE') {
      content.splice(0, content.length);
      await route.fulfill({ contentType: 'application/json', body: JSON.stringify({ data: { slug: 'homepage-extra-section', deleted: true } }) });
      return;
    }
    await route.fulfill({
      contentType: 'application/json',
      body: JSON.stringify({ data: content, pagination: { total: content.length, offset: 0, limit: 100 } }),
    });
  });

  await page.getByRole('button', { name: 'Page content' }).click();
  const deleteButton = page.getByRole('button', { name: 'Delete', exact: true });
  await expect(page.locator('#records-body')).toContainText('Homepage extra section');
  await expect(deleteButton).toBeVisible();
  await expect(deleteButton).toBeEnabled();
  await expect(deleteButton).toHaveCSS('background-color', 'rgb(166, 27, 27)');
  page.once('dialog', dialog => {
    expect(dialog.message()).toContain('Homepage extra section');
    expect(dialog.message()).toContain('public page');
    return dialog.accept();
  });
  await deleteButton.click();

  await expect(page.locator('#records-body')).toContainText('No additional website content has been created.');
  await expect(page.locator('#dashboard-message')).toContainText('Website content deleted.');
  expect(content).toHaveLength(0);
});

test('super administrator confirms permanent account deletion and removes it from the table', async ({ page }) => {
  const accounts = [{
    id: 42,
    name: 'Staff User',
    login_id: 'staffaccount',
    role: 'administrator',
    is_active: true,
    must_change_password: false,
    deleted_at: null,
    created_at: new Date().toISOString()
  }];
  await openDashboard(page, 'super_administrator', accounts);
  await page.getByRole('button', { name: 'User management' }).click();
  const deleteButton = page.getByRole('button', { name: 'Delete account Staff User' });
  await expect(deleteButton).toBeVisible();
  await expect(deleteButton).toHaveCSS('background-color', 'rgb(166, 27, 27)');
  page.once('dialog', dialog => {
    expect(dialog.message()).toContain('Staff User');
    expect(dialog.message()).toContain('Permanently delete');
    expect(dialog.message()).toContain('cannot be undone');
    return dialog.accept();
  });
  await deleteButton.click();
  await expect(page.locator('#records-body')).toContainText('No user accounts found.');
  await expect(page.locator('#dashboard-message')).toContainText('Account permanently deleted');
  expect(accounts).toHaveLength(0);
});

test('super administrator can reset another enrolled administrator MFA after confirmation', async ({ page }) => {
  const accounts: Array<Record<string, unknown>> = [{
    id: 42, name: 'Staff User', login_id: 'staffaccount', role: 'administrator', mfa_enabled: true,
    is_active: true, must_change_password: false, deleted_at: null, created_at: new Date().toISOString(),
  }];
  await openDashboard(page, 'super_administrator', accounts);
  await page.getByRole('button', { name: 'User management' }).click();
  const reset = page.getByRole('button', { name: 'Reset MFA for Staff User' });
  await expect(reset).toBeVisible();
  page.once('dialog', dialog => {
    expect(dialog.message()).toContain('Their active sessions will be revoked');
    expect(dialog.message()).toContain('enroll MFA again');
    return dialog.accept();
  });
  await reset.click();

  await expect(page.locator('#dashboard-message')).toContainText('MFA reset for Staff User');
  await expect(page.getByRole('button', { name: 'Reset MFA for Staff User' })).toHaveCount(0);
  expect(accounts[0].mfa_enabled).toBe(false);
});

test('super administrator can create User ID accounts and directly change their passwords', async ({ page }) => {
  const accounts: Array<Record<string, unknown>> = [{
    id: 42,
    name: 'Staff User',
    email: null,
    login_id: 'staff-account',
    role: 'administrator',
    is_active: true,
    must_change_password: false,
    deleted_at: null,
    created_at: new Date().toISOString()
  }];
  const passwordChanges: Array<Record<string, unknown>> = [];
  const accountCreationRequests: Array<Record<string, unknown>> = [];
  page.on('request', request => {
    if (request.url().includes('/api/v1/admin/users/42/password')) {
      passwordChanges.push(request.postDataJSON() as Record<string, unknown>);
    }
    if (request.url().endsWith('/api/v1/admin/users') && request.method() === 'POST') {
      accountCreationRequests.push(request.postDataJSON() as Record<string, unknown>);
    }
  });
  await openDashboard(page, 'super_administrator', accounts);
  await expect(page.getByLabel('User ID', { exact: true })).toHaveAttribute('type', 'text');
  await page.getByRole('button', { name: 'User management' }).click();

  const changePassword = page.getByRole('button', { name: 'Reset / Change Password for Staff User' });
  await expect(changePassword).toBeVisible();
  await expect(changePassword).toBeEnabled();
  await expect(changePassword).toHaveCSS('background-color', 'rgb(11, 31, 77)');
  await changePassword.click();
  await expect(page.getByRole('dialog')).toContainText('User ID staff-account');
  await page.getByLabel('New permanent password').fill('Permanent-Pass-2026!');
  await page.locator('#account-confirm-password').fill('Permanent-Pass-2026!');
  await expect(page.getByLabel('Sign the user out of all active sessions')).toBeChecked();
  await page.getByRole('button', { name: 'Save password' }).click();
  await expect(page.locator('#dashboard-message')).toContainText('Their active sessions were revoked.');
  expect(passwordChanges[0]).toMatchObject({ new_password: 'Permanent-Pass-2026!', revoke_sessions: true });

  await page.getByRole('button', { name: 'Create user account' }).click();
  await page.getByLabel('Name', { exact: true }).fill('Aaditya Pandey');
  await page.getByLabel('Custom User ID').fill('aadi2026');
  const userForm = page.locator('#user-form');
  const roleSelect = page.getByLabel('Role', { exact: true });
  await expect(roleSelect.locator('option')).toHaveText(['Admin', 'BOD Member', 'Member']);
  await roleSelect.selectOption('member');
  await page.getByLabel('Permanent password', { exact: true }).fill('Permanent-Pass-2026!');
  await userForm.getByLabel('Email address (optional)').fill('aadi@outlook.com');
  await expect(userForm.getByRole('button', { name: 'Send verification code' })).toHaveCount(0);
  await expect(userForm.getByLabel('Six-digit email code')).toHaveCount(0);
  await page.getByRole('button', { name: 'Create user account', exact: true }).last().click();

  await expect(page.locator('#records-body')).toContainText('aadi2026');
  expect(accountCreationRequests.at(-1)).toMatchObject({
    name: 'Aaditya Pandey', login_id: 'aadi2026', role: 'member', email: 'aadi@outlook.com',
  });
  expect(accountCreationRequests.at(-1)).not.toHaveProperty('verification_token');
  expect(accounts.at(-1)).toMatchObject({ name: 'Aaditya Pandey', login_id: 'aadi2026', role: 'member', email: 'aadi@outlook.com' });
});

test('administrator cannot access user management controls', async ({ page }) => {
  await openDashboard(page, 'administrator');
  await expect(page.getByRole('button', { name: 'User management' })).toBeHidden();
  await expect(page.getByRole('button', { name: 'Create user account' })).toBeHidden();
});

test('audit filters reach the API and structured metadata is shown safely', async ({ page }) => {
  const auditRequests: URL[] = [];
  page.on('request', request => {
    const url = new URL(request.url());
    if (url.pathname === '/api/v1/admin/audit') auditRequests.push(url);
  });

  await openDashboard(page, 'super_administrator');
  await page.getByRole('button', { name: 'Audit log' }).click();
  await expect(page.locator('#records-body')).toContainText('"role":"administrator"');
  await page.getByLabel('Search audit records').fill('create_account');
  await expect.poll(() => auditRequests.at(-1)?.searchParams.get('search')).toBe('create_account');
  await page.getByLabel('Actor email').fill('admin@example.edu');
  await page.getByLabel('Action').fill('create_account');
  await page.locator('#audit-from-date').fill('2026-01-01');
  await page.locator('#audit-to-date').fill('2026-12-31');
  await page.getByRole('button', { name: 'Apply filters' }).click();
  await expect.poll(() => auditRequests.at(-1)?.searchParams.get('actor')).toBe('admin@example.edu');
  expect(auditRequests.at(-1)?.searchParams.get('from_date')).toBe('2026-01-01');
  expect(auditRequests.at(-1)?.searchParams.get('to_date')).toBe('2026-12-31');
  await expect(page.locator('#records-page-status')).toContainText('Showing 1–1 of 1');
});

test('administrator can review the audit log without deletion controls', async ({ page }) => {
  await openDashboard(page, 'administrator');
  await page.getByRole('button', { name: 'Audit log' }).click();
  await expect(page.locator('#audit-tools')).toBeVisible();
  await expect(page.locator('#records-body')).toContainText('create_account');
  await expect(page.getByRole('button', { name: 'Delete audit entry 1' })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Clear audit log' })).toBeHidden();
});

test('super administrator can delete an audit entry and retain the cleanup record', async ({ page }) => {
  await openDashboard(page, 'super_administrator');
  await page.getByRole('button', { name: 'Audit log' }).click();

  const deleteButton = page.getByRole('button', { name: 'Delete audit entry 1' });
  await expect(deleteButton).toBeVisible();
  await expect(deleteButton).toBeEnabled();
  await expect(deleteButton).toHaveCSS('background-color', 'rgb(166, 27, 27)');
  page.once('dialog', dialog => {
    expect(dialog.message()).toContain('Permanently delete this audit entry');
    expect(dialog.message()).toContain('record of this deletion will remain');
    dialog.accept();
  });
  await deleteButton.click();

  await expect(page.locator('#records-body')).toContainText('No audit records are available.');
  await expect(page.locator('#dashboard-message')).toContainText('cleanup was recorded');
});

test('password reset token is read from the URL fragment and removed from the address bar', async ({ page }) => {
  const adminHtml = await readFile(new URL('../../admin/index.html', import.meta.url), 'utf8');
  const adminScript = await readFile(new URL('../../admin/admin.js', import.meta.url), 'utf8');

  await page.route('**/admin/', route => route.fulfill({ contentType: 'text/html', body: adminHtml }));
  await page.route('**/admin/admin.js', route => route.fulfill({ contentType: 'text/javascript', body: adminScript }));
  await page.route('**/api/v1/**', route => route.fulfill({
    status: 401,
    contentType: 'application/json',
    body: JSON.stringify({ detail: 'Authentication required' }),
  }));

  await page.goto('/admin/#reset_token=opaque-reset-token');

  await expect(page.locator('#reset-password-panel')).toBeVisible();
  await expect(page.locator('#reset-token')).toHaveValue('opaque-reset-token');
  expect(new URL(page.url()).hash).toBe('');
});

test('administrator reviews and revokes other active sessions', async ({ page }) => {
  const sessions = [
    { id: 5, created_at: '2026-12-17T10:00:00Z', expires_at: '2026-12-18T10:00:00Z', is_current: true },
    { id: 4, created_at: '2026-12-16T10:00:00Z', expires_at: '2026-12-17T10:00:00Z', is_current: false },
  ];
  await openDashboard(page);
  await page.route('**/api/v1/auth/sessions**', async route => {
    const request = route.request();
    if (request.method() === 'GET') {
      await route.fulfill({ contentType: 'application/json', body: JSON.stringify({ data: sessions }) });
      return;
    }
    sessions.splice(1);
    await route.fulfill({ contentType: 'application/json', body: JSON.stringify({ data: { revoked: 1 } }) });
  });

  await page.getByRole('button', { name: 'Sessions & security' }).click();
  const dialog = page.getByRole('dialog', { name: 'Sessions & security' });
  await expect(dialog.getByText('This session')).toBeVisible();
  await expect(dialog.getByRole('cell', { name: 'Other session' })).toBeVisible();
  await dialog.getByRole('button', { name: 'Sign out of other sessions' }).click();
  await expect(dialog.getByText('1 other session signed out.')).toBeVisible();
  await expect(dialog.getByRole('cell', { name: 'Other session' })).toHaveCount(0);
});

test('executive dashboard renders database-backed account, application and readiness metrics', async ({ page }) => {
  await openDashboard(page);
  await expect(page.locator('#user-total')).toHaveText('12');
  await expect(page.locator('#member-account-total')).toHaveText('9');
  await expect(page.locator('#user-active-inactive')).toHaveText('10 / 2');
  await expect(page.locator('#application-decisions')).toHaveText('4 / 1');
  await expect(page.locator('#application-new-month')).toHaveText('2');
  await expect(page.locator('#record-total')).toHaveText('35');
  await expect(page.locator('#system-health-summary')).toContainText('API: healthy');
  await expect(page.locator('#system-health-summary')).toContainText('Database: ok');
});

for (const role of ['administrator', 'super_administrator'] as const) {
  test(`${role} can draft, preview controls, and publish the public homepage`, async ({ page }) => {
    const savedDrafts: Array<Record<string, unknown>> = [];
    page.on('request', request => {
      if (request.url().includes('/api/v1/admin/public-homepage/draft') && request.method() === 'PUT') {
        savedDrafts.push(request.postDataJSON() as Record<string, unknown>);
      }
    });
    await openDashboard(page, role);
    await page.getByRole('button', { name: 'Public Page Manager' }).click();
    await expect(page.getByRole('heading', { name: 'Public Page Manager' })).toBeVisible();
    const heroTitle = page.getByLabel('Hero banner Heading');
    await heroTitle.fill('Managed homepage from the dashboard');
    await page.getByLabel('Hero banner layout style').selectOption('centered');
    await page.getByLabel('Show Introduction').uncheck();
    page.once('dialog', dialog => dialog.accept());
    await page.getByRole('button', { name: 'Remove What we do / feature cards from the public homepage' }).click();
    await page.getByRole('button', { name: 'Move Hero banner down' }).click();
    await page.getByRole('button', { name: 'Save draft' }).click();
    await expect(page.locator('#homepage-message')).toContainText('Draft saved privately');
    expect(savedDrafts).toHaveLength(1);
    const savedSections = savedDrafts[0].sections as Array<Record<string, unknown>>;
    expect(savedSections.find(section => section.key === 'hero')).toMatchObject({ title: 'Managed homepage from the dashboard', layout: 'centered' });
    expect(savedSections.find(section => section.key === 'intro')?.visible).toBe(false);
    expect(savedSections.some(section => section.key === 'values')).toBe(false);

    await page.context().route('**/api/v1/admin/public-homepage/preview', route => route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ data: {
        ...siteSettings, home_page_configured: true, preview_mode: true,
        home_page: { sections: [{
          key: 'hero', visible: true, order: 0, layout: 'standard', eyebrow: 'Draft preview',
          title: 'Managed homepage from the dashboard', body: 'Private draft content', image_url: null, image_alt: '',
          primary_cta_label: 'Join', primary_cta_url: '/join', secondary_cta_label: '', secondary_cta_url: null, cards: [],
        }] },
      } }),
    }));
    const previewPromise = page.waitForEvent('popup');
    await page.getByRole('button', { name: 'Preview draft' }).click();
    const previewPage = await previewPromise;
    await expect(previewPage).toHaveURL(/\?preview=homepage$/);
    await expect(previewPage.getByRole('heading', { name: 'Managed homepage from the dashboard' })).toBeVisible({ timeout: 15000 });
    await expect(previewPage.getByText(/Draft preview — only signed-in website managers/)).toBeVisible();
    await previewPage.close();

    page.once('dialog', dialog => dialog.accept());
    await page.getByRole('button', { name: 'Publish homepage' }).click();
    await expect(page.locator('#homepage-message')).toContainText('Homepage published');
    await page.goto('/');
    await expect(page.getByRole('heading', { name: 'Managed homepage from the dashboard' })).toBeVisible();
    await expect(page.locator('[data-home-section="intro"]')).toHaveCount(0);
    await expect(page.locator('[data-home-section="values"]')).toHaveCount(0);
  });
}

test('homepage editor keeps the current photo and removes card icon fields', async ({ page }) => {
  const savedDrafts: Array<Record<string, unknown>> = [];
  page.on('request', request => {
    if (request.url().includes('/api/v1/admin/public-homepage/draft') && request.method() === 'PUT') {
      savedDrafts.push(request.postDataJSON() as Record<string, unknown>);
    }
  });
  await openDashboard(page);
  await page.getByRole('button', { name: 'Public Page Manager' }).click();

  const keepPhoto = page.getByLabel('Keep Hero banner photo');
  await expect(keepPhoto).toBeVisible();
  await expect(keepPhoto).toBeChecked();
  await expect(page.locator('[data-home-section-editor="intro"] [data-home-field="keepImage"]')).toBeHidden();
  await expect(page.getByText('Icon / symbol', { exact: true })).toHaveCount(0);

  await page.getByRole('button', { name: 'Save draft' }).click();
  await expect.poll(() => savedDrafts.length).toBe(1);
  expect(savedDrafts).toHaveLength(1);
  const savedSections = savedDrafts[0].sections as Array<Record<string, unknown>>;
  expect(savedSections.find(section => section.key === 'hero')?.image_url).toBe('/assets/group.jpeg');
  const valueCards = savedSections.find(section => section.key === 'values')?.cards as Array<Record<string, unknown>>;
  expect(valueCards[0]).not.toHaveProperty('icon');

  await keepPhoto.uncheck();
  await page.getByRole('button', { name: 'Save draft' }).click();
  await expect.poll(() => savedDrafts.length).toBe(2);
  expect(savedDrafts).toHaveLength(2);
  const updatedSections = savedDrafts[1].sections as Array<Record<string, unknown>>;
  expect(updatedSections.find(section => section.key === 'hero')?.image_url).toBeNull();
});

test('homepage values cards can keep or remove their current photo', async ({ page }) => {
  const savedDrafts: Array<Record<string, unknown>> = [];
  page.on('request', request => {
    if (request.url().includes('/api/v1/admin/public-homepage/draft') && request.method() === 'PUT') {
      savedDrafts.push(request.postDataJSON() as Record<string, unknown>);
    }
  });
  await openDashboard(page);
  await page.getByRole('button', { name: 'Public Page Manager' }).click();

  const keepPhoto = page.getByLabel('Keep What we do / feature cards card 1 photo');
  await expect(keepPhoto).toBeVisible();
  await expect(keepPhoto).toBeChecked();
  await page.getByRole('button', { name: 'Save draft' }).click();
  await expect.poll(() => savedDrafts.length).toBe(1);
  const savedValues = (savedDrafts[0].sections as Array<Record<string, unknown>>).find(section => section.key === 'values');
  expect((savedValues?.cards as Array<Record<string, unknown>>)[0]).toMatchObject({
    image_url: '/media/community-service.webp', image_alt: 'Community service volunteers',
  });

  await page.route('**/api/v1/admin/public-homepage/media', route => route.fulfill({
    contentType: 'application/json', body: JSON.stringify({ data: { media_url: '/media/new-community-photo.webp' } }),
  }));
  await page.locator('[data-home-card-upload]').setInputFiles({
    name: 'community-service.webp', mimeType: 'image/webp', buffer: Buffer.from('test-image'),
  });
  await page.locator('[data-home-card-upload-button]').click();
  await expect(page.locator('[data-home-card-upload-status]')).toContainText('uploaded');
  await page.getByRole('button', { name: 'Save draft' }).click();
  await expect.poll(() => savedDrafts.length).toBe(2);
  const uploadedValues = (savedDrafts[1].sections as Array<Record<string, unknown>>).find(section => section.key === 'values');
  expect((uploadedValues?.cards as Array<Record<string, unknown>>)[0]?.image_url).toBe('/media/new-community-photo.webp');

  await keepPhoto.uncheck();
  await page.getByRole('button', { name: 'Save draft' }).click();
  await expect.poll(() => savedDrafts.length).toBe(3);
  const updatedValues = (savedDrafts[2].sections as Array<Record<string, unknown>>).find(section => section.key === 'values');
  expect((updatedValues?.cards as Array<Record<string, unknown>>)[0]?.image_url).toBeNull();
});

test('administrator sign-in explains the retry delay when rate limited', async ({ page }) => {
  await openDashboard(page, 'administrator', [], [], [], [], [], 120);

  await expect(page.locator('#login-message')).toHaveText('Too many sign-in attempts. Please try again in 2 minutes.');
  await expect(page.getByRole('button', { name: 'Sign in' })).toBeEnabled();
});

test('reports support inclusive date filters and CSV downloads', async ({ page }) => {
  let reportUrl: URL | undefined;
  page.on('request', request => {
    const url = new URL(request.url());
    if (url.pathname === '/api/v1/admin/reports/applications') reportUrl = url;
  });
  await openDashboard(page);
  await page.getByRole('button', { name: 'Executive overview' }).click();
  await expect(page.getByRole('heading', { name: 'Reports and exports' })).toBeVisible();
  await page.locator('#report-type').selectOption('applications');
  await page.locator('#report-from-date').fill('2026-01-02');
  await page.locator('#report-to-date').fill('2026-01-31');

  const downloadPromise = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Download CSV (.csv)' }).click();
  const download = await downloadPromise;

  expect(download.suggestedFilename()).toBe('ccrc-applications.csv');
  expect(reportUrl?.searchParams.get('format')).toBe('csv');
  expect(reportUrl?.searchParams.get('from_date')).toBe('2026-01-02');
  expect(reportUrl?.searchParams.get('to_date')).toBe('2026-01-31');
  await expect(page.locator('#report-message')).toHaveText('Report downloaded.');

  await page.locator('#report-from-date').fill('2026-02-01');
  await page.locator('#report-to-date').fill('2026-01-01');
  await page.getByRole('button', { name: 'Download PDF' }).click();
  await expect(page.locator('#report-message')).toHaveText('The from date must be on or before the through date.');
  expect(reportUrl?.searchParams.get('format')).toBe('csv');
});
