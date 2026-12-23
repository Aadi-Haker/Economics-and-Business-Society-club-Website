# API documentation

The OpenAPI document at `/openapi.json` and Swagger UI at `/docs` are available in development only; they are disabled in production. All routes are versioned under `/api/v1`. Responses use a `data` object for successful operations; paginated list endpoints also return pagination metadata. Validation errors use FastAPI's standard 422 response; auth errors use 401/403.

## Public routes

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/health` | API health check |
| POST | `/api/v1/applications` | Store a membership application after validating input and applying request limits; returns an application reference |
| GET | `/api/v1/applications/{application_id}/status` | Return only the status for a reference token |
| POST | `/api/v1/contact` | Validate and store a contact message without an email-verification code; returns a `reference_id` |
| POST | `/api/v1/support/tickets` | Create a support ticket (the member portal provides the authenticated workflow); an optional email is syntax-validated and rate-limited |
| GET | `/api/v1/support/tickets` | Authenticated members list their own tickets; staff with account-management permission can list all tickets, including owner contact metadata |
| GET | `/api/v1/support/tickets/{reference_id}` | Read an owned ticket or a staff-managed ticket; internal notes are visible only to authorized staff |
| POST | `/api/v1/support/tickets/{reference_id}/messages` | Add a reply to an owned ticket or a staff-managed ticket; staff-only internal notes require permission and CSRF |
| PATCH | `/api/v1/support/tickets/{reference_id}` | Staff with account-management permission update ticket status, priority, or assignee; requires CSRF |
| GET | `/api/v1/member-years` | List registered public committee years and the active default BS year |
| GET | `/api/v1/members?bs_year=2082&search=&position=&offset=0&limit=50` | List active public profiles for the selected BS year; omitting `bs_year` uses the active year; private contact details are omitted unless explicitly authorized per profile |
| GET | `/api/v1/members/{slug}` | Read one active public committee profile |
| GET | `/api/v1/events?period=all&search=&offset=0&limit=25` | List approved events published now (including approved schedules whose publication time has arrived) with no active registrations; `period` may be `all`, `upcoming`, `ongoing`, or `past`; responses include the managed `event_category` |
| GET | `/api/v1/events/{slug}` | Read an approved event whose publication schedule has arrived, including its category and lifecycle classification; includes registration availability and remaining capacity and is hidden once an active registration exists |
| POST | `/api/v1/events/{slug}/register` | Register with `full_name`, `email`, and optional `phone`; returns a public registration reference |
| GET | `/api/v1/gallery?search=&category=&type=photo&offset=0&limit=30` | List published photo/video items with category and type filters; event detail pages request the exact saved event slug as the category |
| GET | `/api/v1/gallery/categories` | List categories that have at least one published media item |
| GET | `/api/v1/gallery/{slug}` | Read one published gallery item |
| GET | `/media/{filename}` | Serve generated-name gallery photos/videos with validated MIME types; supports byte ranges for media playback |
| GET | `/api/v1/announcements?search=&category=&featured=true&offset=0&limit=25` | List approved, published announcements; future scheduled items are excluded |
| GET | `/api/v1/announcements/categories` | List categories of currently visible approved announcements |
| GET | `/api/v1/announcements/{slug}` | Read one approved, published announcement; future scheduled items are excluded |
| GET | `/api/v1/site-content?section=home&offset=0&limit=100` | Read published administrator-authored content blocks for a public page section |
| GET | `/api/v1/site-settings` | Read allowlisted public identity/contact, brand, header/footer, and published homepage settings; never includes drafts |

Application input uses `full_name` and `email`, optional `phone`, `academic_program`, `semester`, `interest`, `motivation`, and `experience`, plus required `privacy_agreement: true`. Contact input uses `full_name`, `email`, `subject`, and `message`; contact submissions retain rate limits, email validation, and anti-abuse challenge checks. Event registration, support-ticket emails, optional account emails, member-directory email changes, and public-contact settings no longer require a numeric email code. Public directory responses still omit unverified email values as a privacy safeguard. Legacy administrator account creation remains restricted to Super Administrators; the separate member-only account-verification-link workflow is documented below.

Members can create and manage their own support conversations in the React member portal; staff with `accounts:manage` can filter the queue, update status/priority, assign an active staff account, and add public replies or internal notes in the admin dashboard. Ticket creation is limited to 10 requests per IP per hour, and an optional supplied email has a separate five-per-hour limit. Internal notes are filtered by the API for non-staff readers. File attachments, ticket-specific notification emails, and guest history/replies are not implemented; anonymous submissions through the public create endpoint cannot be listed or replied to afterward.

## Authentication routes

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/auth/forgot-password` | Request a one-time reset link; only issues links for Super Administrator accounts and returns a generic response |
| POST | `/api/v1/auth/reset-password` | Set a new strong password with an unexpired Super Administrator reset token; revokes all active sessions |
| POST | `/api/v1/auth/register` | Disabled; returns 403. Super Administrators create accounts through `/api/v1/admin/users` |
| POST | `/api/v1/auth/login` | Verify a User ID and password; members receive a session, while every non-member account receives a short-lived MFA challenge and no session cookie until TOTP/recovery verification succeeds |
| POST | `/api/v1/auth/mfa/verify` | Complete a staff TOTP or one-use recovery-code challenge; first enrollment returns the authenticator QR/setup secret and ten recovery codes once |
| GET | `/api/v1/auth/me` | Return the authenticated user's ID, name, optional recovery email, User ID, and role |
| GET | `/api/v1/auth/csrf` | Rotate and return the current session's CSRF token |
| POST | `/api/v1/auth/logout` | Revoke the session; requires `X-CSRF-Token` |
| POST | `/api/v1/auth/change-password` | Super Administrator self-change only; requires CSRF and current password, enforces strong password rules, and revokes older sessions |
| GET | `/api/v1/auth/profile` | Read only the authenticated Member's private profile |
| PUT | `/api/v1/auth/profile` | Update only the authenticated Member's private profile; requires CSRF |
| GET | `/api/v1/auth/sessions` | List active session metadata for the authenticated account; session tokens are never returned |
| POST | `/api/v1/auth/sessions/revoke-others` | Revoke every other session for the authenticated account; requires CSRF |
| DELETE | `/api/v1/auth/sessions/{session_id}` | Revoke one session belonging to the authenticated account; revoking the current session signs it out; requires CSRF |
| GET | `/api/v1/admin/users?search=&offset=0&limit=50` | Super Administrator only; list non-deleted account names, User IDs, optional recovery emails, roles, activation state, and MFA enrollment state |
| POST | `/api/v1/admin/users` | Super Administrator only; create an Admin, BOD Member, or Member with `name`, unique alphanumeric `login_id`, optional `email`, `role`, and `permanent_password`; requires CSRF |
| PUT | `/api/v1/admin/users/{user_id}` | Super Administrator only; update role/activation, revoke sessions and remove event assignments when access is withdrawn; requires CSRF |
| PUT | `/api/v1/admin/users/{user_id}/password` | Super Administrator only; set another active or inactive account's strong permanent password directly, optionally revoke all target sessions, and audit actor/target/timestamp; requires CSRF |
| POST | `/api/v1/admin/users/{user_id}/mfa/reset` | Super Administrator only; reset another non-member account's enrolled factor, remove recovery codes/challenges, revoke its sessions, audit the action, and require MFA enrollment on next sign-in; self-reset is blocked; requires CSRF |
| DELETE | `/api/v1/admin/users/{user_id}` | Super Administrator only; permanently delete a managed Admin, BOD, Executive, or Member account (self-deletion is blocked), remove sessions/reset tokens and scoped assignments/tasks, preserve historical records where possible, and audit the actor/target/role; requires CSRF |
| POST | `/api/v1/admin/users/{user_id}/send-password-link` | Disabled; returns 410 because Super Administrators set passwords directly in User management |

The session cookie is named `ccrc_session`, has `HttpOnly`, `SameSite=Strict`, and an environment-dependent `Secure` attribute. It is a browser-session cookie with no `Max-Age` or `Expires`; server-side expiration is controlled by `SESSION_HOURS`. Staff sessions are issued only after ID/password plus TOTP or a one-use recovery code; first sign-in requires enrolling an authenticator. The application stores TOTP secrets as Fernet ciphertext, stores recovery codes as keyed hashes, rejects reused TOTP counters, and expires login challenges after five minutes/five invalid attempts. `MFA_ENCRYPTION_KEY` must be a stable backend-only secret and backed up with the database. Every protected request reloads the session and active account from the database. Permanent account deletion removes the user, sessions, reset tokens, and scoped assignments transactionally. The admin interface revokes any prior session before presenting the login form and sends a best-effort keepalive logout when leaving; explicit Logout revokes immediately.

Preserve `SECRET_KEY` and `MFA_ENCRYPTION_KEY` across database restores. MFA credential/challenge/recovery tables are reused from historical migrations; additive migration `0033_staff_session_mfa` adds a nullable session-verification timestamp so legacy staff sessions are forced to reauthenticate without dropping their records. Numeric email-code flows remain removed. SMTP is for member account-verification links, password-reset links, and notifications, not staff MFA or staff login.

Reset links contain a random token whose HMAC hash alone is stored in the database. Links expire after 30 minutes and are single-use; successful reset revokes the user's existing sessions and outstanding reset tokens. Lower-role users cannot request or complete self-service password resets or self-change passwords; Super Administrators manage all other accounts directly, and may use their own reset token if needed. Account recovery email addresses are optional and do not need to be Gmail addresses. Newly provisioned accounts receive a Super Administrator-selected permanent password, which is never returned or audited in plaintext and is stored only as an Argon2id hash. Configure SMTP plus `PUBLIC_BASE_URL` (the site origin, using HTTPS in production) if Super Administrator reset links are needed.

## Member feature APIs

New self-service registration is deliberately separate from `/api/v1/auth/register`, which remains disabled to preserve the existing administrator-managed account workflow. `/api/v1/identity/register` can create only the existing low-privilege `member` role; it does not accept a role or staff permissions. It sends a one-use email link that expires after 24 hours. The link opens a confirmation page and requires an explicit POST to avoid mail-scanner link-prefetch consuming the token. Sign-in requires a verified email and returns a 15-minute HS256 bearer token plus a rotated 30-day HttpOnly, SameSite=Strict refresh cookie. Passwords use Argon2id, and refresh values are stored only as keyed hashes. The older `ccrc_session` session remains accepted on feature routes and continues to require `X-CSRF-Token` for unsafe requests.

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/identity/register` | Create a member account and send an email-verification link; JSON: `{ "name": "Member Name", "email": "member@example.org", "password": "LongStrongPassword!42" }` |
| GET | `/api/v1/identity/verify-email?token=...` | Display a confirmation page without consuming the link (safe for email scanners) |
| POST | `/api/v1/identity/verify-email/confirm` | Consume a link from the no-script HTML confirmation form |
| POST | `/api/v1/identity/verify-email` | Consume a one-use link; JSON: `{ "token": "..." }` |
| POST | `/api/v1/identity/verification/resend` | Resend without disclosing whether the email has an unverified member account; JSON: `{ "email": "member@example.org" }` |
| POST | `/api/v1/identity/login` | Sign in a verified member; returns `{ "data": { "access_token": "...", "token_type": "bearer", "expires_in": 900 } }` and sets the refresh cookie |
| POST | `/api/v1/identity/refresh` | Rotate the HttpOnly refresh cookie and issue a new access token; browser requests must include credentials |
| POST | `/api/v1/identity/logout` | Revoke refresh session and clear its cookie; existing access token is revoked immediately |
| GET | `/api/v1/identity/me` | Read current account; accepts bearer token or the existing CSRF-protected session |
| POST | `/api/v1/short-urls` | Create a link with `{ "target_url": "https://example.org/path", "alias": "optional-name", "expires_at": null }`; alias and expiry are optional |
| GET | `/s/{code}` | Public 307 redirect; records time and bounded referrer/user-agent values without storing visitor IPs |
| GET | `/api/v1/short-urls/{code}/analytics` | Owner-only aggregate and most recent 100 click records |
| POST | `/api/v1/chat/conversations` | Create a 1:1 or group room with `{ "participant_ids": [2, 3], "name": "Optional name" }`; caller is added automatically |
| GET | `/api/v1/chat/conversations` | List only rooms the caller belongs to |
| GET | `/api/v1/chat/conversations/{id}/messages?offset=0&limit=50` | Read history only for an authorized participant |
| POST | `/api/v1/chat/conversations/{id}/messages` | REST message send with `{ "body": "Hello" }` |
| POST | `/api/v1/chat/conversations/{id}/read` | Update the caller's read timestamp |
| POST | `/api/v1/chat/socket-ticket` | Issue a 30-second single-use WebSocket ticket |
| WebSocket | `/api/v1/chat/ws?ticket=...` | Authenticated JSON events: `join`, `message`, `read`, and `leave`; every room action rechecks membership |
| POST | `/api/v1/files` | Authenticated multipart `file` upload; owner only, actual content signature checked, default 10 MiB cap |
| GET | `/api/v1/files` | List only the caller's uploaded files |
| GET | `/api/v1/files/{id}` | Preview/stream an owned file with `nosniff`, sandbox CSP, and private/no-store caching |
| DELETE | `/api/v1/files/{id}` | Delete an owned file (or a file manageable by a role with `gallery:manage`) |
| POST | `/api/v1/bookings/slots` | Create a future reservable slot; requires existing `events:manage` permission and CSRF for legacy sessions |
| GET | `/api/v1/bookings/slots?starts_after=...&starts_before=...` | List open future slots with remaining capacity |
| POST | `/api/v1/bookings` | Reserve `{ "slot_id": 12 }`; conditional atomic capacity update plus unique `(slot_id,user_id)` constraint prevent overbooking/repeat reservations |
| GET | `/api/v1/bookings` | List the caller's booking history |
| DELETE | `/api/v1/bookings/{id}` | Cancel the caller's confirmed booking and release capacity atomically |

For WebSocket clients, first POST to `/api/v1/chat/socket-ticket` with the bearer token, then connect to the same origin using `ws://` locally or `wss://` in production and pass the returned one-use ticket. After connecting, send `{ "type": "join", "conversation_id": 12 }`, then `{ "type": "message", "conversation_id": 12, "body": "Hello" }`. The current presence broadcaster is process-local; deploy one API worker or add a shared pub/sub adapter before scaling chat across multiple application processes. This endpoint uses standard WebSockets, not the Socket.IO wire protocol.

Booking slots are provisioned by staff with `events:manage`; reservation and cancellation update `reserved_count` conditionally in the same database transaction as the booking record. Capacity applies to a configured exact slot; create non-overlapping slots for a resource when overlapping reservations must be prohibited. File storage defaults to local disk; configure an S3-compatible endpoint to use object storage. Do not expose the bucket publicly: downloads remain authenticated and owner/permission checked. Current UI/routes have not been redesigned; these are backend APIs for future frontend consumers.

`FILE_STORAGE_BACKEND` accepts `local` or `s3`; `FILE_UPLOAD_MAX_BYTES` defaults to 10485760. S3 mode requires `S3_BUCKET` and supports optional `S3_REGION`, `S3_ENDPOINT_URL`, `S3_ACCESS_KEY_ID`, and `S3_SECRET_ACCESS_KEY`; ambient IAM credentials are also supported. Use `PUBLIC_BASE_URL` and working SMTP configuration for verification links. Run Alembic migration `0030_member_feature_apis` before serving these endpoints. Local files reside under `<MEDIA_DIRECTORY>/user-files`; include this directory in media backups. `python-multipart` and `boto3` are installed from the pinned backend requirements/lock.

## Role and permission matrix

Authorization is enforced by the backend using the seeded `roles`, `permissions`, and `role_permissions` tables. The dashboard hides unavailable controls but is not an authorization boundary.

| Role | Main capabilities |
| --- | --- |
| Super Administrator | All existing website operations, privileged account provisioning, settings, audit access, Executive event assignments, and full reports |
| Administrator | Applications, members, public website content/settings, events, galleries, registrations, reports, contact replies, and event-task operations; no privileged-account, system-level settings, or audit access |
| BOD Member | Read-only member directory and approved/pending event/announcement information; approve/reject pending events and announcements; export permitted event/directory/summary reports |
| Executive Member | Only assigned events, registered attendee names/emails and registration status, and tasks for assigned events; no global directory, settings, or unrelated attendee phone data |
| Member | Public content, own private profile, sign-in, and public event registration; no administration panel |

Admin, BOD Member, and staff accounts can be created only by a Super Administrator. Ordinary members may also use the verified, member-only `/api/v1/identity/register` flow described above. Legacy `editor` and `viewer` accounts retain only their previous operational/read access and receive no BOD or Executive permissions.

## Protected administration routes

| Method | Path | Permission |
| --- | --- | --- |
| GET | `/api/v1/admin/dashboard` | Permission-protected database metrics for users, applications, members, messages, events, content, and six-month application/registration activity |
| GET | `/api/v1/admin/applications?offset=0&limit=50&status_filter=pending&search=` | Super administrator or administrator; filter by status and applicant name, email, or reference |
| PUT | `/api/v1/admin/applications/{application_id}/status` | Super administrator or administrator; requires CSRF |
| DELETE | `/api/v1/admin/applications/{application_id}` | `applications:manage`; permanently delete the application and its status history, with an audit record; requires CSRF |
| GET | `/api/v1/admin/messages?status_filter=unread&search=&offset=0&limit=25` | Super administrator or administrator; filter by status and search sender, subject, message, or reference |
| PUT | `/api/v1/admin/messages/{reference_id}` | Super administrator or administrator; requires CSRF |
| POST | `/api/v1/admin/messages/{reference_id}/replies` | Send a reply to the message sender and persist the conversation; requires CSRF and successful SMTP delivery |
| DELETE | `/api/v1/admin/messages/{reference_id}` | `contacts:manage`; permanently delete the message and its reply thread, with an audit record; requires CSRF |
| GET | `/api/v1/admin/settings` | Super Administrator or `site_content:manage`; returns allowlisted editable public site settings |
| PUT | `/api/v1/admin/settings` | Super Administrator or `site_content:manage`; update allowlisted public settings only; requires CSRF |
| DELETE | `/api/v1/admin/settings/{key}` | `settings:manage` or `site_content:manage`; delete only an existing, non-sensitive allowlisted public override, reverting it to its built-in default; protected/unknown keys return 409 and absent overrides return 404; requires CSRF; deletion is audited |
| GET | `/api/v1/admin/public-homepage` | `site_content:manage`; read the current private draft and published homepage, falling back to safe defaults |
| PUT | `/api/v1/admin/public-homepage/draft` | `site_content:manage`; validate and save one or more distinct supported homepage sections; omitted sections are removed from the draft and public homepage on publish; requires CSRF |
| POST | `/api/v1/admin/public-homepage/publish` | `site_content:manage`; immediately publish the saved draft and audit changed section names; requires CSRF |
| GET | `/api/v1/admin/public-homepage/preview` | `site_content:manage`; return draft content with public settings for an authenticated preview; never public/cacheable |
| POST | `/api/v1/admin/public-homepage/media` | `site_content:manage`; stream and validate a JPEG/PNG/WebP image to generated-name media storage; requires CSRF |
| GET | `/api/v1/admin/dashboard` | Super Administrator and Administrator overview; recent audit activity is returned only to Super Administrators |
| GET | `/api/v1/admin/audit?actor=&action=&entity_type=&search=&from_date=YYYY-MM-DD&to_date=YYYY-MM-DD&offset=0&limit=50` | Super Administrator only; filter by actor, exact action/entity type, free-text target/metadata, and inclusive date range; returns safe metadata and pagination including the global `deletable_total` |
| DELETE | `/api/v1/admin/audit/{audit_id}` | Super Administrator only; permanently delete one eligible audit entry and retain a protected deletion record; requires `audit:read`, `accounts:manage`, and CSRF |
| DELETE | `/api/v1/admin/audit` | Super Administrator only; permanently delete all eligible audit entries, regardless of current filters, and retain a protected cleanup record; requires `audit:read`, `accounts:manage`, and CSRF |
| GET | `/api/v1/admin/member-years` | `members:read` or `members:manage`; list BS years, member counts, and the active public year |
| POST | `/api/v1/admin/member-years` | `members:manage`; create a year using `{ "bs_year": 2083, "make_active": false }`; requires CSRF |
| PUT | `/api/v1/admin/member-years/{bs_year}/activate` | `members:manage`; set the public default year; requires CSRF |
| GET | `/api/v1/admin/member-years/{bs_year}/export.csv` | `members:manage`; export only that year's non-deleted member records as a private/no-store CSV |
| POST | `/api/v1/admin/member-years/{bs_year}/import` | `members:manage`; import UTF-8 CSV into the specified year only, max 1 MB/500 rows; requires `full_name` and `position`, rejects duplicates, and commits the entire file atomically; requires CSRF |
| GET | `/api/v1/admin/members?bs_year=2082&search=&position=&offset=0&limit=50` | `members:read` or `members:manage`; omitting `bs_year` selects the active year; private contact fields are omitted for read-only access |
| POST | `/api/v1/admin/members` | `members:manage`; `bs_year` must already exist; an optional email may be saved without a code; unverified emails remain hidden from public directory output; omitting year uses the public active year; requires CSRF |
| POST | `/api/v1/admin/members/{slug}/clone?target_year=2083` | `members:manage`; copy an existing profile into another registered year without changing the source; rejects duplicate target-year profiles; requires CSRF |
| PUT | `/api/v1/admin/members/{slug}` | `members:manage`; a changed email may be saved without a code and is treated as unverified; may move the record to another registered BS year; rejects a same-name destination profile with 409 and leaves the source unchanged; requires CSRF |
| DELETE | `/api/v1/admin/members/{slug}` | `members:manage`; requires CSRF; soft-deletes the profile from public/admin lists |
| GET | `/api/v1/admin/events?status_filter=scheduled&approval_status=pending&period=ongoing&search=&offset=0&limit=50` | Super Administrator and Administrator global operations; BOD approved/pending read; Executive assigned events only; filters status, approval, upcoming/ongoing/past period, and search server-side |
| GET | `/api/v1/admin/events/{slug}` | Read event details according to global, BOD, or assigned-Executive scope |
| POST | `/api/v1/admin/events` | Super administrator, administrator, or editor; supports event category, start/end dates, draft/publish/archive status, optional `scheduled_at`, and existing gallery media; publication subject to assigned approval rules; requires CSRF |
| PUT | `/api/v1/admin/events/{slug}` | Super administrator, administrator, or editor; update event details and schedule; requesting publication creates a new approval decision; requires CSRF |
| DELETE | `/api/v1/admin/events/{slug}` | Super administrator or administrator; requires CSRF; soft-deletes the event while retaining registration history |
| POST | `/api/v1/admin/events/{slug}/approval` | Super Administrator or BOD; approve/reject pending event publication; requires CSRF |
| GET | `/api/v1/admin/events/{slug}/assignments` | Super Administrator and Administrator read assigned Executive accounts |
| GET | `/api/v1/admin/executives` | Assignment managers; lists only active, non-deleted Executive Member accounts for the assignment selector |
| POST | `/api/v1/admin/events/{slug}/assignments` | Super Administrator only; assign an active Executive Member; requires CSRF |
| DELETE | `/api/v1/admin/events/{slug}/assignments/{user_id}` | Super Administrator only; revoke assignment and its tasks; requires CSRF |
| GET | `/api/v1/admin/events/{slug}/registrations?offset=0&limit=100` | Super Administrator/Administrator global access; assigned Executive sees active registrants' names, email, and status only |
| PUT | `/api/v1/admin/events/{slug}/registrations/{reference_id}` | Super Administrator/Administrator or assigned Executive; requires CSRF; cancels/reactivates an event-scoped registration |
| GET | `/api/v1/admin/events/{slug}/tasks` | Super Administrator/Administrator event task access; assigned Executive sees only their own tasks |
| POST | `/api/v1/admin/events/{slug}/tasks` | Super Administrator/Administrator or assigned Executive; assignee must have an active event assignment; requires CSRF |
| PUT | `/api/v1/admin/events/{slug}/tasks/{task_id}` | Super Administrator/Administrator or the assigned Executive; update task status; requires CSRF |
| GET | `/api/v1/admin/gallery?type=photo&category=event-slug&is_published=true&search=&offset=0&limit=50` | Super administrator, administrator, editor, or viewer; filter by type, category slug, publication state, and title/description |
| POST | `/api/v1/admin/gallery` | Super administrator, administrator, or editor; requires CSRF |
| POST | `/api/v1/admin/gallery/uploads?title=&description=&category=&is_featured=false&is_published=false` | Stream a raw JPEG/PNG/WebP/MP4/WebM/Ogg request body to gallery storage and create a photo/video item; requires CSRF; per-file limits are 20 MiB for images and 250 MiB for videos, and uploads share the configurable aggregate storage ceiling (10 GiB by default); no upload-rate or per-event item-count limit; event-editor uploads use the saved event slug as `category` |
| PUT | `/api/v1/admin/gallery/{slug}` | Super administrator, administrator, or editor; requires CSRF |
| PUT | `/api/v1/admin/gallery/{slug}/media?title=&description=&category=&is_featured=false&is_published=false` | Replace an existing gallery item and update its metadata; requires CSRF; raw JPEG/PNG/WebP/MP4/WebM/Ogg body is streamed with the same per-file and aggregate storage limits as gallery uploads |
| PUT | `/api/v1/admin/gallery/{slug}/image?...` | Backward-compatible alias for `/media`; accepts supported image or video types |
| DELETE | `/api/v1/admin/gallery/{slug}` | Super administrator, administrator, or editor; requires CSRF; soft-deletes the item; event photos can be deleted from the event editor |
| GET | `/api/v1/admin/gallery/categories` | Super administrator, administrator, editor, or viewer |
| POST | `/api/v1/admin/gallery/categories` | Super administrator, administrator, or editor; requires CSRF |
| PUT | `/api/v1/admin/gallery/categories/{slug}` | Super administrator, administrator, or editor; requires CSRF |
| DELETE | `/api/v1/admin/gallery/categories/{slug}` | Super administrator, administrator, or editor; requires CSRF; existing media becomes uncategorized |
| GET | `/api/v1/admin/announcements?status_filter=draft&search=&offset=0&limit=50` | Super Administrator/Administrator/Editor manage; BOD sees approved and pending review items; legacy Viewer read-only published items; supports server-side title/body search |
| POST | `/api/v1/admin/announcements` | Super administrator, administrator, or editor; requires CSRF |
| PUT | `/api/v1/admin/announcements/{slug}` | Super administrator, administrator, or editor; requires CSRF |
| POST | `/api/v1/admin/announcements/{slug}/approval` | Super Administrator or BOD; approve/reject pending announcement publication; requires CSRF |
| DELETE | `/api/v1/admin/announcements/{slug}` | Super administrator, administrator, or editor; requires CSRF; soft-deletes the item |
| GET | `/api/v1/admin/site-content?section=home&search=&is_published=true&offset=0&limit=50` | Super administrator, administrator, editor, or viewer; viewers see published content only |
| POST | `/api/v1/admin/site-content` | Super administrator, administrator, or editor; create a draft or published page content block; requires CSRF |
| PUT | `/api/v1/admin/site-content/{slug}` | Super administrator, administrator, or editor; update section, title, plain-text body, optional image, order, and publication state; requires CSRF |
| DELETE | `/api/v1/admin/site-content/{slug}` | Super administrator, administrator, or editor; soft-deletes the item; requires CSRF |
| GET | `/api/v1/admin/recycle-bin?offset=0&limit=50` | List soft-deleted members, events, announcements, gallery items, and site content for resources the user can manage |
| POST | `/api/v1/admin/recycle-bin/{entity_type}/{reference}/restore` | Restore a deleted record with safe inactive/unpublished defaults; requires the matching resource permission and CSRF |
| DELETE | `/api/v1/admin/recycle-bin/{entity_type}/{reference}` | Permanently delete one soft-deleted record and audit the action; requires the matching resource permission and CSRF |
| DELETE | `/api/v1/admin/recycle-bin` | Permanently delete all soft-deleted records across all five recycle-bin types; requires every resource-management permission and CSRF |
| GET | `/api/v1/admin/reports/{report_type}?format=xlsx&from_date=2026-01-01&to_date=2026-01-31` | `format` supports `xlsx` (default), `pdf`, or formula-safe `csv`; optional ISO dates are inclusive, reversed ranges return 422, event reports filter by start date, and other report records use their creation date. Super Administrator/Administrator full exports; BOD may export `members`, `events`, `monthly_summary`, and `yearly_summary` only |
| GET | `/api/v1/admin/roles` | `roles:manage`; list custom roles, the built-in permission catalog, and uncatalogued permission records with assignment counts |
| DELETE | `/api/v1/admin/roles/{role_id}` | `roles:manage`; delete only an unused custom role; built-in roles and roles with assigned users return 409; requires CSRF and writes an audit entry |
| DELETE | `/api/v1/admin/permissions/{permission_id}` | `roles:manage`; permanently delete an uncatalogued permission only when it is not assigned to a role; built-in or assigned permissions return 409; requires CSRF and writes an audit entry |

`GET /api/v1/site-settings` returns only allowlisted public identity, brand, contact, header/footer, and published homepage values. Header/footer navigation items have `label`, `url`, and `visible`; item counts and unique labels are validated, and destinations must be safe root-relative paths or HTTPS URLs. Both Admin and Super Administrator accounts with `site_content:manage` can update this public-only settings subset; omitted optional fields preserve existing values. Platform credentials, account/role controls, audit retention, and other system settings are not exposed through these endpoints.

Homepage editing accepts a `sections` array with distinct keys selected from `hero`, `intro`, `values`, `stats`, `events`, `news`, `patron`, `members`, `gallery`, `join`, and `contact`; at least one section must remain. Omitting a section removes it from the saved draft and publication while preserving the other sections and fixed application routes. Each section supports plain-text `eyebrow`, `title`, and `body`, `visible`, non-negative `order`, `layout` (`standard`, `centered`, or `split`), validated image URL/alt text, up to two safe CTA label/URL pairs, and up to eight text cards. Cards may select a typed statistics source (`members`, `events`, `gallery`, `manual`); missing live counts display as unavailable rather than a fabricated number. URLs accept root-relative paths, HTTPS, and safe page anchors for CTAs. HTML/JavaScript is not accepted. Save a draft with `PUT /api/v1/admin/public-homepage/draft`; publishing with `POST /api/v1/admin/public-homepage/publish` makes it immediately public and records changed section and field names in the audit log. Draft and published JSON use separate keys in the existing settings table. The authenticated preview endpoint never publishes content. Scheduling, revision snapshots, comparisons, and rollback history are not implemented.

The homepage image endpoint accepts raw JPEG, PNG, or WebP bodies and uses the streamed image validator, generated filenames, and `/media/{filename}` storage. Images are limited to 20 MiB each and count against the shared configurable aggregate media-storage ceiling (10 GiB by default); decoded image dimensions remain limited to 20 megapixels. Filesystem quotas, proxy/CDN/serverless body and timeout limits, bandwidth, and available storage remain separate constraints.

Application status is one of `pending`, `approved`, `rejected`, or `information_requested`; message status is one of `unread`, `read`, `replied`, or `archived`. Member, event, gallery, announcement, and category identifiers are slugs, not database primary keys. Member removal, event deletion, gallery deletion, announcement deletion, and website-content deletion are soft operations recorded in activity logs; deleting an event retains its registration history. Privileged-account deletion is a hard delete and immediately removes the account and its authentication records while retaining attributable audit history. Event publication requests are held as drafts until an authorized BOD/Super Administrator approves them; announcements follow the same approval process. Editing a pending item is denied until a reviewer decides, and concurrent/repeated review decisions cannot change a completed decision. Public event registration requires approved publication, registration explicitly opened, and available capacity; once an active registration exists, public listing, details, and further registrations are hidden. Executive event/task/registration queries are assignment-scoped on the server. Admin list routes cap `limit` at 100. Announcement `status` accepts `draft` or `published`; a future `scheduled_at` keeps a published approved announcement hidden until that time. Website content accepts sections `home`, `about`, `events`, `members`, `gallery`, `news`, `contact`, `join`, and `technology`; its title/body are rendered as text, never trusted HTML. Gallery input uses `type` (`photo` or `video`), `media_url`, optional `thumbnail_url`, category name, and publication/featured flags. Videos must be direct `.mp4`, `.webm`, or `.ogg` media URLs. Administrators and editors can upload or replace JPEG, PNG, and WebP photos using a raw image body and matching `Content-Type`; uploads are limited to 5 MB, decoded/re-encoded, dimension-limited, and stored under generated names outside the application source. Uploaded image URLs are served from `/media/{filename}`. Existing approved URLs remain supported.

Audit records include actor, action, entity type/reference, timestamp, and a `metadata` object containing safe change context such as changed field names, status transitions, role changes, permanent-delete item counts, or export format. Passwords, reset tokens, and submitted message/article bodies are excluded. Audit filtering is server-side; date bounds are inclusive calendar dates and an inverted date range returns 422. Audit-log deletion is limited to Super Administrators; cleanup markers cannot themselves be removed through these endpoints, and each deletion action records its actor and affected count. Audit deletions are permanent. Other permanent deletion cannot be undone through the application; deleting an event also removes its registrations, assignments, tasks, and approval records. Back up the database and media before emptying the recycle bin or clearing audit history.

Legacy Viewers can read the committee directory, approved events, published gallery/announcements/site content, but cannot read membership applications, contact messages, or attendee lists. BOD Members can read directory/event/report information and review pending announcements/events but cannot edit operational records or access private attendee lists. BOD member exports omit email and phone. Executive Members can access only assigned events and receive attendee name/email/status without phone; assignment removal immediately removes task/registration access. Editors can manage website content but cannot read application, message, or attendee personal data.

Report types are `members`, `applications`, `events`, `registrations`, `messages`, `monthly_summary`, and `yearly_summary`. Use `format=xlsx` or `format=pdf`; XLSX is the default. Exports are generated from current database records, are audited, and carry `Cache-Control: private, no-store`. BOD exports are limited to directory/event/aggregate reports, with directory contact fields removed; other report types remain Super Administrator/Administrator only. Spreadsheet cells are emitted as text where applicable to prevent formula injection. These are current-state exports; filtering, PDF/Excel upload functionality, and scheduled reports are not available.

Super Administrators can manage custom roles and permission grants through the dashboard. Built-in roles and permission catalog entries are system-locked; custom roles with assigned users and custom permissions assigned to roles cannot be deleted until their relationships are removed. Newly created accounts use a unique alphanumeric User ID and permanent strong password; passwords are stored as Argon2id hashes. Migration `0023_superadmin_managed_accounts` adds display names, makes recovery email optional, backfills missing User IDs, and updates the Member role label. Finance, meeting minutes, resolutions, proposal management, and committee/project subsystems remain outside this release. Uploaded gallery files are stored on local persistent storage; configure backups and access controls for that volume.

When an application moves to `approved`, `rejected`, or `information_requested`, the API attempts a status email after committing the change. Delivery requires working SMTP configuration and is not guaranteed by the API response.

## Rate limits and email

Password login and MFA verification are separately limited to 20 requests per IP per 15 minutes; each challenge permits at most five invalid codes. Staff sign-in does not send or verify email codes. Recovery codes are displayed only after initial enrollment and can each be used once. Another Super Administrator can reset an enrolled account's factor from User management; this revokes its active sessions and requires re-enrollment. Self-reset is blocked. When Redis is configured, rate limits are shared across API workers; local development without Redis uses process-local limits.

Other limits include eight membership/contact submissions per IP per hour, up to 10 support-ticket creations per IP per hour plus five per supplied email, separate application-status and password-reset limits, and 20 MiB image, 250 MiB video, and configurable aggregate media-storage limits. Redis-backed limits are shared across API workers and production fails closed if Redis is unavailable; local in-memory limits reset on process restart. SMTP is required for member account-verification and password-reset links, not staff login.

## Gallery upload and infrastructure limits

The admin clients send supported files one at a time as raw request bodies (`image/jpeg`, `image/png`, `image/webp`, `video/mp4`, `video/webm`, or `video/ogg`) and display browser transfer progress. The API streams each body to a temporary file before validating and moving it into persistent media storage; it does not aggregate file bytes in application memory. Each image is limited to 20 MiB and each video to 250 MiB. All media uploads share the `MEDIA_MAX_STORAGE_BYTES` ceiling (10 GiB by default), which counts stored and in-progress files across processes. Gallery listings are paginated; public event/gallery views provide a load-more action. Uploads are not resumable: if a connection fails, retry that file from the beginning. Images also retain a decoded-dimension safety check (20 megapixels). There is no upload-rate or per-gallery item-count limit; set an independent filesystem quota and monitor storage use.

The supplied Nginx config limits ordinary API bodies to 1 MiB, homepage images to 20 MiB, and gallery media requests to 256 MiB; API uploads are streamed without request buffering, media downloads are not response-buffered, and client/proxy idle timeouts are bounded at 120 seconds. The application enforces the lower per-file image/video limits and aggregate storage ceiling described above. These settings do not override upstream limits: configure any external Nginx/Ingress/API gateway/load balancer/CDN request-body cap and idle timeout to permit the intended transfers. Cloud/serverless platforms may impose non-configurable request limits; where those prevent uploads, use a direct-to-object-storage multipart/resumable upload design. Media bytes are not stored in SQL, so database packet limits do not set the file-size ceiling, but the per-upload gallery metadata transaction still needs an available database connection and a successful commit; tune `DB_POOL_TIMEOUT_SECONDS` for pool contention, not as a substitute for proxy body/time limits. Local/Compose storage is a persistent filesystem volume, not an object store; free disk space, filesystem maximum file size, volume quota, backup capacity, client bandwidth, and database availability remain operational constraints. Monitor and expand storage before it fills.
