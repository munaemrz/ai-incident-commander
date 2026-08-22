# Security Policy

## Reporting a vulnerability

This is a portfolio project, not a production system with a user base, but
if you find a real security issue (not a documented limitation — see the
README's Limitations section and `docs/architecture/`), please open a
private report via GitHub's "Report a vulnerability" (Security tab) rather
than a public issue, so any real users have time to react before details are
public.

## Scope and honest limitations

This project intentionally does **not** implement everything a real
production deployment would need — see the README's Security Model and
Limitations sections for the current list (e.g. auth hardening, rate
limiting, secrets management beyond environment variables). These are
documented gaps, not undiscovered ones.

## What is enforced today

- No tool executes arbitrary shell commands; every tool call is typed,
  validated, and goes through an allowlisted registry (see
  `docs/adr/0001-single-backend-package-not-a-multi-package-workspace.md`
  and the tool-layer ADR once the tool layer lands).
- Remediation actions require explicit human approval before execution —
  an LLM can recommend an action but cannot cause it to run (see
  `aic.domain.remediation` and its ADR).
- RBAC is enforced server-side on every endpoint, not just hidden in the
  frontend.
- Secrets (API keys, JWT signing key, DB credentials) are read from
  environment variables only; `.env` is git-ignored, and `.env.example`
  contains no real secrets.
