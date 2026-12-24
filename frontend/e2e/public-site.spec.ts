import { readFile } from 'node:fs/promises';
import { expect, test, type Page } from '@playwright/test';

const standaloneSiteUrl = process.env.PLAYWRIGHT_STATIC_BASE_URL || 'http://127.0.0.1:4177';

async function openStandaloneSite(page: Page, path = '/') {
  await page.route('**/api/v1/health/live', route => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({ data: { status: 'ok' } }),
  }));
  await page.goto(new URL(path, `${standaloneSiteUrl}/`).href);
}

async function mockStandalonePublicApi(
  page: Page,
  events: Record<string, unknown>[] = [],
  announcement: Record<string, unknown> | null = null,
) {
  await page.route('**/api/v1/**', async route => {
    const pathname = new URL(route.request().url()).pathname;
    let data: unknown = [];
    let status = 200;
    if (pathname === '/api/v1/events') data = events;
    else if (pathname === '/api/v1/member-years') data = { years: [2083], active_year: 2083 };
    else if (pathname === '/api/v1/announcements/categories') data = [];
    else if (pathname.startsWith('/api/v1/announcements/')) {
      data = announcement || {};
      if (!announcement) status = 404;
    }
    await route.fulfill({
      status,
      contentType: 'application/json',
      body: JSON.stringify({ data, pagination: { offset: 0, limit: 100, total: Array.isArray(data) ? data.length : 0 } }),
    });
  });
}

test('homepage and public navigation load', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: /Where Ideas Meet Impact/i })).toBeVisible();
  await expect(page.getByText('Curious minds are welcome.')).toHaveCount(0);
  await expect(page.locator('.brand')).toHaveAttribute('href', '/');
  const navigation = page.getByRole('navigation', { name: 'Main navigation' });
  await expect(navigation.getByRole('link')).toHaveText(['Home', 'About', 'Events', 'Members', 'Gallery', 'Contact', 'Join Us']);
  await navigation.getByRole('link', { name: 'About', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Ideas with purpose' })).toBeVisible();
  await expect(page).toHaveURL(/\/about$/);
});

test('managed React homepage omits the legacy join section', async ({ page }) => {
  await page.route(url => url.pathname === '/api/v1/site-settings', route => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({ data: {
      home_page_configured: true,
      home_page: { sections: [{
        key: 'join', visible: true, order: 0, layout: 'standard', eyebrow: 'Join', title: 'Curious minds are welcome.',
        body: 'You do not need to be an expert to join.', image_alt: '', primary_cta_label: 'Apply for membership →',
        primary_cta_url: '/join', secondary_cta_label: '', secondary_cta_url: null, cards: [],
      }] },
    } }),
  }));

  await page.goto('/');

  await expect(page.locator('[data-home-section="join"]')).toHaveCount(0);
  await expect(page.getByText('Curious minds are welcome.')).toHaveCount(0);
});

test('homepage displays the live committee count with a plus sign', async ({ page }) => {
  let total = 11;
  let configuredHomepage = true;
  await page.route(url => url.pathname === '/api/v1/site-settings', route => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({ data: {
      home_page_configured: configuredHomepage,
      home_page: configuredHomepage ? { sections: [{
        key: 'stats', visible: true, order: 0, layout: 'standard', eyebrow: '', title: '', body: '', image_alt: '',
        primary_cta_label: '', primary_cta_url: null, secondary_cta_label: '', secondary_cta_url: null,
        cards: [{ title: 'Committee members', body: '', metric: 'members' }],
      }] } : undefined,
    } }),
  }));
  await page.route(url => url.pathname === '/api/v1/members', route => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({ data: [], pagination: { offset: 0, limit: 6, total, total_label: `${total}+` } }),
  }));

  await page.goto('/');
  const committeeCount = page.locator('.stat-band .stat-grid > div').filter({ hasText: 'Committee members' }).locator('strong');
  await expect(committeeCount).toHaveText('11+');

  total = 13;
  configuredHomepage = false;
  await page.reload();
  await expect(committeeCount).toHaveText('13+');
});

test('standalone homepage displays live committee and gallery counts with plus signs', async ({ page }) => {
  let memberTotal = 11;
  let galleryTotal = 20;
  const cards = [
    { title: 'Committee members', body: '', metric: 'members' },
    { title: 'Upcoming events', body: '', metric: 'events' },
    { title: 'Published gallery moments', body: '', metric: 'gallery' },
    { title: 'Additional statistic', body: '2025', metric: 'manual' },
  ];
  await page.route('**/api/v1/**', async route => {
    const url = new URL(route.request().url());
    if (url.pathname === '/api/v1/health/live') {
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ data: { status: 'ok' } }) });
      return;
    }
    if (url.pathname === '/api/v1/site-settings') {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ data: {
          home_page_configured: true,
          home_page: { sections: [{
            key: 'stats', visible: true, order: 0, layout: 'standard', eyebrow: '', title: '', body: '', image_alt: '',
            primary_cta_label: '', primary_cta_url: null, secondary_cta_label: '', secondary_cta_url: null, cards,
          }] },
        } }),
      });
      return;
    }
    const total = url.pathname === '/api/v1/members' ? memberTotal : url.pathname === '/api/v1/gallery' ? galleryTotal : 5;
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ data: [], pagination: { offset: 0, limit: 1, total, total_label: `${total}+` } }),
    });
  });

  await page.goto('/');
  await page.setContent('<!doctype html><html><body><main id="home"></main></body></html>');
  await page.addScriptTag({ content: await readFile(new URL('../../js/app.js', import.meta.url), 'utf8') });
  await page.evaluate(() => document.dispatchEvent(new Event('DOMContentLoaded')));

  const stats = page.locator('[data-home-section="stats"] [data-home-stats]');
  const statValue = (label: string) => stats.locator('div').filter({ hasText: label }).locator('strong');
  await expect(statValue('Committee members')).toHaveText('11+');
  await expect(statValue('Gallery moments')).toHaveText('20+');
  await expect(statValue('Upcoming events')).toHaveText('5');
  await expect(statValue('Additional statistic')).toHaveText('2025');

  memberTotal = 13;
  galleryTotal = 22;
  await page.evaluate(async () => {
    await (window as typeof window & { loadPublicSiteSettings: () => Promise<void> }).loadPublicSiteSettings();
  });
  await expect(statValue('Committee members')).toHaveText('13+');
  await expect(statValue('Gallery moments')).toHaveText('22+');
});

test('public navigation stays compact and fits desktop and mobile widths', async ({ page }) => {
  const header = page.locator('.site-header');
  await page.setViewportSize({ width: 1024, height: 768 });
  await page.goto('/');
  await expect(header).toHaveCSS('height', '72px');
  await expect(page.getByRole('navigation', { name: 'Main navigation' })).toBeVisible();
  expect(await header.evaluate(element => element.scrollWidth <= element.clientWidth)).toBe(true);

  for (const width of [320, 375, 390, 768, 1024, 1440]) {
    await page.setViewportSize({ width, height: 844 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth), `React homepage overflows at ${width}px`).toBe(true);
  }

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(header).toHaveCSS('height', '72px');
  const menuButton = page.getByRole('button', { name: 'Menu' });
  await expect(menuButton).toBeVisible();
  await expect(page.getByRole('navigation', { name: 'Main navigation' })).toBeHidden();
  expect(await menuButton.evaluate(element => element.getBoundingClientRect().height)).toBeGreaterThanOrEqual(44);
});

test('homepage requests only upcoming events', async ({ page }) => {
  let eventPeriod: string | null = null;
  await page.route((url) => url.pathname === '/api/v1/events', async (route) => {
    eventPeriod = new URL(route.request().url()).searchParams.get('period');
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ data: [], pagination: { offset: 0, limit: 3, total: 0 } }),
    });
  });

  await page.goto('/');
  await expect.poll(() => eventPeriod).toBe('upcoming');
});

test('events page keeps upcoming and past cards and registers for the selected event', async ({ page }) => {
  const ongoingStart = new Date(Date.now() - 60 * 60 * 1000).toISOString();
  const ongoingEnd = new Date(Date.now() + 60 * 60 * 1000).toISOString();
  await page.route((url) => url.pathname === '/api/v1/events', async (route) => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({
      data: [
        {
          slug: 'summer-workshop', title: 'Summer Business Workshop', description: 'A practical workshop for students exploring new ideas.',
          starts_at: '2030-07-21T09:00:00Z', ends_at: '2030-07-26T17:00:00Z', time_label: '10:00 AM', location: 'Online',
          image_url: '/assets/event-poster.jpg', registration_open: true, category: 'upcoming',
        },
        {
          slug: 'past-seminar', title: 'Last Year’s Seminar', description: 'A seminar from last year.',
          starts_at: '2020-06-10T09:00:00Z', ends_at: null, time_label: null, location: 'CCRC Campus',
          image_url: null, registration_open: false, category: 'past',
        },
        {
          slug: 'current-workshop', title: 'Current Workshop', description: 'A workshop happening now.',
          starts_at: ongoingStart, ends_at: ongoingEnd, time_label: 'Now', location: 'CCRC Campus',
          image_url: null, registration_open: true, category: 'ongoing',
        },
      ],
      pagination: { offset: 0, limit: 100, total: 3 },
    }),
  }));
  const registrationPayloads: Record<string, Record<string, unknown>> = {};
  await page.route(url => /\/api\/v1\/events\/[^/]+\/register$/.test(url.pathname), async route => {
    const slug = new URL(route.request().url()).pathname.split('/').slice(-2)[0];
    registrationPayloads[slug] = route.request().postDataJSON() as Record<string, unknown>;
    return route.fulfill({
      status: 201,
      contentType: 'application/json',
      body: JSON.stringify({ data: { reference_id: `REG-${slug}-123` } }),
    });
  });

  await page.goto('/events');
  await expect(page.getByRole('heading', { name: 'Running & Upcoming' })).toBeVisible();
  await expect(page.locator('.event-filter-row')).toHaveCount(0);
  await expect(page.getByRole('heading', { name: 'Upcoming Events' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Ongoing Events' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Past Events' })).toBeVisible();
  await expect(page.locator('.event-showcase-card')).toHaveCount(3);
  await expect(page.getByRole('heading', { name: 'Last Year’s Seminar' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Summer Business Workshop' })).toBeVisible();
  const ongoingCard = page.locator('.event-showcase-card').filter({ hasText: 'Current Workshop' });
  await expect(ongoingCard.locator('.event-status-badge')).toHaveText('LIVE');
  await expect(ongoingCard.locator('.event-tags')).toContainText('Ongoing event');
  await expect(ongoingCard.getByRole('button', { name: 'Register Now' })).toHaveCount(1);
  const upcomingCard = page.locator('.event-showcase-card').filter({ hasText: 'Summer Business Workshop' });
  await expect(upcomingCard.locator('.event-tags')).toContainText('Registration open');
  await expect(upcomingCard.locator('.event-metadata')).toContainText('2030-7-21');
  await expect(upcomingCard.locator('.event-metadata')).toContainText('10:00 AM');
  await expect(upcomingCard.locator('.event-metadata')).toContainText('Online');
  await expect(upcomingCard.locator('.event-duration')).toContainText('6 days');
  await expect(page.getByRole('link', { name: 'View details for Summer Business Workshop' })).toHaveAttribute('href', '/events/summer-workshop');
  await ongoingCard.getByRole('button', { name: 'Register Now' }).click();
  const ongoingDialog = page.getByRole('dialog', { name: 'Register for Current Workshop' });
  await expect(ongoingDialog).toBeVisible();
  const desktopDialogCenter = await ongoingDialog.evaluate(dialog => {
    const bounds = dialog.getBoundingClientRect();
    return { x: (bounds.left + bounds.right) / 2 / window.innerWidth, y: (bounds.top + bounds.bottom) / 2 / window.innerHeight };
  });
  expect(desktopDialogCenter.x).toBeCloseTo(0.5, 1);
  expect(desktopDialogCenter.y).toBeCloseTo(0.5, 1);
  await ongoingDialog.getByLabel('Full name').fill('Current Workshop Attendee');
  await ongoingDialog.getByLabel('Email', { exact: true }).fill('current@example.edu');
  await ongoingDialog.getByLabel('Class').fill('12');
  await ongoingDialog.getByLabel('Section').fill('A');
  const ongoingStream = ongoingDialog.getByLabel('Stream');
  await expect(ongoingStream.locator('option')).toHaveText(['Select stream', 'Science', 'Management', 'Law', 'Humanities']);
  await ongoingStream.selectOption('Science');
  await expect(ongoingDialog.getByRole('button', { name: 'Send verification code' })).toHaveCount(0);
  await expect(ongoingDialog.getByLabel('Six-digit email code')).toHaveCount(0);
  await ongoingDialog.getByRole('button', { name: 'Submit registration' }).click();
  await expect(ongoingDialog.getByText(/REG-current-workshop-123/)).toBeVisible();
  expect(registrationPayloads['current-workshop']).toMatchObject({
    full_name: 'Current Workshop Attendee', email: 'current@example.edu', class: '12', section: 'A', stream: 'Science',
  });
  expect(registrationPayloads['current-workshop']).not.toHaveProperty('verification_token');
  await ongoingDialog.getByRole('button', { name: 'Close registration form' }).click();

  await page.setViewportSize({ width: 390, height: 844 });
  await upcomingCard.getByRole('button', { name: 'Register Now' }).click();
  const registrationDialog = page.getByRole('dialog', { name: 'Register for Summer Business Workshop' });
  await expect(registrationDialog).toBeVisible();
  const mobileDialog = await registrationDialog.boundingBox();
  expect(mobileDialog).not.toBeNull();
  expect(Math.abs((mobileDialog!.x + mobileDialog!.width / 2) - 195)).toBeLessThan(2);
  expect(mobileDialog!.x).toBeGreaterThanOrEqual(15);
  expect(mobileDialog!.x + mobileDialog!.width).toBeLessThanOrEqual(375);
  await registrationDialog.getByLabel('Full name').fill('Workshop Attendee');
  await registrationDialog.getByLabel('Email', { exact: true }).fill('workshop@example.edu');
  await registrationDialog.getByLabel('Class').fill('12');
  await registrationDialog.getByLabel('Section').fill('B');
  await registrationDialog.getByLabel('Stream').selectOption('Management');
  await expect(registrationDialog.getByRole('button', { name: 'Send verification code' })).toHaveCount(0);
  await expect(registrationDialog.getByLabel('Six-digit email code')).toHaveCount(0);
  await registrationDialog.getByRole('button', { name: 'Submit registration' }).click();
  await expect(registrationDialog.getByText(/REG-summer-workshop-123/)).toBeVisible();
  expect(registrationPayloads['summer-workshop']).toMatchObject({
    full_name: 'Workshop Attendee', email: 'workshop@example.edu', class: '12', section: 'B', stream: 'Management',
  });
  expect(registrationPayloads['summer-workshop']).not.toHaveProperty('verification_token');
});

test('public settings are reflected in the deployed React site', async ({ page }) => {
  await page.route('**/api/v1/site-settings', route => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({ data: {
      site_name: 'CCRC Economics Society',
      site_tagline: 'Learn, lead, and build together.',
      primary_color: '#243f73',
      accent_color: '#b27d1f',
      navigation_items: [
        { label: 'Latest updates', url: '/news', visible: true },
        { label: 'Partner portal', url: 'https://partners.example.edu', visible: true },
        { label: 'Hidden page', url: '/about', visible: false },
      ],
      contact_email: 'hello@example.edu',
      contact_phone: '+977 980-1234567',
      contact_address: 'Balkumari, Lalitpur',
    } }),
  }));

  await page.goto('/');
  await expect(page.getByRole('link', { name: 'CCRC Economics Society home' })).toBeVisible();
  const navigation = page.getByRole('navigation', { name: 'Main navigation' });
  await expect(navigation.getByRole('link', { name: 'Latest updates' })).toHaveAttribute('href', '/news');
  await expect(navigation.getByRole('link', { name: 'Partner portal' })).toHaveAttribute('href', 'https://partners.example.edu/');
  await expect(navigation.getByRole('link', { name: 'Partner portal' })).toHaveAttribute('target', '_blank');
  await expect(navigation.getByRole('link', { name: 'Hidden page' })).toHaveCount(0);
  await expect(page.locator('.hero-copy')).toHaveText('Learn, lead, and build together.');
  await expect(page).toHaveTitle('Home | CCRC Economics Society');
  await expect.poll(() => page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--navy').trim())).toBe('#243f73');
  await expect.poll(() => page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--gold').trim())).toBe('#b27d1f');

  await page.goto('/contact');
  await expect(page.getByText('Balkumari, Lalitpur')).toBeVisible();
  await expect(page.getByRole('link', { name: 'hello@example.edu' })).toHaveAttribute('href', 'mailto:hello@example.edu');
  await expect(page.getByRole('link', { name: '+977 980-1234567' })).toHaveAttribute('href', 'tel:+9779801234567');
});

test('published page content and homepage hero edits appear on the public website', async ({ page }) => {
  const advisorImage = await readFile(new URL('../../assets/members/advisor.jpeg', import.meta.url));
  await page.route('**/assets/members/advisor.jpeg', route => route.fulfill({
    status: 200,
    contentType: 'image/jpeg',
    body: advisorImage,
  }));
  await page.route('**/api/v1/site-settings', route => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({ data: { home_page_configured: false, home_page: null } }),
  }));
  await page.route(url => url.pathname === '/api/v1/site-content', route => {
    const section = new URL(route.request().url()).searchParams.get('section');
    const data = section === 'home' ? [
      {
        slug: 'homepage-hero', section: 'home', content_type: 'hero', title: 'Ideas into action, together.',
        body: 'A homepage introduction managed from the dashboard.', image_url: '/assets/members/advisor.jpeg',
        sort_order: 0, is_published: true,
      },
      {
        slug: 'homepage-feature', section: 'home', content_type: 'section', title: 'Our next chapter',
        body: 'This published section is managed without changing frontend source.', image_url: null,
        sort_order: 1, is_published: true,
      },
    ] : section === 'about' ? [
      {
        slug: 'about-programs', section: 'about', content_type: 'article', title: 'Student-led programs',
        body: 'Workshops and projects for curious students.', image_url: null,
        sort_order: 1, is_published: true,
      },
    ] : [];
    return route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ data, pagination: { offset: 0, limit: 100, total: data.length } }),
    });
  });

  const heroImageResponse = page.waitForResponse(response => new URL(response.url()).pathname === '/assets/members/advisor.jpeg');
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Ideas into action, together.' })).toBeVisible();
  await expect(page.locator('.hero-copy')).toHaveText('A homepage introduction managed from the dashboard.');
  await expect(page.locator('.hero img')).toHaveAttribute('src', '/assets/members/advisor.jpeg');
  expect((await heroImageResponse).status()).toBe(200);
  await expect(page.getByRole('heading', { name: 'Our next chapter' })).toBeVisible();

  await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('link', { name: 'About', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Student-led programs' })).toBeVisible();
  await expect(page.getByText('Workshops and projects for curious students.')).toBeVisible();
});

test('standalone join calls open the pictured membership application', async ({ page }) => {
  await page.route('https://fonts.googleapis.com/**', route => route.abort());
  await page.route('https://fonts.gstatic.com/**', route => route.abort());
  await page.addInitScript(() => {
    const originalFetch = window.fetch.bind(window);
    window.fetch = async (input, init) => {
      const url = typeof input === 'string' ? input : input instanceof Request ? input.url : input.href;
      if (url.includes('/api/v1/applications')) return new Response(JSON.stringify({ data: { application_id: 'APP-standalone-123' } }), {
        status: 201, headers: { 'Content-Type': 'application/json' },
      });
      return originalFetch(input, init);
    };
  });
  await openStandaloneSite(page);

  await page.getByRole('button', { name: 'Join Our Club Today' }).click();
  const application = page.locator('#membership-form');
  await expect(application).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Become a Club Member' })).toBeVisible();
  await expect(application.locator('#application-name')).toBeVisible();
  await expect(application.locator('#application-email')).toBeVisible();
  await expect(application.locator('#application-phone')).toBeVisible();
  await expect(application.locator('#application-interest')).toBeVisible();
  await expect(application.locator('#application-motivation')).toBeVisible();
  await expect(application.locator('#application-program')).toHaveCount(0);
  await expect(application.locator('[data-email-verification-for="application-email"]')).toHaveCount(0);

  await application.locator('#application-name').fill('Standalone Applicant');
  await application.locator('#application-email').fill('standalone@example.edu');
  await application.locator('#application-phone').fill('555-1234');
  await application.getByLabel(/I agree that CCRC EBS/).check();
  await application.getByRole('button', { name: 'Submit Membership Application' }).click();
  await expect(page.locator('#full-join-msg')).toContainText('APP-standalone-123');

  await page.locator('#site-header nav').getByRole('link', { name: 'Home', exact: true }).click();
  await expect(application).toBeHidden();
  await page.locator('#site-header nav').getByRole('link', { name: 'Join Us', exact: true }).click();
  await expect(application).toBeVisible();
});

test('standalone homepage browser history restores home and supports back, forward, and direct hashes', async ({ page }) => {
  await page.route('https://fonts.googleapis.com/**', route => route.abort());
  await page.route('https://fonts.gstatic.com/**', route => route.abort());
  const homepage = new URL('/', `${standaloneSiteUrl}/`).href;
  await openStandaloneSite(page);

  const navigation = page.locator('#site-header nav');
  await expect(page.locator('#home')).toHaveClass(/active/);
  await navigation.getByRole('link', { name: 'Events', exact: true }).click();
  await expect(page).toHaveURL(/#events$/);
  await expect(page.locator('#events')).toHaveClass(/active/);
  await navigation.getByRole('link', { name: 'Gallery', exact: true }).click();
  await expect(page).toHaveURL(/#gallery$/);
  await page.goBack();
  await expect(page).toHaveURL(/#events$/);
  await expect(page.locator('#events')).toHaveClass(/active/);
  await page.goBack();
  await expect(page).toHaveURL(new RegExp(homepage.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '$'));
  await expect(page.locator('#home')).toHaveClass(/active/);
  await page.goForward();
  await expect(page).toHaveURL(/#events$/);
  await page.goForward();
  await expect(page).toHaveURL(/#gallery$/);
  await expect(page.locator('#gallery')).toHaveClass(/active/);

  await page.goto(`${homepage}#about`);
  await expect(page.locator('#about')).toHaveClass(/active/);
  await page.reload();
  await expect(page.locator('#about')).toHaveClass(/active/);
});

test('React site navigation supports browser back and forward between public pages', async ({ page }) => {
  await page.goto('/');
  const navigation = page.getByRole('navigation', { name: 'Main navigation' });
  const routes = [
    { label: 'About', path: '/about' },
    { label: 'Events', path: '/events' },
    { label: 'Gallery', path: '/gallery' },
    { label: 'Contact', path: '/contact' },
  ];

  for (const route of routes) {
    await navigation.getByRole('link', { name: route.label, exact: true }).click();
    await expect(page).toHaveURL(new RegExp(`${route.path}$`));
    await expect(page.locator('main h1').first()).toBeVisible();
  }

  for (const route of [...routes].slice(0, -1).reverse()) {
    await page.goBack();
    await expect(page).toHaveURL(new RegExp(`${route.path}$`));
    await expect(page.locator('main h1').first()).toBeVisible();
  }
  await page.goBack();
  await expect(page).toHaveURL(/\/$/);

  for (const route of routes) {
    await page.goForward();
    await expect(page).toHaveURL(new RegExp(`${route.path}$`));
    await expect(page.locator('main h1').first()).toBeVisible();
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goBack();
  await expect(page).toHaveURL(/\/gallery$/);
  await page.goForward();
  await expect(page).toHaveURL(/\/contact$/);
});

test('standalone landing page renders published homepage content and configured navigation', async ({ page }) => {
  await page.route('https://fonts.googleapis.com/**', route => route.abort());
  await page.route('https://fonts.gstatic.com/**', route => route.abort());
  const keys = ['hero', 'intro', 'values', 'stats', 'events', 'news', 'patron', 'members', 'gallery', 'join', 'contact'];
  const sections = keys.map((key, order) => ({
    key, visible: key !== 'values', order: key === 'events' ? 0 : key === 'hero' ? 1 : order + 2, layout: 'standard',
    eyebrow: `${key} label`, title: key === 'hero' ? 'Managed hero heading' : `${key} heading`, body: `${key} description`,
    image_url: key === 'hero' ? '/assets/managed-hero.webp' : key === 'patron' ? '/assets/managed-patron.webp' : null,
    image_alt: `${key} image`, primary_cta_label: key === 'hero' ? 'Managed join button' : key === 'join' ? 'Apply for membership →' : '',
    primary_cta_url: key === 'hero' || key === 'join' ? '/join' : null, secondary_cta_label: '', secondary_cta_url: null,
    cards: key === 'values' ? [{ icon: '★', title: 'Managed feature', body: 'Feature description' }] : [],
  }));
  const settings = {
    site_name: 'Managed Society', site_tagline: 'Managed tagline', primary_color: '#243f73', accent_color: '#b27d1f',
    logo_url: '/assets/managed-logo.webp', navigation_items: [{ label: 'Managed home', url: '/', visible: true }, { label: 'Join now', url: '/join', visible: true }],
    footer_links: [{ label: 'Managed footer', url: '/events', visible: true }],
    footer_description: 'Managed footer description', footer_copyright: '© {year} Managed Society',
    footer_navigation_heading: 'Explore', footer_contact_heading: 'Contact team',
    footer_credit_text: 'Managed credit', footer_credit_url: 'https://example.edu/credit',
    contact_email: 'hello@example.edu', contact_phone: '+977 555 1000', contact_address: 'Managed address',
    facebook_url: 'https://facebook.com/example', instagram_url: null, college_url: 'https://ccrc.edu.np/',
    college_logo_url: '/assets/managed-college.webp', home_page: { sections }, home_page_configured: true,
  };
  await page.addInitScript((publicSettings) => {
    const originalFetch = window.fetch.bind(window);
    window.fetch = async (input, init) => {
      const url = typeof input === 'string' ? input : input instanceof Request ? input.url : input.href;
      if (url.includes('/api/v1/site-settings')) return new Response(JSON.stringify({ data: publicSettings }), { status: 200, headers: { 'Content-Type': 'application/json' } });
      return originalFetch(input, init);
    };
  }, settings);
  await openStandaloneSite(page);

  await expect(page.locator('#desktop-site-navigation')).toContainText('Managed home');
  await expect(page.locator('#home [data-home-section="join"]')).toHaveCount(0);
  await expect(page.locator('#home .hero-banner h1')).toHaveText('Managed hero heading');
  await expect(page.getByRole('link', { name: 'Managed join button' })).toBeVisible();
  await expect(page.locator('#home [data-home-section="join"] a')).toHaveCount(0);
  await expect(page.locator('#home [data-home-section="values"]')).toBeHidden();
  const order = await page.locator('#home > [data-home-section]').evaluateAll(elements => elements.map(element => element.getAttribute('data-home-section')));
  expect(order.slice(0, 2)).toEqual(['events', 'hero']);
  await expect(page.locator('#public-footer-navigation')).toContainText('Managed footer');
  await expect(page.locator('.ebs-footer-description')).toHaveText('Managed footer description');
});

test('managed homepage cards render photos without legacy icon symbols', async ({ page }) => {
  await page.route('https://fonts.googleapis.com/**', route => route.abort());
  await page.route('https://fonts.gstatic.com/**', route => route.abort());
  await page.addInitScript(() => {
    const originalFetch = window.fetch.bind(window);
    window.fetch = async (input, init) => {
      const url = typeof input === 'string' ? input : input instanceof Request ? input.url : input.href;
      if (url.includes('/api/v1/site-settings')) {
        return new Response(JSON.stringify({ data: { home_page_configured: true, home_page: { sections: [{
          key: 'values', visible: true, order: 0, layout: 'standard', eyebrow: 'Features', title: 'What we do',
          body: 'Our work', image_url: null, image_alt: '', primary_cta_label: '', primary_cta_url: null,
          secondary_cta_label: '', secondary_cta_url: null,
          cards: [{ icon: '★', title: 'Managed feature', body: 'Feature description', image_url: '/media/community-service.webp', image_alt: 'Community service volunteers' }],
        }] } } }), { status: 200, headers: { 'Content-Type': 'application/json' } });
      }
      return originalFetch(input, init);
    };
  });
  await openStandaloneSite(page);

  const values = page.locator('#home [data-home-section="values"]');
  await expect(values).toBeVisible();
  await expect(values).toContainText('Managed feature');
  await expect(values).toContainText('Feature description');
  await expect(values.locator('[data-home-cards="values"] img')).toHaveAttribute('src', '/media/community-service.webp');
  await expect(values.locator('[data-home-cards="values"] img')).toHaveAttribute('alt', 'Community service volunteers');
  await expect(values.getByText('★', { exact: true })).toHaveCount(0);
});

test('standalone homepage does not show the legacy homepage content section', async ({ page }) => {
  await page.addInitScript(() => {
    const originalFetch = window.fetch.bind(window);
    window.fetch = async (input, init) => {
      const url = typeof input === 'string' ? input : input instanceof Request ? input.url : input.href;
      if (url.includes('/api/v1/site-content')) {
        document.documentElement.dataset.cmsLoaded = 'true';
        return new Response(JSON.stringify({ data: [{
          slug: 'homepage-placeholder', section: 'home', content_type: 'section', title: 'jjgjfhffuk',
          body: 'kgkufcgjyfkh', sort_order: 0, is_published: true,
        }] }), { status: 200, headers: { 'Content-Type': 'application/json' } });
      }
      return originalFetch(input, init);
    };
  });
  await openStandaloneSite(page);
  await page.waitForFunction(() => document.documentElement.dataset.cmsLoaded === 'true');

  await expect(page.getByRole('heading', { name: 'More from our society' })).toHaveCount(0);
  await expect(page.getByText('jjgjfhffuk')).toHaveCount(0);
  await expect(page.getByText('kgkufcgjyfkh')).toHaveCount(0);
});

test('standalone event cards open details and the selected event registration form', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.route('https://fonts.googleapis.com/**', route => route.abort());
  await page.route('https://fonts.gstatic.com/**', route => route.abort());
  await page.addInitScript(() => {
    const originalFetch = window.fetch.bind(window);
    const registrationPayloads: Record<string, unknown> = {};
    const reply = (data: unknown, status = 200) => new Response(JSON.stringify(data), {
      status,
      headers: { 'Content-Type': 'application/json' },
    });
    const events = [
      {
        slug: 'summer-workshop', title: 'Summer Business Workshop', description: 'A practical workshop for students exploring new ideas.\n\nParticipants will work through a case study.',
        starts_at: '2030-07-21T09:00:00Z', ends_at: '2030-07-26T17:00:00Z', event_category: 'Workshop', time_label: '10:00 AM', location: 'Online',
        image_url: '/assets/event-poster.jpg', registration_open: true, remaining_capacity: 20, category: 'upcoming',
      },
      {
        slug: 'past-seminar', title: 'Last Year’s Seminar', description: 'A seminar from last year.',
        starts_at: '2020-06-10T09:00:00Z', ends_at: null, time_label: '9:00 AM', location: 'CCRC Campus',
        image_url: null, registration_open: false, remaining_capacity: null, category: 'past',
      },
      {
        slug: 'current-workshop', title: 'Current Workshop', description: 'A workshop happening now.',
        starts_at: new Date(Date.now() - 60 * 60 * 1000).toISOString(), ends_at: new Date(Date.now() + 60 * 60 * 1000).toISOString(),
        event_category: 'Workshop', time_label: 'Now', location: 'Campus', image_url: null,
        registration_open: true, remaining_capacity: 20, category: 'ongoing',
      },
    ];
    window.fetch = async (input, init) => {
      const url = typeof input === 'string' ? input : input instanceof Request ? input.url : input.href;
      if (/\/api\/v1\/events\/[^/]+\/register$/.test(new URL(url, window.location.origin).pathname)) {
        const slug = new URL(url, window.location.origin).pathname.split('/').slice(-2)[0];
        registrationPayloads[slug] = typeof init?.body === 'string' ? JSON.parse(init.body) : {};
        document.documentElement.dataset.registrationPayloads = JSON.stringify(registrationPayloads);
        return reply({ data: { reference_id: `REG-${slug}-123` } }, 201);
      }
      if (url.includes('/api/v1/events?')) return reply({ data: events, pagination: { offset: 0, limit: 100, total: events.length } });
      if (url.includes('/api/v1/members?')) return reply({ data: [], pagination: { offset: 0, limit: 100, total: 0 } });
      if (url.includes('/api/v1/gallery/categories')) return reply({ data: [] });
      if (url.includes('/api/v1/gallery?')) {
        const requestUrl = new URL(url, window.location.origin);
        const category = requestUrl.searchParams.get('category');
        const offset = Number(requestUrl.searchParams.get('offset')) || 0;
        if (category === 'summer-workshop') return reply({
          data: offset === 0
            ? [{ slug: 'workshop-photo', type: 'photo', title: 'Summer Business Workshop highlights', media_url: '/assets/workshop-gallery.jpg', category: 'summer-workshop' }]
            : [{ slug: 'workshop-video', type: 'video', title: 'Summer Business Workshop recording', media_url: '/media/workshop-video.mp4', category: 'summer-workshop' }],
          pagination: { offset, limit: 30, total: 2 },
        });
        return reply({
          data: [{ slug: 'workshop-photo', type: 'photo', title: 'Summer Business Workshop highlights', media_url: '/assets/workshop-gallery.jpg', category: 'summer-workshop' }],
          pagination: { offset: 0, limit: 30, total: 1 },
        });
      }
      if (url.includes('/api/v1/announcements/categories')) return reply({ data: [] });
      if (url.includes('/api/v1/announcements?')) return reply({ data: [], pagination: { offset: 0, limit: 30, total: 0 } });
      if (url.includes('/api/v1/site-content?')) return reply({ data: [], pagination: { offset: 0, limit: 100, total: 0 } });
      if (url.includes('/api/v1/site-settings')) return reply({ data: {} });
      return originalFetch(input, init);
    };
  });

  await openStandaloneSite(page);
  await page.locator('#site-header nav').getByRole('link', { name: 'Events', exact: true }).click();
  const upcomingCard = page.locator('.standalone-event-card').filter({ hasText: 'Summer Business Workshop' });
  await expect(upcomingCard.locator('.card-kicker')).toHaveText('Workshop');
  const ongoingCard = page.locator('.standalone-event-card').filter({ hasText: 'Current Workshop' });
  await expect(ongoingCard.locator('.standalone-event-status')).toHaveText('Ongoing');
  await expect(ongoingCard.locator('.standalone-event-tags')).toContainText('Ongoing event');
  await expect(ongoingCard.getByRole('button', { name: 'Register Now' })).toHaveCount(1);
  await ongoingCard.getByRole('button', { name: 'Register Now' }).click();
  let registrationDialog = page.getByRole('dialog', { name: 'Register for Current Workshop' });
  await expect(registrationDialog).toBeVisible();
  await registrationDialog.getByLabel('Full name').fill('Current Workshop Attendee');
  await registrationDialog.getByLabel('Email').fill('current@example.edu');
  await registrationDialog.getByLabel('Class').fill('12');
  await registrationDialog.getByLabel('Section').fill('A');
  await registrationDialog.getByLabel('Stream').selectOption('Law');
  await registrationDialog.getByRole('button', { name: 'Submit registration' }).click();
  await expect(registrationDialog.getByText(/REG-current-workshop-123/)).toBeVisible();
  const ongoingPayloads = JSON.parse((await page.locator('html').getAttribute('data-registration-payloads')) || '{}');
  expect(ongoingPayloads['current-workshop']).toMatchObject({
    full_name: 'Current Workshop Attendee', email: 'current@example.edu', class: '12', section: 'A', stream: 'Law',
  });
  await page.locator('#event-registration-close').click();
  await page.locator('[data-event-filter="ongoing"]').click();
  await expect(page.locator('#events-grid .standalone-event-card')).toHaveCount(1);
  await expect(page.locator('#events-grid')).toContainText('Current Workshop');
  await page.locator('[data-event-filter="all"]').click();
  await expect(upcomingCard).toContainText('2030-7-21');
  await expect(upcomingCard).toContainText('10:00 AM');
  await expect(upcomingCard).toContainText('Online');
  const eventGridLayout = await page.locator('#events-grid').evaluate(element => getComputedStyle(element).display);
  expect(eventGridLayout).toBe('grid');
  const desktopColumnCount = await page.locator('#events-grid').evaluate(element => getComputedStyle(element).gridTemplateColumns.split(' ').length);
  expect(desktopColumnCount).toBe(2);
  await expect.poll(() => page.locator('.standalone-event-filters').evaluate(element => getComputedStyle(element).justifyContent))
    .toMatch(/^(flex-end|flow-end)$/);
  const bannerDimensions = await upcomingCard.locator('.standalone-event-card-banner').evaluate(element => {
    const bounds = element.getBoundingClientRect();
    const image = element.querySelector('img')?.getBoundingClientRect();
    return {
      ratio: bounds.width / bounds.height,
      imageWidth: image?.width ?? 0,
      imageHeight: image?.height ?? 0,
      bannerWidth: bounds.width,
      bannerHeight: bounds.height,
      overflow: getComputedStyle(element).overflow,
    };
  });
  expect(bannerDimensions.ratio).toBeCloseTo(3, 1);
  expect(bannerDimensions.imageWidth).toBeCloseTo(bannerDimensions.bannerWidth, 0);
  expect(bannerDimensions.imageHeight).toBeCloseTo(bannerDimensions.bannerHeight, 0);
  expect(bannerDimensions.overflow).toBe('hidden');
  await expect(upcomingCard.locator('.standalone-event-card-banner img')).toHaveCSS('object-fit', 'cover');
  await expect(upcomingCard.locator('.standalone-event-card-banner img')).toHaveCSS('object-position', '50% 50%');
  await page.setViewportSize({ width: 390, height: 844 });
  const mobileColumnCount = await page.locator('#events-grid').evaluate(element => getComputedStyle(element).gridTemplateColumns.split(' ').length);
  expect(mobileColumnCount).toBe(1);
  const mobileBannerRatio = await upcomingCard.locator('.standalone-event-card-banner').evaluate(element => {
    const bounds = element.getBoundingClientRect();
    return bounds.width / bounds.height;
  });
  expect(mobileBannerRatio).toBeCloseTo(16 / 7, 1);
  await page.setViewportSize({ width: 1280, height: 900 });
  const eventMetadataRow = upcomingCard.locator('.standalone-event-metadata p').first();
  await expect(eventMetadataRow).toHaveCSS('display', 'flex');
  await expect(eventMetadataRow).toHaveCSS('flex-direction', 'row');
  await expect(eventMetadataRow).toHaveCSS('align-items', 'center');
  await expect(eventMetadataRow).toHaveCSS('gap', '8px');
  const eventMetadataIcon = upcomingCard.locator('.standalone-event-metadata svg').first();
  await expect(eventMetadataIcon).toHaveCSS('width', '16px');
  await expect(eventMetadataIcon).toHaveCSS('height', '16px');
  const pastCard = page.locator('.standalone-event-card').filter({ hasText: 'Last Year’s Seminar' });
  await expect(pastCard).toBeVisible();
  await expect(pastCard.locator('.standalone-event-card-banner')).toHaveCSS('position', 'relative');
  await expect(pastCard.locator('.standalone-event-status')).toHaveText('PAST');
  await expect(pastCard.locator('.standalone-event-status')).toHaveCSS('position', 'absolute');
  await expect(pastCard.locator('.standalone-event-status')).toHaveCSS('top', '12px');
  await expect(pastCard.locator('.standalone-event-status')).toHaveCSS('right', '12px');
  await expect(pastCard.locator('.standalone-event-status')).toHaveCSS('background-color', 'rgba(15, 23, 42, 0.82)');
  await expect(pastCard.locator('.standalone-event-tags')).toHaveCount(0);

  await page.setViewportSize({ width: 390, height: 844 });
  await upcomingCard.getByRole('button', { name: 'Register Now' }).click();
  registrationDialog = page.getByRole('dialog', { name: 'Register for Summer Business Workshop' });
  await expect(registrationDialog).toBeVisible();
  const mobileDialogBounds = await registrationDialog.boundingBox();
  expect(mobileDialogBounds).not.toBeNull();
  expect(Math.abs((mobileDialogBounds!.x + mobileDialogBounds!.width / 2) - 195)).toBeLessThan(2);
  expect(mobileDialogBounds!.x).toBeGreaterThanOrEqual(15);
  expect(mobileDialogBounds!.x + mobileDialogBounds!.width).toBeLessThanOrEqual(375);
  await registrationDialog.getByRole('button', { name: 'Close event registration' }).click();

  await upcomingCard.getByRole('button', { name: 'Summer Business Workshop', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'About the Event' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Event Gallery' })).toBeVisible();
  await expect(page.locator('.standalone-event-gallery')).toContainText('Summer Business Workshop highlights');
  await page.getByRole('button', { name: 'Load more event media' }).click();
  await expect(page.locator('.standalone-event-gallery video')).toHaveAttribute('src', '/media/workshop-video.mp4');
  await expect(page.locator('.standalone-event-detail-columns')).toContainText('2030-7-21');
  await expect(page.locator('.standalone-event-detail-columns')).toContainText('Online');
  await expect(page.locator('.standalone-event-detail-columns')).toHaveCSS('display', 'grid');
  await expect(page.locator('.standalone-event-detail-banner img')).toHaveCSS('object-fit', 'cover');
  await expect(page.locator('.standalone-event-details-panel .standalone-event-metadata svg').first()).toHaveCSS('width', '16px');

  await page.locator('.standalone-event-details-panel').getByRole('button', { name: 'Register Now' }).click();
  registrationDialog = page.getByRole('dialog', { name: 'Register for Summer Business Workshop' });
  await registrationDialog.getByLabel('Full name').fill('Standalone Attendee');
  await registrationDialog.locator('#event-registration-email').fill('standalone@example.edu');
  await registrationDialog.getByLabel('Class').fill('11');
  await registrationDialog.getByLabel('Section').fill('B');
  await registrationDialog.getByLabel('Stream').selectOption('Humanities');
  await expect(registrationDialog.getByRole('button', { name: 'Send verification code' })).toHaveCount(0);
  await expect(registrationDialog.getByLabel('Six-digit email code')).toHaveCount(0);
  await expect(registrationDialog.getByRole('button', { name: 'Submit registration' })).toBeVisible();
  await registrationDialog.getByRole('button', { name: 'Submit registration' }).click();
  await expect(registrationDialog.getByText(/REG-summer-workshop-123/)).toBeVisible();
  const registrationPayloads = JSON.parse((await page.locator('html').getAttribute('data-registration-payloads')) || '{}');
  expect(registrationPayloads['summer-workshop']).toMatchObject({
    full_name: 'Standalone Attendee', email: 'standalone@example.edu', class: '11', section: 'B', stream: 'Humanities',
  });
  expect(registrationPayloads['summer-workshop']).not.toHaveProperty('verification_token');
});

test('React event detail loads paginated photos and video media', async ({ page }) => {
  await page.route(url => url.pathname === '/api/v1/site-settings', route => route.fulfill({
    status: 200, contentType: 'application/json', body: JSON.stringify({ data: {} }),
  }));
  await page.route(url => url.pathname === '/api/v1/site-content', route => route.fulfill({
    status: 200, contentType: 'application/json', body: JSON.stringify({ data: [], pagination: { offset: 0, limit: 100, total: 0 } }),
  }));
  await page.route(url => url.pathname === '/api/v1/events/summer-workshop', route => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({ data: {
      slug: 'summer-workshop', title: 'Summer Business Workshop', description: 'A practical workshop.',
      starts_at: '2030-07-21T09:00:00Z', location: 'Campus', category: 'past', registration_open: false,
    } }),
  }));
  await page.route(url => url.pathname === '/api/v1/gallery', route => {
    const requestUrl = new URL(route.request().url());
    const offset = Number(requestUrl.searchParams.get('offset')) || 0;
    return route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        data: offset === 0
          ? [{ slug: 'workshop-photo', type: 'photo', title: 'Workshop photo', media_url: '/media/workshop.jpg', category: 'summer-workshop' }]
          : [{ slug: 'workshop-video', type: 'video', title: 'Workshop video', media_url: '/media/workshop.mp4', category: 'summer-workshop' }],
        pagination: { offset, limit: 100, total: 2 },
      }),
    });
  });

  await page.goto('/events/summer-workshop');
  await expect(page.locator('.event-gallery-grid')).toContainText('Workshop photo');
  await page.getByRole('button', { name: 'Load more event media' }).click();
  await expect(page.locator('.event-gallery-grid video')).toHaveAttribute('src', '/media/workshop.mp4');
});

test('standalone events page does not restore example events when the API is unavailable', async ({ page }) => {
  await page.addInitScript(() => {
    const originalFetch = window.fetch.bind(window);
    window.fetch = async (input, init) => {
      const url = typeof input === 'string' ? input : input instanceof Request ? input.url : input.href;
      if (url.includes('/api/v1/events?')) {
        return new Response('Unavailable', { status: 503 });
      }
      return originalFetch(input, init);
    };
  });
  await openStandaloneSite(page);
  await page.locator('#site-header nav').getByRole('link', { name: 'Events', exact: true }).click();

  const eventGrid = page.locator('#events-grid');
  await expect(eventGrid).toContainText('Shark Tank');
  await expect(eventGrid).not.toContainText(
    /Annual Community Blood Donation|Youth Leadership & Career Bootcamp|Green City Tree Plantation Drive|Winter Warmth Blanket Distribution/,
  );
});

test('standalone event deep links open the selected event detail', async ({ page }) => {
  await mockStandalonePublicApi(page, [{
    slug: 'deep-link-event', title: 'Deep Link Event', description: 'Event details from the public API.',
    starts_at: '2030-07-21T09:00:00Z', ends_at: null, time_label: '10:00 AM', location: 'CCRC Campus',
    image_url: null, registration_open: false, category: 'upcoming', event_category: 'Workshop',
  }]);
  await openStandaloneSite(page, '/events/deep-link-event');

  await expect(page.getByRole('heading', { name: 'Deep Link Event', level: 1 })).toBeVisible();
  await expect(page.locator('.standalone-event-detail-container')).toContainText('Event details from the public API.');
});

test('standalone news deep links load the selected published announcement', async ({ page }) => {
  await mockStandalonePublicApi(page, [], {
    slug: 'deep-link-announcement', title: 'Deep Link Announcement', category: 'Club News',
    summary: 'Announcement summary.', body: 'Full published announcement body.', published_at: '2026-12-24T00:00:00Z',
    is_featured: false,
  });
  await openStandaloneSite(page, '/news/deep-link-announcement');

  await expect(page.getByRole('heading', { name: 'Deep Link Announcement', level: 3 })).toBeVisible();
  await expect(page.locator('#announcement-detail-content')).toContainText('Full published announcement body.');
  await page.getByRole('link', { name: '← Back to News' }).click();
  await expect(page.locator('#news')).toBeVisible();
});

test('standalone member fallback follows the committee hierarchy when the API is unavailable', async ({ page }) => {
  await page.addInitScript(() => {
    const originalFetch = window.fetch.bind(window);
    window.fetch = async (input, init) => {
      const url = typeof input === 'string' ? input : input instanceof Request ? input.url : input.href;
      if (url.includes('/api/v1/')) return new Response('Unavailable', { status: 503 });
      return originalFetch(input, init);
    };
  });
  await openStandaloneSite(page);
  await page.locator('#site-header nav').getByRole('link', { name: 'Members', exact: true }).click();

  await expect(page.locator('#members-grid .member-role')).toHaveText([
    'President', 'Club Executive Director', 'Vice President', 'Secretary', 'Treasurer', 'Program Incharge',
    'Coordinator', 'IT Head', 'IT Head', 'Content Creator', 'Content Creator', 'Communication Incharge',
  ]);
});

test('public member directory switches between BS-year rosters', async ({ page }) => {
  await page.addInitScript(() => {
    const originalFetch = window.fetch.bind(window);
    const reply = (data: unknown) => new Response(JSON.stringify({ data, pagination: { offset: 0, limit: 100, total: Array.isArray(data) ? data.length : 0 } }), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    });
    window.fetch = async (input, init) => {
      const url = typeof input === 'string' ? input : input instanceof Request ? input.url : input.href;
      if (url.includes('/api/v1/member-years')) return reply({ years: [2083, 2082, 2081], active_year: 2083 });
      if (url.includes('/api/v1/members?')) {
        const year = new URL(url, window.location.origin).searchParams.get('bs_year');
        return reply(year === '2083' ? [{
          slug: 'future-president', full_name: 'Future President', position: 'President', photo_url: '/assets/group.jpeg',
        }] : [{
          slug: 'current-president', full_name: 'Current President', position: 'President', photo_url: '/assets/group.jpeg',
        }]);
      }
      if (url.includes('/api/v1/events?')) return reply([]);
      return originalFetch(input, init);
    };
  });
  await openStandaloneSite(page);
  await page.locator('#site-header nav').getByRole('link', { name: 'Members', exact: true }).click();
  const yearSelect = page.getByLabel('Filter members by BS year');
  await expect(yearSelect).toHaveValue('2083');
  await expect(page.locator('#members-grid')).toContainText('Future President');
  await yearSelect.selectOption('2082');
  await expect(page.locator('#members-grid')).toContainText('Current President');
  await expect(page.locator('#members-grid')).not.toContainText('Future President');
});

test('React committee page switches between BS-year rosters', async ({ page }) => {
  await page.route(url => url.pathname === '/api/v1/member-years', route => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({ data: { years: [2083, 2082], active_year: 2083 } }),
  }));
  await page.route(url => url.pathname === '/api/v1/members', route => {
    const year = new URL(route.request().url()).searchParams.get('bs_year');
    const member = year === '2083'
      ? { slug: 'future-committee', full_name: 'Future Committee Member', position: 'Treasurer' }
      : { slug: 'current-committee', full_name: 'Current Committee Member', position: 'President' };
    return route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ data: [member], pagination: { offset: 0, limit: 100, total: 1 } }),
    });
  });
  await page.goto('/committee');
  const yearSelect = page.getByLabel('View committee year (BS)');
  await expect(yearSelect).toHaveValue('2083');
  await expect(page.locator('.member-grid')).toContainText('Future Committee Member');
  await yearSelect.selectOption('2082');
  await expect(page.locator('.member-grid')).toContainText('Current Committee Member');
  await expect(page.locator('.member-grid')).not.toContainText('Future Committee Member');
});

test('technology directory includes all entries and filters by category', async ({ page }) => {
  await page.goto('/technology');
  await expect(page.getByRole('heading', { name: 'Technology Stack & Engineering Hub' })).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText('50', { exact: true })).toBeVisible();
  await page.getByLabel('Search technologies').fill('Python');
  await expect(page.getByRole('heading', { name: 'Python', exact: true })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Rust', exact: true })).toHaveCount(0);
  await page.getByRole('button', { name: /Python/ }).click();
  await expect(page.getByRole('dialog')).toContainText('Official documentation');
});

test('membership application reports the server reference after successful submission', async ({ page }) => {
  let submittedApplication: Record<string, unknown> | null = null;
  await page.route('**/api/v1/applications', async (route) => {
    submittedApplication = route.request().postDataJSON();
    await route.fulfill({
      status: 201, contentType: 'application/json', body: JSON.stringify({ data: { application_id: 'APP-test-123' } }),
    });
  });
  await page.goto('/join');
  await page.getByLabel('Full name').fill('Test Applicant');
  await page.getByLabel('Email', { exact: true }).fill('applicant@example.edu');
  const applicationForm = page.locator('.application-form');
  await page.getByLabel('I agree that CCRC EBS may use this information to review and respond to my application.').check();
  await page.getByRole('button', { name: 'Submit application' }).click();
  await expect(applicationForm.getByText(/APP-test-123/)).toBeVisible();
  expect(submittedApplication).not.toBeNull();
  expect(submittedApplication).not.toHaveProperty('verification_token');
});

test('membership form shows an inline invalid email message', async ({ page }) => {
  await page.goto('/join');
  const email = page.locator('.application-form input[type="email"]');
  await email.fill('not-an-email');
  await email.blur();
  await expect(page.getByText('Please enter a valid email address.')).toBeVisible();
  await email.fill('person@custom-club-domain.example');
  await email.blur();
  await expect(page.getByText('Please enter a valid email address.')).toHaveCount(0);
});

test('contact form displays the stored message reference', async ({ page }) => {
  let submittedContact: Record<string, unknown> | null = null;
  await page.route('**/api/v1/contact/challenge', async (route) => route.fulfill({
    status: 200, contentType: 'application/json', body: JSON.stringify({ data: { submit_token: 'test-contact-challenge-token' } }),
  }));
  await page.route('**/api/v1/contact', async (route) => {
    submittedContact = route.request().postDataJSON() as Record<string, unknown>;
    await route.fulfill({
      status: 201, contentType: 'application/json', body: JSON.stringify({ data: { reference_id: 'MSG-test-123' } }),
    });
  });
  await page.goto('/contact');
  await expect(page.locator('.form-card input[name="website"]')).toHaveAttribute('readonly', '');
  await page.getByLabel('Full name').fill('Test Contact');
  await page.getByLabel('Email', { exact: true }).fill('contact@example.edu');
  await page.getByLabel('Subject').fill('A question');
  await page.getByLabel('Message').fill('I would like to learn more about the society.');
  await page.getByRole('button', { name: 'Send message' }).click();
  await expect(page.getByRole('status')).toContainText('MSG-test-123');
  expect(submittedContact).not.toHaveProperty('verification_token');
  expect(submittedContact).toHaveProperty('submit_token', 'test-contact-challenge-token');
});

test('contact form displays inline server validation errors without a reference', async ({ page }) => {
  await page.route('**/api/v1/contact/challenge', async (route) => route.fulfill({
    status: 200, contentType: 'application/json', body: JSON.stringify({ data: { submit_token: 'test-contact-challenge-token' } }),
  }));
  await page.route('**/api/v1/contact', async (route) => route.fulfill({
    status: 422, contentType: 'application/json', body: JSON.stringify({ detail: { field: 'email', message: 'Please enter a valid email address.' } }),
  }));
  await page.goto('/contact');
  await page.getByLabel('Full name').fill('Test Contact');
  await page.getByLabel('Email', { exact: true }).fill('contact@invalid.example');
  await page.getByLabel('Subject').fill('A question');
  await page.getByLabel('Message').fill('I would like to learn more about the society.');
  await page.getByRole('button', { name: 'Send message' }).click();
  await expect(page.getByRole('alert').filter({ hasText: 'Please enter a valid email address.' }).first()).toBeVisible();
  await expect(page.getByRole('alert').filter({ hasText: 'Please correct the highlighted fields and try again.' })).toBeVisible();
  await expect(page.getByText(/Reference:/)).toHaveCount(0);
});

test('contact form submits with anti-abuse protection and without an email code', async ({ page }) => {
  let submitted = false;
  await page.route('**/api/v1/contact/challenge', route => route.fulfill({
    status: 200, contentType: 'application/json', body: JSON.stringify({ data: { submit_token: 'test-contact-challenge-token' } }),
  }));
  await page.route('**/api/v1/contact', route => {
    submitted = true;
    return route.fulfill({ status: 201, contentType: 'application/json', body: JSON.stringify({ data: { reference_id: 'MSG-should-not-submit' } }) });
  });
  await page.goto('/contact');
  await page.getByLabel('Full name').fill('Test Contact');
  await page.getByLabel('Email', { exact: true }).fill('contact@example.edu');
  await page.getByLabel('Subject').fill('A question');
  await page.getByLabel('Message').fill('I would like to learn more about the society.');
  await expect(page.getByRole('button', { name: 'Send verification code' })).toHaveCount(0);
  await page.getByRole('button', { name: 'Send message' }).click();
  await expect(page.getByRole('status')).toContainText('MSG-should-not-submit');
  expect(submitted).toBe(true);
});

test('event registration displays a server confirmation reference', async ({ page }) => {
  let eventGalleryCategory: string | null = null;
  let eventGalleryType: string | null = null;
  await page.route('**/api/v1/events/leadership-day', async (route) => route.fulfill({
    status: 200, contentType: 'application/json', body: JSON.stringify({ data: {
      slug: 'leadership-day', title: 'Student Leadership Day', description: 'A practical workshop for students.',
      starts_at: '2027-02-10T10:00:00Z', event_category: 'Workshop', location: 'CCRC Campus', time_label: '10:00 AM', registration_open: true,
      remaining_capacity: 25, category: 'upcoming', status: 'published', image_url: '/assets/leadership-day.jpg',
    } }),
  }));
  await page.route((url) => url.pathname === '/api/v1/gallery', async (route) => {
    const query = new URL(route.request().url()).searchParams;
    eventGalleryCategory = query.get('category');
    eventGalleryType = query.get('type');
    const items = [
      { slug: 'leadership-day-photo', type: 'photo', title: 'Student Leadership Day highlights', media_url: '/assets/leadership-day-gallery.jpg', category: 'leadership-day' },
      { slug: 'leadership-day-video', type: 'video', title: 'Student Leadership Day recording', media_url: '/media/leadership-day.mp4', category: 'leadership-day' },
      { slug: 'unrelated-photo', type: 'photo', title: 'Other event', media_url: '/assets/other-event.jpg', category: 'other-event' },
    ].filter((item) => item.category === eventGalleryCategory);
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ data: items, pagination: { offset: 0, limit: 100, total: items.length } }),
    });
  });
  let registrationPayload: Record<string, unknown> | undefined;
  await page.route('**/api/v1/events/leadership-day/register', async route => {
    registrationPayload = route.request().postDataJSON() as Record<string, unknown>;
    return route.fulfill({
      status: 201, contentType: 'application/json', body: JSON.stringify({ data: { reference_id: 'REG-test-123' } }),
    });
  });
  await page.goto('/events/leadership-day');
  await expect(page.getByRole('link', { name: '← Back to Events' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Student Leadership Day', level: 1 })).toBeVisible();
  await expect(page.locator('.event-detail-tags')).toContainText('Workshop');
  await expect(page.getByRole('img', { name: 'Student Leadership Day banner' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'About the Event' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Event Gallery' })).toBeVisible();
  await expect.poll(() => eventGalleryCategory).toBe('leadership-day');
  expect(eventGalleryType).toBeNull();
  await expect(page.locator('.event-gallery-grid')).toContainText('Student Leadership Day highlights');
  await expect(page.locator('.event-gallery-grid video')).toHaveAttribute('src', '/media/leadership-day.mp4');
  await expect(page.locator('.event-gallery-grid')).not.toContainText('Other event');
  await expect(page.getByRole('heading', { name: 'Event Details' })).toBeVisible();
  await expect(page.locator('.event-details-panel .event-metadata')).toContainText('2027-2-10');
  await page.getByRole('button', { name: 'Register Now' }).click();
  const registrationDialog = page.getByRole('dialog', { name: 'Register for Student Leadership Day' });
  await registrationDialog.getByLabel('Full name').fill('Event Attendee');
  await registrationDialog.getByLabel('Email', { exact: true }).fill('attendee@example.edu');
  await registrationDialog.getByLabel('Class').fill('12');
  await registrationDialog.getByLabel('Section').fill('A');
  await registrationDialog.getByLabel('Stream').selectOption('Science');
  await expect(registrationDialog.getByRole('button', { name: 'Send verification code' })).toHaveCount(0);
  await expect(registrationDialog.getByLabel('Six-digit email code')).toHaveCount(0);
  await registrationDialog.getByRole('button', { name: 'Submit registration' }).click();
  await expect(registrationDialog.getByText(/REG-test-123/)).toBeVisible();
  expect(registrationPayload).toMatchObject({ full_name: 'Event Attendee', email: 'attendee@example.edu', class: '12', section: 'A', stream: 'Science' });
  expect(registrationPayload).not.toHaveProperty('verification_token');
});

test('mobile menu can open and navigate', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  const menu = page.getByRole('button', { name: 'Menu' });
  await expect(menu).toBeVisible();
  await expect(page.getByRole('navigation', { name: 'Main navigation' })).toBeHidden();
  await menu.click();
  const navigation = page.getByRole('navigation', { name: 'Main navigation' });
  await expect(navigation).toBeVisible();
  await expect(navigation.getByRole('link')).toHaveCount(7);
  expect(await navigation.getByRole('link', { name: 'Events', exact: true }).evaluate(element => element.getBoundingClientRect().height)).toBeGreaterThanOrEqual(44);
  await navigation.getByRole('link', { name: 'Events', exact: true }).click();
  await expect(page).toHaveURL(/\/events$/);
  await expect(page.getByRole('heading', { name: 'Running & Upcoming' })).toBeVisible();
});

test('standalone navigation creates history and Back/Forward restore sections', async ({ page }) => {
  await page.route('https://fonts.googleapis.com/**', route => route.abort());
  await page.route('https://fonts.gstatic.com/**', route => route.abort());
  await openStandaloneSite(page);
  await page.locator('#site-header nav').getByRole('link', { name: 'Events', exact: true }).click();
  await expect(page).toHaveURL(/#events$/);
  await page.locator('#site-header nav').getByRole('link', { name: 'Gallery', exact: true }).click();
  await expect(page).toHaveURL(/#gallery$/);
  await page.goBack();
  await expect(page).toHaveURL(/#events$/);
  await expect(page.locator('#events')).toBeVisible();
  await page.goForward();
  await expect(page).toHaveURL(/#gallery$/);
  await expect(page.locator('#gallery')).toBeVisible();
  await page.reload();
  await expect(page.locator('#gallery')).toBeVisible();
});

test('standalone site collapses mobile navigation and fits narrow viewports', async ({ page }) => {
  await page.route('https://fonts.googleapis.com/**', route => route.abort());
  await page.route('https://fonts.gstatic.com/**', route => route.abort());
  await page.setViewportSize({ width: 320, height: 740 });
  await openStandaloneSite(page);

  const menuButton = page.getByRole('button', { name: 'Toggle navigation menu' });
  const mobileMenu = page.locator('#mobile-menu');
  await expect(menuButton).toBeVisible();
  await expect(mobileMenu).toBeHidden();
  expect(await menuButton.evaluate(element => element.getBoundingClientRect().height)).toBeGreaterThanOrEqual(44);

  for (const width of [320, 375, 390, 768, 1024, 1440]) {
    await page.setViewportSize({ width, height: 844 });
    const overflow = await page.evaluate(() => Array.from(document.querySelectorAll('body *')).flatMap(element => {
      const rect = element.getBoundingClientRect();
      return rect.right > window.innerWidth + 1 && rect.left < window.innerWidth && rect.bottom > 0 && rect.top < window.innerHeight
        ? [`${element.tagName.toLowerCase()}${element.id ? `#${element.id}` : ''}${typeof element.className === 'string' && element.className ? `.${element.className.trim().replace(/\s+/g, '.')}` : ''}: ${Math.round(rect.left)}..${Math.round(rect.right)}`]
        : [];
    }));
    expect(overflow, `Standalone homepage elements overflow at ${width}px`).toEqual([]);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth), `Standalone document overflows at ${width}px`).toBe(true);
  }

  await page.setViewportSize({ width: 390, height: 844 });
  await menuButton.click();
  await expect(mobileMenu).toBeVisible();
  expect(await mobileMenu.getByRole('link', { name: 'About', exact: true }).evaluate(element => element.getBoundingClientRect().height)).toBeGreaterThanOrEqual(44);
  await mobileMenu.getByRole('link', { name: 'Events', exact: true }).click();
  await expect(page.locator('#events')).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
});

test('React public routes fit phone, tablet, and desktop viewports', async ({ page }) => {
  for (const path of ['/about', '/events', '/join', '/contact', '/gallery']) {
    await page.goto(path);
    await expect(page.locator('#main-content')).toBeVisible();
    for (const width of [320, 390, 768, 1024, 1440]) {
      await page.setViewportSize({ width, height: 844 });
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth), `${path} overflows at ${width}px`).toBe(true);
    }
  }
});
