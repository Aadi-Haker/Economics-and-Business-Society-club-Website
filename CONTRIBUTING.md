# Contributing

## Development setup

Follow `INSTALLATION.md` for Python and Node setup. Install backend dependencies from `backend/requirements.lock` and frontend packages with `npm ci` in `frontend/`. Apply Alembic migrations before starting the API. Keep environment files and credentials out of commits.

## Change guidelines

- Preserve CCRC EBS branding, approved logos, supplied portraits, and navy/gold styling.
- Keep applicant and message data private; public routes should expose only approved fields and random references.
- Enforce validation and authorization on the server for every write.
- Make schema changes through Alembic migrations; do not silently drop data.
- Use safe text rendering and never inject untrusted HTML.
- Do not add unapproved media, default credentials, real secrets, or claims about integrations that are not implemented.

## Before submitting

Run `python -m pytest backend/tests -q`, `npm run build`, and `npm run test:e2e` from `frontend/`. For schema changes, verify a fresh migration against a disposable database. Report any checks unavailable in the development environment.
