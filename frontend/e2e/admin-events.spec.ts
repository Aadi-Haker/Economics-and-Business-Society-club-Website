import { readFile } from 'node:fs/promises';
import { expect, test } from '@playwright/test';

test('admin can filter events by upcoming or past date', async ({ page }) => {
  const adminHtml = await readFile(new URL('../../admin/index.html', import.meta.url), 'utf8');
  const adminScript = await readFile(new URL('../../admin/admin.js', import.meta.url), 'utf8');
  const now = Date.now();
  const events = [
    {
      slug: 'upcoming-forum', title: 'Upcoming Forum', starts_at: new Date(now + 86_400_000).toISOString(),
      location: 'Campus', registered_count: 0, capacity: null, status: 'published'
    },
    {
      slug: 'past-workshop', title: 'Past Workshop', starts_at: new Date(now - 86_400_000).toISOString(),
      location: 'Campus', registered_count: 0, capacity: null, status: 'published'
    }
  ];

  await page.route('**/admin/', route => route.fulfill({ contentType: 'text/html', body: adminHtml }));
  await page.route('**/admin/admin.js', route => route.fulfill({ contentType: 'text/javascript', body: adminScript }));
  await page.route('**/admin/admin-analytics.js', route => route.fulfill({ contentType: 'text/javascript', body: '' }));
  await page.route('**/api/v1/**', async route => {
    const path = new URL(route.request().url()).pathname;
    let data: unknown = [];
    let pagination: { total: number; offset: number; limit: number } | undefined;
    if (path === '/api/v1/auth/csrf') data = { csrf_token: 'test-csrf' };
    else if (path === '/api/v1/auth/login') {
      data = { csrf_token: 'test-csrf', user: { email: 'editor@example.edu', role: 'editor', permissions: ['events:manage', 'events:read', 'gallery:manage', 'announcements:manage', 'site_content:manage'] } };
    } else if (path === '/api/v1/admin/events') {
      const period = new URL(route.request().url()).searchParams.get('period');
      data = period === 'upcoming' ? events.filter(event => Date.parse(event.starts_at) >= Date.now())
        : period === 'past' ? events.filter(event => Date.parse(event.starts_at) < Date.now()) : events;
      pagination = { total: data.length, offset: 0, limit: 100 };
    } else if (path === '/api/v1/admin/gallery' || path === '/api/v1/admin/announcements' || path === '/api/v1/admin/site-content') {
      pagination = { total: 0, offset: 0, limit: 100 };
    }
    await route.fulfill({
      contentType: 'application/json',
      body: JSON.stringify({ data, ...(pagination ? { pagination } : {}) })
    });
  });

  await page.goto('/admin/');
  await page.getByLabel('User ID', { exact: true }).fill('editor2026');
  await page.getByLabel('Password', { exact: true }).fill('test-password');
  await page.getByRole('button', { name: 'Sign in' }).click();

  const eventRows = page.locator('#records-body');
  const filter = page.getByLabel('Show events');
  await expect(eventRows).toContainText('Upcoming Forum');
  await expect(eventRows).toContainText('Past Workshop');

  await filter.selectOption('upcoming');
  await expect(eventRows).toContainText('Upcoming Forum');
  await expect(eventRows).not.toContainText('Past Workshop');

  await filter.selectOption('past');
  await expect(eventRows).toContainText('Past Workshop');
  await expect(eventRows).not.toContainText('Upcoming Forum');
});

test('administrator can clearly see and confirm event deletion', async ({ page }) => {
  const adminHtml = await readFile(new URL('../../admin/index.html', import.meta.url), 'utf8');
  const adminScript = await readFile(new URL('../../admin/admin.js', import.meta.url), 'utf8');
  const events = [{
    slug: 'annual-forum', title: 'Annual Forum', starts_at: new Date(Date.now() + 86_400_000).toISOString(),
    location: 'Campus Hall', registered_count: 0, capacity: null, status: 'published', approval_status: 'approved',
  }];

  await page.route('**/admin/', route => route.fulfill({ contentType: 'text/html', body: adminHtml }));
  await page.route('**/admin/admin.js', route => route.fulfill({ contentType: 'text/javascript', body: adminScript }));
  await page.route('**/admin/admin-analytics.js', route => route.fulfill({ contentType: 'text/javascript', body: '' }));
  await page.route('**/api/v1/**', async route => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    let data: unknown = [];
    let pagination: { total: number; offset: number; limit: number } | undefined;
    if (path === '/api/v1/auth/csrf') data = { csrf_token: 'test-csrf' };
    else if (path === '/api/v1/auth/login') {
      data = { csrf_token: 'test-csrf', user: {
        email: 'admin@example.edu', role: 'administrator', permissions: ['events:manage', 'events:read', 'events:delete'],
      } };
    } else if (path === '/api/v1/admin/events' && request.method() === 'GET') {
      data = events;
      pagination = { total: events.length, offset: 0, limit: 100 };
    } else if (path === '/api/v1/admin/events/annual-forum' && request.method() === 'DELETE') {
      events.splice(0, 1);
      data = { slug: 'annual-forum', deleted: true };
    } else if (path === '/api/v1/admin/gallery' || path === '/api/v1/admin/announcements' || path === '/api/v1/admin/site-content') {
      pagination = { total: 0, offset: 0, limit: 100 };
    }
    await route.fulfill({
      contentType: 'application/json',
      body: JSON.stringify({ data, ...(pagination ? { pagination } : {}) }),
    });
  });

  await page.goto('/admin/');
  await page.getByLabel('User ID', { exact: true }).fill('admin2026');
  await page.getByLabel('Password', { exact: true }).fill('test-password');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.getByRole('button', { name: 'Events', exact: true }).click();

  const deleteButton = page.getByRole('button', { name: 'Delete', exact: true });
  await expect(deleteButton).toBeVisible();
  await expect(deleteButton).toBeEnabled();
  await expect(deleteButton).toHaveCSS('background-color', 'rgb(166, 27, 27)');
  page.once('dialog', dialog => {
    expect(dialog.message()).toContain('Annual Forum');
    expect(dialog.message()).toContain('registrations will remain');
    return dialog.accept();
  });
  await deleteButton.click();

  await expect(page.locator('#records-body')).toContainText('No events are available.');
  await expect(page.locator('#dashboard-message')).toContainText('Event deleted. Its registration history has been retained.');
});

test('admin can save an event with an empty description', async ({ page }) => {
  const adminHtml = await readFile(new URL('../../admin/index.html', import.meta.url), 'utf8');
  const adminScript = await readFile(new URL('../../admin/admin.js', import.meta.url), 'utf8');
  let savedDescription: string | undefined;

  await page.route('**/admin/', route => route.fulfill({ contentType: 'text/html', body: adminHtml }));
  await page.route('**/admin/admin.js', route => route.fulfill({ contentType: 'text/javascript', body: adminScript }));
  await page.route('**/admin/admin-analytics.js', route => route.fulfill({ contentType: 'text/javascript', body: '' }));
  await page.route('**/api/v1/**', async route => {
    const path = new URL(route.request().url()).pathname;
    let data: unknown = [];
    let pagination: { total: number; offset: number; limit: number } | undefined;
    if (path === '/api/v1/auth/csrf') data = { csrf_token: 'test-csrf' };
    else if (path === '/api/v1/auth/login') {
      data = { csrf_token: 'test-csrf', user: { email: 'editor@example.edu', role: 'editor', permissions: ['events:manage', 'events:read', 'gallery:manage', 'announcements:manage', 'site_content:manage'] } };
    } else if (path === '/api/v1/admin/events' && route.request().method() === 'POST') {
      savedDescription = route.request().postDataJSON().description;
      data = { slug: 'event-without-description' };
    } else if (path === '/api/v1/admin/events') {
      pagination = { total: 0, offset: 0, limit: 100 };
    } else if (path === '/api/v1/admin/gallery' || path === '/api/v1/admin/announcements' || path === '/api/v1/admin/site-content') {
      pagination = { total: 0, offset: 0, limit: 100 };
    }
    await route.fulfill({
      contentType: 'application/json',
      body: JSON.stringify({ data, ...(pagination ? { pagination } : {}) })
    });
  });

  await page.goto('/admin/');
  await page.getByLabel('User ID', { exact: true }).fill('editor2026');
  await page.getByLabel('Password', { exact: true }).fill('test-password');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.getByRole('button', { name: 'Create event' }).click();
  await page.locator('#event-title').fill('Event without a description');
  await page.getByLabel('Start date and time').fill('2099-07-21T09:00');
  await page.getByLabel('Location').fill('Campus Hall');
  await page.getByRole('button', { name: 'Save event' }).click();

  await expect.poll(() => savedDescription).toBe('');
  await expect(page.locator('#dashboard-message')).toContainText('Event created.');
});

test('admin can add event gallery photos from the event row', async ({ page }) => {
  const adminHtml = await readFile(new URL('../../admin/index.html', import.meta.url), 'utf8');
  const adminScript = await readFile(new URL('../../admin/admin.js', import.meta.url), 'utf8');
  const events = [{
    slug: 'annual-forum', title: 'Annual Forum', description: 'About the forum',
    starts_at: new Date(Date.now() + 86_400_000).toISOString(), location: 'Campus Hall',
    registered_count: 0, capacity: null, status: 'published', approval_status: 'approved',
  }];
  let savedGalleryItem: Record<string, unknown> | undefined;

  await page.route('**/admin/', route => route.fulfill({ contentType: 'text/html', body: adminHtml }));
  await page.route('**/admin/admin.js', route => route.fulfill({ contentType: 'text/javascript', body: adminScript }));
  await page.route('**/admin/admin-analytics.js', route => route.fulfill({ contentType: 'text/javascript', body: '' }));
  await page.route('**/api/v1/**', async route => {
    const path = new URL(route.request().url()).pathname;
    let data: unknown = [];
    let pagination: { total: number; offset: number; limit: number } | undefined;
    if (path === '/api/v1/auth/csrf') data = { csrf_token: 'test-csrf' };
    else if (path === '/api/v1/auth/login') {
      data = { csrf_token: 'test-csrf', user: { email: 'editor@example.edu', role: 'editor', permissions: ['events:manage', 'events:read', 'gallery:manage'] } };
    } else if (path === '/api/v1/admin/events') {
      data = events;
      pagination = { total: events.length, offset: 0, limit: 100 };
    } else if (path === '/api/v1/admin/gallery' && route.request().method() === 'POST') {
      savedGalleryItem = route.request().postDataJSON();
      data = { slug: 'annual-forum-photo' };
    } else if (path === '/api/v1/admin/gallery/categories') {
      data = [];
    } else if (path === '/api/v1/admin/gallery') {
      pagination = { total: 0, offset: 0, limit: 100 };
    }
    await route.fulfill({
      contentType: 'application/json',
      body: JSON.stringify({ data, ...(pagination ? { pagination } : {}) })
    });
  });

  await page.goto('/admin/');
  await page.getByLabel('User ID', { exact: true }).fill('editor2026');
  await page.getByLabel('Password', { exact: true }).fill('test-password');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.getByRole('button', { name: 'Add photos' }).click();

  await expect(page.getByLabel('Category / event slug')).toHaveValue('annual-forum');
  await page.locator('#gallery-title').fill('Forum welcome');
  await page.locator('#gallery-url').fill('/assets/forum-photo.jpg');
  await page.getByLabel('Publish to public gallery').check();
  await page.getByRole('button', { name: 'Save media' }).click();

  await expect.poll(() => savedGalleryItem?.category).toBe('annual-forum');
  expect(savedGalleryItem?.type).toBe('photo');
  expect(savedGalleryItem?.is_published).toBe(true);
  await expect(page.locator('#dashboard-message')).toContainText('Gallery item created.');
});

test('admin can upload more than ten photos and videos directly from a saved event', async ({ page }) => {
  const adminHtml = await readFile(new URL('../../admin/index.html', import.meta.url), 'utf8');
  const adminScript = await readFile(new URL('../../admin/admin.js', import.meta.url), 'utf8');
  const events = [{
    slug: 'annual-forum', title: 'Annual Forum', description: 'About the forum',
    starts_at: new Date(Date.now() + 86_400_000).toISOString(), location: 'Campus Hall',
    registered_count: 0, capacity: null, status: 'published', approval_status: 'approved',
  }];
  const uploadedMedia: { title: string | null; category: string | null; isPublished: string | null; contentType: string | undefined }[] = [];

  await page.route('**/admin/', route => route.fulfill({ contentType: 'text/html', body: adminHtml }));
  await page.route('**/admin/admin.js', route => route.fulfill({ contentType: 'text/javascript', body: adminScript }));
  await page.route('**/admin/admin-analytics.js', route => route.fulfill({ contentType: 'text/javascript', body: '' }));
  await page.route('**/api/v1/**', async route => {
    const url = new URL(route.request().url());
    const path = url.pathname;
    let data: unknown = [];
    let pagination: { total: number; offset: number; limit: number } | undefined;
    if (path === '/api/v1/auth/csrf') data = { csrf_token: 'test-csrf' };
    else if (path === '/api/v1/auth/login') {
      data = { csrf_token: 'test-csrf', user: { email: 'admin@example.edu', role: 'administrator', permissions: ['events:manage', 'events:read', 'gallery:manage'] } };
    } else if (path === '/api/v1/admin/events') {
      data = events;
      pagination = { total: events.length, offset: 0, limit: 100 };
    } else if (path === '/api/v1/admin/gallery/uploads' && route.request().method() === 'POST') {
      uploadedMedia.push({
        title: url.searchParams.get('title'),
        category: url.searchParams.get('category'),
        isPublished: url.searchParams.get('is_published'),
        contentType: route.request().headers()['content-type'],
      });
      data = { slug: `annual-forum-media-${uploadedMedia.length}` };
    } else if (path === '/api/v1/admin/gallery' || path === '/api/v1/admin/announcements' || path === '/api/v1/admin/site-content') {
      pagination = { total: 0, offset: 0, limit: 100 };
    }
    await route.fulfill({
      status: path === '/api/v1/admin/gallery/uploads' ? 201 : 200,
      contentType: 'application/json',
      body: JSON.stringify({ data, ...(pagination ? { pagination } : {}) }),
    });
  });

  await page.goto('/admin/');
  await page.getByLabel('User ID', { exact: true }).fill('admin2026');
  await page.getByLabel('Password', { exact: true }).fill('test-password');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.getByRole('button', { name: 'Edit' }).click();
  await expect(page.getByRole('group', { name: 'Event Gallery · Memories and moments' })).toBeVisible();
  const selectedFiles = [
    ...Array.from({ length: 11 }, (_, index) => ({
      name: `event_photo_${index + 1}.png`, mimeType: 'image/png', buffer: Buffer.from(`photo-${index + 1}`),
    })),
    { name: 'event-highlights.webm', mimeType: 'video/webm', buffer: Buffer.from('video') },
  ];
  await page.locator('#event-gallery-images').setInputFiles(selectedFiles);
  await page.getByRole('button', { name: 'Upload event media' }).click();

  await expect.poll(() => uploadedMedia).toHaveLength(12);
  expect(uploadedMedia).toEqual([
    ...Array.from({ length: 11 }, (_, index) => ({
      title: `Annual Forum - event photo ${index + 1}`,
      category: 'annual-forum',
      isPublished: 'true',
      contentType: 'image/png',
    })),
    { title: 'Annual Forum - event highlights', category: 'annual-forum', isPublished: 'true', contentType: 'video/webm' },
  ]);
  await expect(page.locator('#event-gallery-message')).toContainText('12 event media items uploaded. They are now visible in the public Event Gallery.');
});

test('admin gallery manager uploads unlimited-count mixed media with progress', async ({ page }) => {
  const adminHtml = await readFile(new URL('../../admin/index.html', import.meta.url), 'utf8');
  const adminScript = await readFile(new URL('../../admin/admin.js', import.meta.url), 'utf8');
  const uploaded: { title: string | null; contentType: string | undefined }[] = [];

  await page.route('**/admin/', route => route.fulfill({ contentType: 'text/html', body: adminHtml }));
  await page.route('**/admin/admin.js', route => route.fulfill({ contentType: 'text/javascript', body: adminScript }));
  await page.route('**/admin/admin-analytics.js', route => route.fulfill({ contentType: 'text/javascript', body: '' }));
  await page.route('**/api/v1/**', async route => {
    const request = route.request();
    const url = new URL(request.url());
    let data: unknown = [];
    let pagination: { total: number; offset: number; limit: number } | undefined;
    if (url.pathname === '/api/v1/auth/csrf') data = { csrf_token: 'test-csrf' };
    else if (url.pathname === '/api/v1/auth/login') {
      data = { csrf_token: 'test-csrf', user: { email: 'editor@example.edu', role: 'editor', permissions: ['gallery:manage'] } };
    } else if (url.pathname === '/api/v1/admin/gallery/uploads' && request.method() === 'POST') {
      uploaded.push({ title: url.searchParams.get('title'), contentType: request.headers()['content-type'] });
      data = { slug: `gallery-media-${uploaded.length}` };
    } else if (url.pathname === '/api/v1/admin/gallery/categories') data = [];
    else if (url.pathname === '/api/v1/admin/gallery') pagination = { total: 0, offset: 0, limit: 50 };
    else if (url.pathname.startsWith('/api/v1/admin/')) pagination = { total: 0, offset: 0, limit: 100 };
    await route.fulfill({
      contentType: 'application/json',
      body: JSON.stringify({ data, ...(pagination ? { pagination } : {}) }),
    });
  });

  await page.goto('/admin/');
  await page.getByLabel('User ID', { exact: true }).fill('editor2026');
  await page.getByLabel('Password', { exact: true }).fill('test-password');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.getByRole('button', { name: 'Gallery', exact: true }).click();
  await page.getByRole('button', { name: 'Add media' }).click();
  await page.locator('#gallery-title').fill('Festival');
  await page.locator('#gallery-category').fill('festival');
  await page.getByLabel('Publish to public gallery').check();
  await page.locator('#gallery-image-file').setInputFiles([
    ...Array.from({ length: 11 }, (_, index) => ({
      name: `festival_photo_${index + 1}.png`, mimeType: 'image/png', buffer: Buffer.from(`photo-${index + 1}`),
    })),
    { name: 'festival_video.mp4', mimeType: 'video/mp4', buffer: Buffer.from('video') },
  ]);
  await page.getByRole('button', { name: 'Save media' }).click();

  await expect.poll(() => uploaded).toHaveLength(12);
  expect(uploaded[0]).toEqual({ title: 'Festival - festival photo 1', contentType: 'image/png' });
  expect(uploaded.at(-1)).toEqual({ title: 'Festival - festival video', contentType: 'video/mp4' });
  await expect(page.locator('#dashboard-message')).toContainText('12 gallery media items uploaded.');
});

test('administrator can delete a photo from the edited event gallery only', async ({ page }) => {
  const adminHtml = await readFile(new URL('../../admin/index.html', import.meta.url), 'utf8');
  const adminScript = await readFile(new URL('../../admin/admin.js', import.meta.url), 'utf8');
  const events = [{
    slug: 'annual-forum', title: 'Annual Forum', description: 'About the forum',
    starts_at: new Date(Date.now() + 86_400_000).toISOString(), location: 'Campus Hall',
    registered_count: 0, capacity: null, status: 'published', approval_status: 'approved',
  }];
  const galleryItems = [
    { slug: 'annual-forum-photo', type: 'photo', title: 'Annual Forum - opening', category: 'annual-forum', is_published: true, media_url: '/media/annual-forum.png' },
    { slug: 'other-event-photo', type: 'photo', title: 'Other event - closing', category: 'other-event', is_published: true, media_url: '/media/other-event.png' },
  ];
  const deletedSlugs: string[] = [];

  await page.route('**/admin/', route => route.fulfill({ contentType: 'text/html', body: adminHtml }));
  await page.route('**/admin/admin.js', route => route.fulfill({ contentType: 'text/javascript', body: adminScript }));
  await page.route('**/admin/admin-analytics.js', route => route.fulfill({ contentType: 'text/javascript', body: '' }));
  await page.route('**/api/v1/**', async route => {
    const url = new URL(route.request().url());
    const path = url.pathname;
    let data: unknown = [];
    let pagination: { total: number; offset: number; limit: number } | undefined;
    if (path === '/api/v1/auth/csrf') data = { csrf_token: 'test-csrf' };
    else if (path === '/api/v1/auth/login') {
      data = { csrf_token: 'test-csrf', user: { email: 'admin@example.edu', role: 'administrator', permissions: ['events:manage', 'events:read', 'gallery:manage'] } };
    } else if (path === '/api/v1/admin/events') {
      data = events;
      pagination = { total: events.length, offset: 0, limit: 100 };
    } else if (path === '/api/v1/admin/gallery' && route.request().method() === 'GET') {
      const category = url.searchParams.get('category');
      const items = galleryItems.filter(item => !deletedSlugs.includes(item.slug) && (!category || item.category === category));
      data = items;
      pagination = { total: items.length, offset: 0, limit: 100 };
    } else if (path.startsWith('/api/v1/admin/gallery/') && route.request().method() === 'DELETE') {
      const slug = path.split('/').at(-1) || '';
      deletedSlugs.push(slug);
      data = { slug, deleted: true };
    }
    await route.fulfill({
      contentType: 'application/json',
      body: JSON.stringify({ data, ...(pagination ? { pagination } : {}) }),
    });
  });

  await page.goto('/admin/');
  await page.getByLabel('User ID', { exact: true }).fill('admin2026');
  await page.getByLabel('Password', { exact: true }).fill('test-password');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.getByRole('button', { name: 'Edit' }).click();

  const eventGallery = page.getByRole('group', { name: 'Event Gallery · Memories and moments' });
  await expect(eventGallery).toContainText('Annual Forum - opening');
  await expect(eventGallery).not.toContainText('Other event - closing');
  page.once('dialog', dialog => dialog.accept());
  await eventGallery.getByRole('button', { name: 'Delete Annual Forum - opening' }).click();

  await expect.poll(() => deletedSlugs).toEqual(['annual-forum-photo']);
  await expect(eventGallery).not.toContainText('Annual Forum - opening');
  await expect(page.locator('#event-gallery-message')).toContainText('Event media deleted.');
});

test('assignment managers can select and assign active Executive Members without account-management access', async ({ page }) => {
  const adminHtml = await readFile(new URL('../../admin/index.html', import.meta.url), 'utf8');
  const adminScript = await readFile(new URL('../../admin/admin.js', import.meta.url), 'utf8');
  const events = [{
    slug: 'annual-forum', title: 'Annual Forum', description: 'About the forum',
    starts_at: new Date(Date.now() + 86_400_000).toISOString(), location: 'Campus Hall',
    registered_count: 0, capacity: null, status: 'published', approval_status: 'approved',
  }];
  const executives = [{ id: 17, email: 'executive@example.edu' }];
  const assignmentRequests: { method: string; body: unknown }[] = [];
  const requestedPaths: string[] = [];

  await page.route('**/admin/', route => route.fulfill({ contentType: 'text/html', body: adminHtml }));
  await page.route('**/admin/admin.js', route => route.fulfill({ contentType: 'text/javascript', body: adminScript }));
  await page.route('**/admin/admin-analytics.js', route => route.fulfill({ contentType: 'text/javascript', body: '' }));
  await page.route('**/api/v1/**', async route => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    requestedPaths.push(path);
    let data: unknown = [];
    let pagination: { total: number; offset: number; limit: number } | undefined;
    if (path === '/api/v1/auth/csrf') data = { csrf_token: 'test-csrf' };
    else if (path === '/api/v1/auth/login') {
      data = { csrf_token: 'test-csrf', user: {
        email: 'admin@example.edu', role: 'administrator',
        permissions: ['events:manage', 'events:read', 'assignments:manage', 'assignments:read', 'tasks:manage'],
      } };
    } else if (path === '/api/v1/admin/events') {
      data = events;
      pagination = { total: events.length, offset: 0, limit: 100 };
    } else if (path === '/api/v1/admin/executives') {
      data = executives;
    } else if (path === '/api/v1/admin/events/annual-forum/assignments' && request.method() === 'GET') {
      data = assignmentRequests.map(({ body }) => ({ user_id: (body as { user_id: number }).user_id, email: 'executive@example.edu' }));
    } else if (path === '/api/v1/admin/events/annual-forum/assignments' && request.method() === 'POST') {
      assignmentRequests.push({ method: request.method(), body: request.postDataJSON() });
      data = { event_slug: 'annual-forum', user_id: 17, email: 'executive@example.edu' };
    }
    await route.fulfill({
      contentType: 'application/json',
      body: JSON.stringify({ data, ...(pagination ? { pagination } : {}) }),
    });
  });

  await page.goto('/admin/');
  await page.getByLabel('User ID', { exact: true }).fill('admin2026');
  await page.getByLabel('Password', { exact: true }).fill('test-password');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.getByRole('button', { name: 'Assignments' }).click();

  const executiveSelector = page.getByLabel('Executive Member');
  await expect(executiveSelector).toHaveValue('');
  await expect(executiveSelector.locator('option')).toContainText(['Select an Executive Member', 'executive@example.edu']);
  await expect(page.locator('#assignment-candidate-status')).toContainText('1 active Executive Member account available');
  expect(requestedPaths).toContain('/api/v1/admin/executives');
  expect(requestedPaths).not.toContain('/api/v1/admin/users');

  await executiveSelector.selectOption('17');
  await page.getByRole('button', { name: 'Assign to event' }).click();
  await expect.poll(() => assignmentRequests).toEqual([{ method: 'POST', body: { user_id: 17 } }]);
  await expect(page.locator('#assignment-candidate-status')).toContainText('already assigned');
  await expect(page.locator('#assignment-list')).toContainText('executive@example.edu');
});
