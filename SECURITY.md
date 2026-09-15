# Security policy

## Reporting a vulnerability

If you find a security issue in this project (e.g. an auth bypass, injection
vulnerability, or a way to read/write data without a valid API key), please
**do not open a public issue**. Instead, report it privately via
[GitHub's private vulnerability reporting](../../security/advisories/new) for
this repository, or email jordan.polyak@gmail.com with details.

Please include:

- A description of the issue and its potential impact.
- Steps to reproduce, or a proof of concept if possible.
- Which component is affected (`ingest-api`, `collector`, or deployment
  config).

We'll acknowledge reports as soon as possible and follow up once the issue is
understood and a fix is available.

## Scope

This project is a small, self-hosted RF metadata pipeline. Relevant security
concerns include (but aren't limited to):

- Authentication/authorization bypass on `ingest-api` endpoints.
- SQL injection or other data-layer vulnerabilities.
- Anything that would let one deployment's collector key read data it
  shouldn't, or let an unauthenticated request write/read data.
- In a multi-site deployment: anything that lets one site's key read or
  write another site's data, or lets an all-sites (dashboard) key write at
  all — `site_id` is always resolved server-side from the presented API
  key and is never accepted as client input on a write path.

Issues in third-party dependencies (Kismet, rtl_433, FastAPI, etc.) should be
reported to those projects directly, unless this project's use of them
introduces the vulnerability.

## Accepted risks

- `POST /ui/login` (the web UI's shared-password login) has no rate
  limiting. This is accepted: it's a single shared password for a
  single-operator tool, not a multi-tenant service.
