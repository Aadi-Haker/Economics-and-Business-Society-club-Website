import { expect, test } from '@playwright/test';

type TicketFixture = {
  reference_id: string;
  subject: string;
  category: string;
  priority: string;
  status: string;
  assigned_to: number | null;
  owner_user_id: number;
  owner_email: string;
  created_at: string;
  updated_at: string;
  messages: Array<{ id: number; body: string; internal: boolean; created_at: string }>;
};

test('member can create, filter, and reply to a private support request', async ({ page }) => {
  const tickets: TicketFixture[] = [];
  let nextId = 1;

  await page.route('**/api/v1/**', async route => {
    const request = route.request();
    const url = new URL(request.url());
    const { pathname } = url;
    let status = 200;
    let data: unknown = {};
    let pagination: { offset: number; limit: number; total: number } | undefined;

    if (pathname === '/api/v1/site-settings') data = {};
    else if (pathname === '/api/v1/auth/me' && request.method() === 'GET') {
      status = 401;
      data = { detail: 'Authentication required' };
    } else if (pathname === '/api/v1/auth/login') {
      data = {
        user: { id: 21, name: 'Member Example', login_id: 'member-21', email: 'member@example.edu', role: 'member' },
        csrf_token: 'csrf-member-test',
      };
    } else if (pathname === '/api/v1/auth/profile') {
      data = { display_name: 'Member Example', phone: null, academic_program: null, semester: null };
    } else if (pathname === '/api/v1/support/tickets' && request.method() === 'GET') {
      const filter = url.searchParams.get('status');
      const matches = tickets.filter(ticket => !filter || ticket.status === filter);
      const offset = Number(url.searchParams.get('offset')) || 0;
      const limit = Number(url.searchParams.get('limit')) || 20;
      data = matches.slice(offset, offset + limit).map(({ messages: _messages, ...ticket }) => ticket);
      pagination = { offset, limit, total: matches.length };
    } else if (pathname === '/api/v1/support/tickets' && request.method() === 'POST') {
      const payload = request.postDataJSON() as { subject: string; category: string; priority: string; message: string };
      const now = new Date().toISOString();
      const ticket: TicketFixture = {
        reference_id: 'SUP-TEST-1', subject: payload.subject, category: payload.category,
        priority: payload.priority, status: 'open', assigned_to: null, owner_user_id: 21,
        owner_email: 'member@example.edu', created_at: now, updated_at: now,
        messages: [{ id: nextId++, body: payload.message, internal: false, created_at: now }],
      };
      tickets.unshift(ticket);
      status = 201;
      data = { reference_id: ticket.reference_id, status: ticket.status };
    } else if (pathname.startsWith('/api/v1/support/tickets/') && pathname.endsWith('/messages') && request.method() === 'POST') {
      const reference = decodeURIComponent(pathname.split('/').at(-2) || '');
      const ticket = tickets.find(item => item.reference_id === reference);
      const payload = request.postDataJSON() as { body: string };
      const now = new Date().toISOString();
      ticket?.messages.push({ id: nextId++, body: payload.body, internal: false, created_at: now });
      data = { reference_id: reference, reply_added: true };
    } else if (pathname.startsWith('/api/v1/support/tickets/')) {
      const reference = decodeURIComponent(pathname.split('/').at(-1) || '');
      const ticket = tickets.find(item => item.reference_id === reference);
      if (ticket) {
        const { messages, ...summary } = ticket;
        data = { ...summary, messages: messages.filter(message => !message.internal) };
      } else {
        status = 404;
        data = { detail: 'Ticket not found' };
      }
    } else {
      status = 404;
      data = { detail: 'Not found' };
    }

    await route.fulfill({ status, contentType: 'application/json', body: JSON.stringify({ data, ...(pagination ? { pagination } : {}) }) });
  });

  await page.goto('/member');
  await page.getByLabel('User ID', { exact: true }).fill('member-21');
  await page.getByLabel('Password', { exact: true }).fill('member-test-password');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page.getByRole('heading', { name: 'Support and complaints' })).toBeVisible();
  await expect(page.getByText('You have not created a support request yet.')).toBeVisible();

  await page.getByLabel('Subject', { exact: true }).fill('Unable to access an event');
  await page.getByRole('combobox', { name: 'Category' }).selectOption('event');
  await page.getByRole('combobox', { name: 'Priority' }).selectOption('high');
  await page.getByLabel('Describe your request').fill('The event registration page returns an error when I submit the form.');
  await page.getByRole('button', { name: 'Create support request' }).click();
  await expect(page.locator('.support-ticket-card')).toContainText('SUP-TEST-1');
  await expect(page.locator('#support-conversation-title')).toBeVisible();

  await page.getByLabel('Filter support requests by status').selectOption('resolved');
  await expect(page.getByText('No requests match this status.')).toBeVisible();
  await page.getByLabel('Filter support requests by status').selectOption('');
  await page.getByRole('button', { name: 'View conversation' }).click();
  await page.getByLabel('Your reply').fill('I have included the error details for follow-up.');
  await page.getByRole('button', { name: 'Send reply' }).click();
  await expect(page.getByText('I have included the error details for follow-up.')).toBeVisible();
  expect(tickets[0].messages).toHaveLength(2);
});