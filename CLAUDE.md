# CLAUDE.md

Guidance for Claude Code in this repository. Keep this file short and current.
Anything marked `TODO` is an assumption to confirm with the team.

## Project overview

Web application for water-damage restoration companies (German market). Teams manage
projects, field appointments, quotes, invoices, devices and documents.

Stack: Django (Python) with server-rendered templates, HTMX for interactivity,
jQuery/Bootstrap/Select2/Chart.js for UI widgets, WebSockets for live updates
(Django Channels with `InMemoryChannelLayer` for local dev), WeasyPrint for PDFs.
There is no JS build step: static files are plain JS/CSS. A service worker provides
offline forms and push notifications.

Money, permissions and customer data are involved. Correctness matters more than speed.

## Domain glossary (German terms appear in code and UI)

- **Projekt**: the damage case at one address (customer, building, tenants, insurer).
- **Auftrag**: one job inside a project, owned by a department (leak detection, drying, repair).
  Reports, photos, documents and appointments belong to the Auftrag, not the Projekt.
- **Angebot**: quote. **Arbeitsnachweis**: work record. **Rechnung**: invoice.
- **Benutzer** is a login with rights. **Mitarbeiter** is an employee record that may have no login.
- **Gerät** is a serialized device that is set up and taken down. **Material** is consumable stock.
- **Standort**: location/branch. Visibility is scoped by the location on the *user* profile.

## Commands

- Install: `.venv\Scripts\pip.exe install -r requirements.txt`
- Run backend: `.venv\Scripts\python.exe manage.py runserver`
- Run all tests: `.venv\Scripts\pytest.exe`
- Run one test: `.venv\Scripts\pytest.exe path/to/test_file.py::test_name`
- Lint and format: `.venv\Scripts\ruff.exe check . ; .venv\Scripts\ruff.exe format .`
- Browser tests (offline/service worker flows): TODO (for example Playwright)
- Migrations: `.venv\Scripts\python.exe manage.py makemigrations`, then review the generated file

Run tests and lint before declaring any task done. If something fails, fix it or report it.

## Workflow

1. For anything beyond a small fix, write a short plan first (what changes, which files,
   which tests) and wait for approval.
2. Write or update tests together with the code. Prefer test-first for bugs: reproduce, then fix.
3. Keep changes small and focused: one feature or fix per branch. Do not refactor unrelated code.
4. Summarize what changed, what was tested, and what you did not verify.

## Hard rules (never do these)

- Never bypass or weaken permission checks to make a test or feature pass.
- Never edit an existing migration that has been committed. Add a new one.
- Never modify a booked or locked invoice in place. Corrections go through cancellation
  (Storno) or credit note (Gutschrift).
- Never commit secrets, credentials or customer data. Use environment variables and fixtures.
- Never delete or rewrite tests to make them pass. If a test is wrong, explain why first.
- Never run destructive commands (`flush`, `reset_db`, dropping tables) against any non-local database.
- Never invent tax, accounting or legal rules. Ask when unsure.
- Never change the service worker or offline queue without a written plan and human review.
- Never introduce a JS framework, bundler or new frontend dependency without asking first.

## Backend conventions (Django)

- Business rules live in service functions or model methods, not in views or templates.
- Every view must enforce permissions on the server. Hiding something in the UI is not enough.
  This includes HTMX fragment endpoints, which are directly reachable URLs.
- Use the ORM and `select_related` / `prefetch_related` to avoid N+1 queries on list views.
- Wrap multi-step writes (booking an invoice, assigning devices) in `transaction.atomic`.
- Money uses `Decimal`, never `float`. Round only at defined points.
- Type hints on new functions. Domain terms stay in German where they already are.
- Do not swallow exceptions. Integration failures (DATEV, email, Magicplan, DocuWare) must be
  logged and visible to the user, never silent.

## Frontend conventions (Django templates + HTMX)

- Prefer HTMX over custom JavaScript. A fragment endpoint returns an HTML partial, and the
  page swaps it in with `hx-get` / `hx-post`, `hx-target` and `hx-swap`.
- Keep `hx-target` ids stable and unique. Renaming an id can silently break a swap.
- Partial templates must render correctly on their own and inside the full page.
- Fragment views check permissions and return appropriate status codes. Use htmx response
  headers (`HX-Redirect`, `HX-Trigger`) instead of ad-hoc JavaScript where possible.
- Forms rely on Django's CSRF protection. Do not disable it or exempt views to fix an error.
- Plain JS lives in the static folder, loaded with `<script>` tags, no modules or bundler.
  Match the existing style (ES5-compatible, no framework, German comments where present).
- Do not duplicate business rules in JavaScript. The server is the source of truth.
- UI must work on phones: field staff use it on site.

## Offline forms and service worker (high risk area)

Forms opt in with `data-offline-formular="<key>"` and `data-offline-titel="<title>"`.
Drafts autosave to IndexedDB, expire after 14 days, and unsent forms go into a queue that is
sent when the connection returns. The queue file runs in both the page and the service worker
(`importScripts`), so it must not touch the DOM or depend on any library.

- Queued data can include signatures and uploaded files (stored as blobs).
- A CSRF token is refreshed via `/offline/csrf-token`. Handle expired tokens and sessions.
- Retries must be safe: a submission that is sent twice must not create duplicate records.
  Enforced via server-side `IdempotencyRecord` keyed by client UUID.
- Consider what happens when server rules or permissions change while a form is queued.
- Any change here needs a browser-level test and human review.

## Permissions model (read before touching access logic)

- General groups build on each other: Außendienst, Bauleitung, Innendienst, Management.
- Specialist rights (quote, invoice, accounting, archive) are granted per person and are NOT inherited.
- External users see only projects matching their assignments (property manager, insurer,
  agency, subcontractor, customer). No assignment means no access.
- External document visibility needs both a user right and a per-document flag.
- Field staff (Außendienst) must never see prices or invoices.

Any change here needs a test in the permission matrix (role x action x expected result).

## Invoicing rules

- States: draft, booked, locked. Only booked invoices are final, and booking needs an account number.
- Tax rate comes from the booking account (for example 0% reverse charge under section 13b).
- Payment terms and discount come from the customer record.
- E-invoice XML must validate against the official schema in CI.
- Reminder level is computed from the customer's payment term. There is no scheduled dunning run.

## PDFs (WeasyPrint)

- Templates live in `templates/billing/pdf/`. Keep layout in CSS, content in templates.
- Letterhead is an image background per location (JPG/PNG, A4 aspect ratio).
- Changes to PDF templates need a snapshot or smoke test that renders a sample document.
- Draft invoices must show "Rechnungsentwurf" until booked.

## Testing expectations

- New behavior needs tests. Bug fixes need a regression test.
- Prioritize tests on: permissions, invoice lifecycle, quote-to-invoice flow, imports, PDF rendering.
- Test HTMX endpoints with Django's test client: assert status, permissions and key HTML in the
  returned fragment, with and without the `HX-Request` header.
- Offline and service worker behavior needs browser-level tests, not just unit tests.
- Use factories or fixtures for test data. Never rely on production data.
- Keep tests fast and deterministic. No network calls; mock external integrations.

## Human review is required for

- Anything touching invoices, accounting, taxes or DATEV export
- Permission or role changes, including new fragment endpoints that expose data
- Database migrations
- Authentication, sessions and CSRF handling
- Service worker, offline queue and push notification code
- Dependency upgrades

Flag these clearly in your summary so a person reviews them carefully.

## When unsure

Ask a short clarifying question or state your assumption explicitly. Prefer a small
reversible change over a large speculative one.
