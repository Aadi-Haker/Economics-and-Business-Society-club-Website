# Database schema

SQLAlchemy models are defined in `backend/app/models.py`; Alembic revisions are in `backend/migrations/versions/`. Production requires PostgreSQL through `DATABASE_URL`. SQLite is used for local development and isolated API tests.

## Tables

| Table | Purpose |
| --- | --- |
| `users` | Display name, optional unique recovery email, unique alphanumeric User ID, Argon2id password hash, legacy role-name mirror plus required role foreign key, activation state, legacy password-update flag, soft-deletion timestamp, and creation time. User IDs are the sign-in identifier; recovery email is optional. Privileged-account deletion removes the user row; nullable historical references and audit metadata preserve attribution. Password hashes are never returned. |
| `roles` | Seeded system roles: super administrator, administrator, BOD member, Executive member, Member, plus legacy editor/viewer roles. Unknown legacy roles are retained without grants. |
| `permissions` | Named administrative capabilities such as application review, reports, and account management. |
| `role_permissions` | Unique many-to-many mapping from roles to capabilities; built-in grants are seeded and Super Administrators can manage safe custom-role grants at runtime. |
| `rbac_0008_created_objects` | Internal migration ownership records so downgrade removes only objects created by revision 0008; contains schema identifiers, not user data. |
| `admin_sessions` | HMAC-hashed session token and CSRF token, account foreign key, creation time, and expiry. Users can list and revoke their own sessions; token hashes are never returned by the API. |
| `password_reset_tokens` | HMAC-hashed one-time reset/setup token with expiry and used timestamp. |
| `membership_applications` | Applicant details, unique public reference, status, internal note, and timestamps. |
| `application_status_history` | Old/new status, optional note and acting user, and timestamp. |
| `contact_messages` | Sender details, message body, unique public reference, status, and timestamps. |
| `contact_replies` | Outbound response text, contact-message foreign key, administrator actor, and creation time. Replies are persisted only after successful mail delivery. |
| `notifications` | Email recipient, notification type/reference, delivery result, safe error summary, and send timestamp. Email failure does not roll back a submission. |
| `activity_logs` | Administrative action, entity category/reference, optional actor, safe structured metadata including actor identity and target user ID snapshots, and timestamp. Passwords and reset tokens are excluded. |
| `members` | Year-specific committee profile with required `bs_year`, globally unique slug, photo path, private contact fields, opt-in public-contact flag, sort order, and soft deletion; year/position edits do not mutate sibling-year profiles. |
| `member_years` | Registered BS committee/tenure years, creation time, and the single public active-year flag; a partial unique index prevents more than one active year. Existing member rows are assigned to BS 2082 by migration 0016; migration 0017 makes BS 2083 active while preserving the 2082 archive. |
| `events` | Event details, start/end, capacity, registration state, publication/approval state, and soft deletion. Public publication requires approval. |
| `event_registrations` | Attendee details, unique public reference, event foreign key, and unique event/email constraint. |
| `event_assignments` | Unique Executive-user/event assignment, assigning administrator, and creation time. |
| `event_tasks` | Task status, due date, and event/assignee; composite foreign key requires an active event assignment and cascades on assignment removal. |
| `event_approvals` | Event submitter, reviewer, approved/rejected decision, optional note, and timestamps; only one pending review per event. |
| `announcements` | News/announcement body, category, featured/scheduled/published/approval state, and soft deletion. |
| `announcement_approvals` | Announcement submitter, reviewer, approved/rejected decision, optional note, and timestamps; only one pending review per announcement. |
| `member_profiles` | Private self-service profile keyed to its account; separate from public committee directory entries. |
| `gallery_categories` | Unique gallery category name and slug. |
| `gallery_items` | Photo/video metadata, media and thumbnail paths, category, featured/publication state, and soft deletion. |
| `site_content` | Public page section, title/body/image, order, publication state, and soft deletion. |
| `system_settings` | Keyed configuration values with sensitivity flag, updater, and timestamps. Secrets should remain in environment configuration rather than this table. |

IDs are internal. Public APIs use content slugs or random submission references. Public committee contact fields are omitted unless a profile has explicitly enabled contact display.

## Migration workflow

From the repository root, set `DATABASE_URL`, then run:

```powershell
.\.venv312\Scripts\python.exe -m alembic -c backend\alembic.ini upgrade head
```

The migration environment inserts the backend directory into Python's import path so the command works from the project root on Windows and Linux. The current head is `0021_login_ids`. Revision 0018 retains the revision identifier already recorded by existing account/password databases; revision 0019 restores the current app's `must_change_password` column when it is missing, preserving existing account rows. Revision 0020 clears legacy forced-password-change flags for non-member accounts while retaining the member-specific flag. Revision 0021 ensures the optional `login_id` column and its unique index exist without removing existing IDs. Revisions 0002 and 0003 seed existing committee, events, and media only when the corresponding content table is empty. Revision 0005 adds site content and member/event soft deletion. Revision 0006 adds the initial RBAC catalog, notifications, and settings; revision 0007 adds contact-reply history; revision 0008 adds normalized role links, fine-grained grants, private profiles, event assignments/tasks, and approval history; revision 0009 adds a legacy user soft-deletion timestamp; revision 0010 adds safe structured audit metadata; revision 0011 adds email verification; revision 0012 removes placeholder events; revisions 0013 and 0014 update and restore the Executive Director portrait path; revision 0015 adds the Super Administrator-only custom-role management permission; revision 0016 registers BS member years, assigns existing members to 2082, and adds year indexes; revision 0017 activates BS 2083 without changing historical member assignments. Existing published events and announcements are backfilled as approved; legacy role users are linked without gaining BOD/Executive grants. Custom role definitions and grants use the existing `roles` and `role_permissions` tables. The migration regression tests include year-history, year-scoped CSV operations, and fresh SQLite migration. PostgreSQL execution still needs validation in a containerized or deployed environment.

Create a new revision with Alembic, inspect the generated DDL for SQLite and PostgreSQL compatibility, and never rewrite an applied migration. Take a verified database backup before production upgrades.

## Transactions, retention, and recovery

Public submissions and event registrations commit before email delivery. Account creation, password changes, and their audit records commit together. Gallery uploads are validated and stored outside executable application directories; database paths refer to persisted files. Password reset tokens are single-use, expire after 30 minutes, and are stored only as keyed hashes. Super Administrator password changes can revoke all target sessions. Super Administrator deletion of managed accounts is a hard delete: sessions, reset tokens, and scoped assignments are removed transactionally, while audit and eligible historical references are retained with nullable actor/target references. Audit metadata excludes passwords, reset tokens, and submitted message/article bodies.

No automatic personal-data retention or purge schedule is configured. The organization should define one before production. See [BACKUP_RESTORE.md](BACKUP_RESTORE.md) for backup and restore procedures.
