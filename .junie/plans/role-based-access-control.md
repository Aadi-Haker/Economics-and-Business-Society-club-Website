---
sessionId: session-261217-143131-saup
---

# Requirements

### Overview & Goals
Expand the existing account and authorization foundation into secure, least-privilege access for Super Administrators, Administrators, BOD Members, Executive Members, and Regular Members. Privileged accounts are provisioned only by a Super Administrator; public account creation, if enabled, can create only Regular Members.

### Role Capabilities
- **Super Administrator:** Full control of existing website features, system settings, role/account management, assignments, and audit records.
- **Administrator:** Operational management of membership applications, member records, content, events, galleries, registrations, reports/exports, and contact replies; cannot manage privileged roles/accounts, core settings, or audit records.
- **BOD Member:** Read-only member directory and event/report access, report exports, and approval/rejection of events and announcements; cannot manage accounts, settings, or arbitrary content.
- **Executive Member:** Access only to events assigned to them, including the minimum event registration information and event-linked tasks needed to run those events; no global member directory, unrelated personal data, or settings.
- **Regular Member:** Member sign-in, own basic profile, public content, and event registration; no administration panel.

### Provisioning and Security Requirements
- Super Administrators assign privileged account email/login IDs and one-time temporary passwords; password hashes only are persisted, and password change is mandatory at first login.
- Member self-registration always assigns the fixed `member` role server-side; clients cannot choose privileged roles.
- Enforce authorization in backend APIs, not only in dashboard visibility. Keep current HTTP-only session cookies, CSRF protection, password hashing, rate limits, and session revocation behavior.
- Record account/role/status changes, event assignments, approvals, exports, and deletions in the activity log without recording passwords or other secrets.

### Scope Boundaries
- Add an approval workflow for existing events and announcements and event-scoped Executive assignments/tasks.
- Defer finance records, meeting minutes, resolutions, proposal management, and committee/project subsystems: these do not currently exist in the project and were excluded from this delivery scope.
- Preserve the existing bootstrap path for the first Super Administrator.

# Technical Design

### Current Implementation
- FastAPI routes and session/auth helpers are concentrated in `backend/app/main.py`; `require_user`, `require_csrf`, and `require_role` currently protect APIs using hard-coded role-name sets.
- `backend/app/models.py` already defines `Role`, `Permission`, and `RolePermission`, but `User.role` is currently a string and runtime checks do not use the normalized permission tables. Migration `backend/migrations/versions/0006_rbac_notifications_settings.py` seeds four legacy roles and coarse permissions.
- `backend/app/main.py` provides hashed-password login, HTTP-only sessions, CSRF checks, account invite/update endpoints restricted to `super_administrator`, and activity logging. Current invitations let users set their own password through a one-time link.
- `admin/index.html` and `admin/admin.js` provide the vanilla-JavaScript administrator dashboard and account invitation UI. `frontend/src/App.tsx` provides the React public site. `backend/tests/test_api.py` and `frontend/e2e/` contain existing regression coverage.
- Existing entities include users, member directory entries, events, event registrations, announcements, and activity logs. There are no member-login profiles, event assignments/tasks, or content-approval records.

### Key Decisions
- Make the existing role/permission catalog authoritative: migrate `User.role` values safely to a role relationship and use a centralized permission check in `backend/app/authorization.py`; retain legacy `editor` and `viewer` roles with non-escalating grants until they can be explicitly reassigned.
- Add event-scoped assignment checks rather than a generic resource-policy engine. Executive access is constrained to existing events; event-linked tasks are not a general project/committee subsystem.
- Keep the existing session and CSRF model. A Super Administrator supplies a temporary password at account creation; the backend hashes it, marks the account for a mandatory first-login change, and never writes it to responses or audit logs.
- Keep login identity as the existing email field. Separate a member’s private self-service profile from the public `Member` directory records so account registration cannot publish or alter directory entries.

### Data Models / Contracts
- Link each `User` to one seeded `Role`; seed role grants for `super_administrator`, `administrator`, `bod_member`, `executive_member`, and `member`. Add fine-grained permissions for account/settings/audit management, operational content, directory and report reads/exports, event/announcement approval, event registration access, and assigned-event tasks.
- Add `EventAssignment(user_id, event_id, assigned_by, created_at)` with a unique user/event pair; only Super Administrators can provision privileged users and grant/revoke Executive event assignments.
- Add `MemberProfile(user_id, display fields...)` for a member’s own profile, `must_change_password` to `User`, and `EventTask(event_id, assignee_id, status, due_at, ...)` for work attached to assigned events.
- Add event/announcement approval records with submitter, reviewer, decision, timestamps, and optional note; enforce valid status transitions and ensure approved content is the only content published through approval-required paths.
- New backend contracts include `require_permission(permission: str)` and an optional event-scope check; account creation accepts email, role, and temporary password, while public member registration accepts profile credentials but never a role. A first-login password-change endpoint clears the forced-change flag and revokes older sessions.

### Proposed Changes
- Create an Alembic migration after `0007_contact_replies` to backfill existing role strings into the catalog, seed new roles/permissions, add profile/password-change, assignment, task, and approval tables, and preserve existing accounts without privilege escalation.
- Replace route-level `require_role` sets in `backend/app/main.py` with centralized permission checks and resource-scope filters. Continue enforcing a last-active-Super-Administrator invariant and revoke affected sessions when account access changes.
- Implement the fixed-role member registration/profile flow and the privileged Super Administrator create-account flow with mandatory first-login password replacement. Protect all privileged account management from Administrators, BOD Members, Executives, and Members.
- Add BOD read/export and approval actions for existing members/events/reports/announcements; limit Executive event and registration/task queries and mutations to assignments; retain current Administrator operations while preventing security-setting or privileged-role changes.
- Update dashboard and public UI affordances to match backend permissions; the UI is presentation only and never the authorization boundary.

### Architecture Diagram
```mermaid
graph LR
A[Member or staff UI] --> B[FastAPI session and CSRF]
B --> C[Permission policy]
C --> D[Role permissions]
C --> E[Event assignment scope]
C --> F[API routes]
F --> G[Users events tasks approvals]
G --> H[Activity log]
```

### File Structure
- Modify `backend/app/models.py`, `backend/app/schemas.py`, and `backend/app/main.py`; add `backend/app/authorization.py`.
- Add an Alembic migration under `backend/migrations/versions/` after `0007_contact_replies.py`.
- Update `admin/index.html` and `admin/admin.js`; extend `frontend/src/App.tsx` for member account/profile flows.
- Extend `backend/tests/test_api.py` and relevant Playwright specs under `frontend/e2e/`; update `API_DOCUMENTATION.md`, `DATABASE_SCHEMA.md`, and `SECURITY.md`.

# Testing

### Validation Approach
- Extend backend API tests to exercise authentication and authorization against every role and protected action; verify permissions are enforced server-side even when requests bypass UI controls.
- Test migration/backfill behavior for existing `super_administrator`, `administrator`, `editor`, and `viewer` accounts and confirm the last active Super Administrator cannot be removed or demoted.
- Add browser coverage for Super Administrator account creation, temporary-password first-login change, role-appropriate navigation, BOD approvals, Executive event scoping, and member self-registration/profile access.

### Key Scenarios
- Public registration cannot create `administrator`, `bod_member`, `executive_member`, or `super_administrator` accounts, even if a caller injects a role field.
- An Admin or BOD Member is denied account/role and core-setting changes; an Executive cannot read or modify an unassigned event; a Member cannot reach admin routes.
- BOD can read permitted directory/event/report data and approve or reject pending events/announcements, but cannot edit unrelated content or audit records.
- A new privileged account cannot use the temporary password after its mandatory change, and stored/logged data never contains the plaintext password.
- Account lifecycle, assignment, approval, export, and deletion actions produce attributable audit entries; secrets are excluded.

### Edge Cases
- Duplicate emails, inactive accounts, expired sessions, missing/invalid CSRF tokens, expired reset links, unauthorized role transitions, and empty event assignments.
- Role migration retains access only at the legacy level until explicitly reassigned; no existing Editor/Viewer account gains BOD or Executive permissions automatically.
- Approval races or repeated decisions do not publish rejected or stale content; event task and registration endpoints remain scoped after assignment removal.

# Delivery Steps

### ✓ Step 1: Add normalized roles and scoped workflow models
The database can represent the five requested roles, permissions, member profiles, event assignments/tasks, and approval history without losing existing accounts.
- Add the next Alembic migration after `0007_contact_replies.py` to backfill existing user roles, seed new roles/permissions, and preserve `editor`/`viewer` accounts with non-escalating access.
- Extend `backend/app/models.py` and `backend/app/schemas.py` for user-role relationships, `must_change_password`, member profiles, event assignments, event tasks, and event/announcement approval records.
- Add uniqueness, foreign-key, status, and decision-history constraints; cover migration/backfill behavior in `backend/tests/test_api.py`.

### ✓ Step 2: Enforce permissions and secure account lifecycle
Authentication and account APIs apply centralized RBAC, member-only public registration, and mandatory temporary-password replacement.
- Add `backend/app/authorization.py` with permission checks and resource-scope helpers; replace hard-coded role checks in `backend/app/main.py` while retaining session, CSRF, rate-limit, and last-Super-Administrator protections.
- Update Super Administrator account creation to accept an email/login ID, privileged role, and temporary password; store only its hash, require replacement at first login, and revoke sessions on account changes.
- Add public registration and own-profile endpoints that assign only `member`; test privilege-escalation payloads, credential lifecycle, inactive users, and denied roles in `backend/tests/test_api.py`.

### ✓ Step 3: Implement BOD approvals and Executive event scope
BOD can review and decide pending event/announcement approvals, while Executive APIs expose only assigned event data and tasks.
- Restrict directory reads, event reports, and report exports to the intended BOD permissions; preserve broader operational actions for Administrators and full access for Super Administrators.
- Add event-assignment management for Super Administrators and enforce assignment filters on Executive event, registration, and event-task read/write endpoints in `backend/app/main.py`.
- Implement submit/approve/reject status transitions for existing `Event` and `Announcement` records and write assignment, decision, and export actions to `ActivityLog`.
- Add backend regression cases for unassigned-event denial, BOD read-only boundaries, approval transitions, and audit entries.

### ✓ Step 4: Update dashboard and member-facing workflows
The dashboard and public app expose role-appropriate account, approval, event, task, and profile workflows without relying on UI-only security.
- Update `admin/index.html` and `admin/admin.js` for Super Administrator temporary-password provisioning and assignment management, BOD review/approval and report views, and Executive assigned-event registrations/tasks.
- Extend `frontend/src/App.tsx` with member registration, sign-in, and own-profile affordances while ensuring the server alone assigns the `member` role.
- Add Playwright coverage for account provisioning, first-login password replacement, member role restrictions, BOD approvals, and Executive isolation; document the role matrix and setup in `API_DOCUMENTATION.md`, `DATABASE_SCHEMA.md`, and `SECURITY.md`.

### ✓ Step 5: Add privileged-account hard deletion and immediate revocation
Super Administrators can permanently delete provisioned Admin, BOD, and Executive accounts; deleted account rows and authentication records are removed, while audit history remains attributable.
- Enforce a Super Administrator-only hard-delete API, prevent deleting the signed-in account, clean up dependent authentication and scoped records safely, and preserve an audit record with the deleted account ID and role.
- Ensure deleted accounts cannot authenticate or reuse existing sessions, including requests carrying previously issued cookies.
- Add a dashboard delete action with an irreversible confirmation prompt and regression tests for authorization, foreign-key/history preservation, audit attribution, row removal, login denial, and immediate session revocation.