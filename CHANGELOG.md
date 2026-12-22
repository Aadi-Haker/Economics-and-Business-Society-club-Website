# Changelog

## 2026-12-21 - Member support-ticket center and staff queue

- Added a member-facing support center for creating private tickets, filtering and paging through ticket history, and replying to owned conversations.
- Added an Admin/Super Administrator queue with status filtering, thread review, staff assignment, status/priority updates, public replies, and internal notes; backend ownership checks hide internal notes from members and audit staff/member actions.
- Added per-IP and optional per-email ticket-creation rate limits, regression tests, API documentation, and an updated gap assessment. No database migration was needed; file attachments, ticket-specific email notices, and anonymous guest ticket history remain outstanding.
- Verified: all 154 backend tests and 84 Playwright E2E tests passed; the TypeScript/public/admin production builds and admin JavaScript syntax check passed.

## 2026-12-20 - Email ownership verification, administrator OTP, and browser history

- Required normalized, syntax/domain/MX-checked, non-disposable email addresses to complete a real six-digit ownership OTP before membership applications, contact messages, event registration, optional account/directory emails, support-ticket email addresses, or public contact-email changes are accepted as verified. OTP grants are hashed, email-bound, expiring, single-use, and rate-limited; legacy directory emails remain stored but are not exposed as verified.
- Required a fresh email OTP sent to the configured administrator recipient on every password-verified administrator login; enforced five-minute expiry, five attempts, 60-second resend cooldown, fail-closed SMTP, and a persisted session gate that rejects pre-verification sessions. Other staff retain TOTP.
- Added additive migrations `0028_admin_session_email_otp` and `0029_member_email_verification`; existing users, sessions, and member records are preserved.
- Fixed standalone hash navigation restoration on Back/Forward and added public React/standalone route-history and admin email-control E2E coverage without changing branding or page layout.
- Verified: 153 backend tests, 82 Playwright E2E tests, frontend production builds, JavaScript syntax checks, and SQLite migration preservation tests passed. Live SMTP, PostgreSQL, Firefox, Edge, and physical Android checks remain external/unavailable.

## 2026-12-20 - Mandatory staff MFA

- Added a backward-compatible staff login challenge with TOTP enrollment, QR provisioning, Fernet-encrypted secrets, replay protection, expiring single-use challenges, IP throttling, and one-time hashed recovery codes.
- Required MFA before staff sessions are issued, denied legacy staff sessions without MFA enrollment, and added CSRF-protected recovery-code regeneration and MFA disablement with password/factor reauthentication and session revocation.
- Integrated enrollment and self-service recovery into the existing admin sign-in and Sessions & security UI; preserved member password sign-in and existing branding/layout.
- Added additive Alembic migration `0025_administrator_mfa`, production `MFA_ENCRYPTION_KEY` validation, API/security/admin documentation, and regression coverage for setup, retries, recovery-code reuse, session gating, and disablement.
- Local backend tests pass; live PostgreSQL, Docker, external TLS, SMTP, and production deployment checks remain outstanding.

## 2026-12-19 - Public landing page manager

- Added a unified Admin/Super Administrator Public Page Manager for the fixed homepage sections: hero, intro, values/cards, live stats, events, announcements, Patron message, member preview, gallery, join CTA, and contact block.
- Added typed, safe content validation; per-section visibility/order/layout; private draft save; authenticated preview; immediate publish; audit entries; streamed hero/Patron image uploads; and shared rendering in the standalone and React public frontends.
- Expanded public-only settings for logo, validated header/footer navigation, contact/social/college links, brand colors, footer content, and copyright; `site_content:manage` grants Admin access without exposing system secrets or account/audit controls.
- Added backend and browser regression coverage for permissions, draft isolation, publishing, image uploads, and both public homepage renderers. No database migration was required.
- Scheduling, multi-version revision history, rollback, general page creation, arbitrary layouts, and the broader CMS remain unimplemented.

## 2026-12-19 - Streamed gallery media uploads

- Removed the API's 5 MB photo byte cap, upload rate cap, and event batch-count cap; gallery upload requests now stream raw photo/video data to persistent storage.
- Added sequential multi-file progress in both admin upload areas, MP4/WebM/Ogg upload support, byte-range media serving, and paginated event galleries in both public-site implementations.
- Configured Nginx for unbounded request bodies and streamed API/media responses; documented external proxy, timeout, filesystem, and volume constraints. Image format and decoded-dimension safety checks remain.

## 2026-12-19 - BS year-specific committee archives

- Added a registered Bikram Sambat year archive for committee profiles; migration `0016_member_bs_year_archives` assigns existing records to 2082 and establishes 2082 as the initial public default.
- Added public BS-year selectors to the standalone directory and React committee page, plus admin year filters, year creation/activation, audit records, and position-safe copy-forward.
- Added permission- and CSRF-protected per-year CSV import/export with row/size limits, validation, duplicate protection, and atomic imports.
- Verified the fresh SQLite upgrade/downgrade path and year-specific API behavior; production PostgreSQL migration still requires deployment validation.

## 2026-12-18 - Admin readiness, account metrics, and session controls

- Added database-backed account totals, active/inactive counts, monthly account/application activity, application decisions, and a managed-record total to the admin dashboard; added a live API/database/cache readiness summary.
- Added authenticated self-service session inventory and revocation endpoints. Session metadata omits token values; revocation is CSRF-protected, account-scoped, and audited.
- Added the admin Sessions & security dialog and regression tests for session ownership/revocation and dashboard metrics.
- Added `PROJECT_GAP_ANALYSIS.md` to distinguish existing functionality from enterprise features that remain absent or require policy and deployment decisions.
- Added no migration; the changes reuse existing user, session, and audit tables.

# 2.0.0 - React public frontend, dashboard overview, and shared limits

- Added a React/TypeScript responsive public site with navigation, directory, public content pages, accessible forms, and all 50 technology records.
- Added Vite production builds and Recharts admin overview visualizations; integrated built assets with FastAPI, Nginx, Docker, and frontend CI.
- Added database-backed admin dashboard metrics, monthly activity data, and recent activity endpoint.
- Added Redis-backed atomic rate limits and health reporting; Compose now includes Redis for shared limits.
- Added notification delivery-attempt records, SEO routes, public Playwright flows, fresh-schema migration checks, and updated project documentation.
- Updated the local database through migration `0006_platform_support` after creating a backup.
- Verified locally: 42 backend tests, production frontend build, and 6 Playwright tests. Docker, PostgreSQL service, Redis service, live SMTP, and public TLS deployment were not available for verification.

## 1.9.0 - Admin website control and session lifecycle

- Added protected CRUD for page-specific website content blocks, with draft/published visibility, search, page filtering, activity records, and safe public rendering across all existing site sections.
- Made the admin cookie browser-session-only; dashboard entry revokes any prior server session, explicit logout revokes immediately, and page close/navigation sends a keepalive logout.
- Added migration `0005_site_content` and soft deletion for members/events; event registration history remains stored after deletion.
- Added regression tests for session expiry behavior, dashboard re-authentication, CMS CRUD/public visibility, viewer permissions, and retained soft-delete behavior.

## 1.8.0 - Local safety and production startup gates

- Added a loopback-only local Compose environment with separate ignored environment files and documented local versus public deployment workflows.
- Production startup now requires PostgreSQL, secure cookies, a bounded session lifetime, explicit allowed hosts, and a matching real HTTPS public URL; plain-HTTP API traffic is rejected except for health checks.
- Restricted the published Compose listener to loopback by default, raised the Nginx request limit to accommodate multipart overhead, and added configuration regression tests.

## 1.7.0 - Production security and readiness hardening

- Production startup now requires an explicit unique secret and rejects missing or known example/development values instead of accepting the former built-in signing key.
- Increased membership application reference entropy to 128 bits, rate-limited and disabled caching for public status lookups, disabled caching for private admin/auth responses, and made the health endpoint verify database connectivity for readiness checks.
- Restricted Compose API access to the private proxy path and corrected Nginx forwarded client-address handling; added regression coverage and updated deployment/security guidance.

## 1.6.0 - Administrator account management

- Added super-administrator-only account listing, invitation, role assignment, activation/deactivation, and password-link reissue APIs and dashboard controls.
- New accounts receive a single-use, 30-minute password setup link; role or activation changes revoke sessions, self-lockout changes are rejected, and invitations never expose a generated password.
- Added account-management authorization, invitation/reset, self-protection, and session-revocation regression tests; updated API and security documentation.

## 1.5.0 - Secure gallery image uploads

- Added authenticated/CSRF-protected JPEG, PNG, and WebP gallery upload and replacement APIs, with 5 MB/20-megapixel limits, image decoding/re-encoding, generated filenames, rate limits, and safe media serving.
- Connected upload and image replacement to the gallery admin form; added persistent Compose media storage, Nginx routing, backup guidance, and upload security documentation.
- Added regression tests for stored/served images, malformed and oversized files, and viewer permission denial.

## 1.4.1 - Viewer privacy boundaries

- Restricted application, contact-message, and event-attendee lists to administrators and super-administrators; viewer committee listings now respect public-contact preferences.
- Updated the admin dashboard so viewers do not request or navigate into sensitive records, and documented the role privacy boundaries.

## 1.4.0 - Administrator password recovery

- Added one-time, 30-minute password-reset tokens stored as HMAC hashes, with generic recovery responses, rate limits, and session revocation after successful reset.
- Added accessible recovery forms to `/admin/`, reset-email links using the configured public URL, migration `0004_password_reset_tokens`, and API/security/setup documentation.
- Added regression coverage for account enumeration resistance, token secrecy/reuse rejection, session invalidation, and authentication with the new password.

## 1.3.0 - Reports and exports

- Added administrator-only database reports for members, applications, events, registrations, contact messages, and monthly/yearly summaries, with PDF and XLSX downloads.
- Added report controls to the admin dashboard and documented sensitive-export handling; XLSX values are written as text to mitigate spreadsheet formula injection.
- Fixed the admin member-list query so listing is independent of announcement state; added regression and export tests.
- Added pinned `openpyxl` and `reportlab` dependencies.

## 1.2.0 - Gallery and announcement management

- Added SQLAlchemy models and Alembic migration for announcements, gallery items, and normalized gallery categories; migration preserves the supplied group photograph.
- Added public searchable/filterable, paginated gallery and announcement APIs with category lists, direct MP4/WebM/Ogg playback, scheduled announcement visibility, and soft-delete controls.
- Added role- and CSRF-protected admin forms for gallery/category CRUD and announcement create/edit/scheduling, plus public home-page previews and a searchable, paginated news page.
- Added tests for editor publishing/deletion, viewer denial, scheduled publication, public visibility, and unsafe/placeholder video rejection; SQLite migration upgraded through `0003_gallery_announcements`.
- Media upload/object storage, reports/exports, expanded roles, and other master-prompt gaps are still outstanding.

## 1.1.0 - Member and event management

- Added normalized members, events, and event-registration tables with an Alembic migration that imports the existing committee and event-card content.
- Connected public committee and event cards to paginated database APIs, with member contact privacy controls and safe text rendering.
- Added role-checked member/event administration, event publishing/deactivation, capacity-limited registrations, attendee review, and optional registration confirmation email.
- Expanded backend tests and API/schema/architecture/readiness documentation; verified the fresh SQLite migration and existing backend suite.
- Remaining requested modules and production checks are listed in `README.md`, `ARCHITECTURE.md`, and `TESTING.md`.

## 1.0.0 - Initial full-stack increment

- Preserved the existing CCRC EBS public pages, navy/gold styling, logos, portraits, and supplied local group photo.
- Added the searchable/filterable educational directory with 50 technology entries and official-documentation links.
- Removed the repeated fake YouTube video and unapproved remote gallery placeholder images.
- Added validated FastAPI endpoints for membership applications, application-status lookup, and contact submissions with SQLAlchemy persistence and optional SMTP notifications.
- Added Argon2id administrator sign-in, expiring HttpOnly sessions, CSRF validation, role-checked application/message review routes, and a small admin review interface.
- Added PostgreSQL Compose deployment scaffolding, Nginx routing, Alembic initialization, backend CI, initial tests, and operational documentation.
- Not complete: full requested React frontend, remaining management modules, full role/permission system, reporting/export, Redis, password resets, CI/CD, Playwright, production TLS setup, and many security/operations items.
