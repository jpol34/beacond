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

Issues in third-party dependencies (Kismet, rtl_433, FastAPI, etc.) should be
reported to those projects directly, unless this project's use of them
introduces the vulnerability.
