<div align="center">

<a href="https://www.normly.ai">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/normly-logo-dunkel.svg">
    <img src=".github/assets/normly-logo-hell.svg" alt="normly" width="420">
  </picture>
</a>

<h3>AI-powered norms and standards, open to everyone.</h3>

<a href="https://github.com/normly/web-app/actions/workflows/ci.yml"><img src="https://github.com/normly/web-app/actions/workflows/ci.yml/badge.svg?branch=develop" alt="CI"></a>
<a href="https://github.com/normly/web-app/tags"><img src="https://img.shields.io/github/v/tag/normly/web-app?label=version&color=9a6a12" alt="version"></a>
<a href="LICENSE"><img src="https://img.shields.io/badge/license-AGPL--3.0-9a6a12" alt="license"></a>
<a href="docs/guide/developer-onboarding.md"><img src="https://img.shields.io/badge/python-3.11%2B-3776ab?logo=python&logoColor=white" alt="python"></a>
<a href="docs/guide/self-hosting.md"><img src="https://img.shields.io/badge/container-ghcr.io-1f6feb?logo=docker&logoColor=white" alt="container"></a>
<a href="#status"><img src="https://img.shields.io/badge/status-early%20development-bf5b04" alt="status"></a>

[Website](https://www.normly.ai) &nbsp;•&nbsp; [Self-hosting](docs/guide/self-hosting.md) &nbsp;•&nbsp; [Developer guide](docs/guide/developer-onboarding.md) &nbsp;•&nbsp; [Architecture decisions](docs/adr/) &nbsp;•&nbsp; [Contributing](CONTRIBUTING.md)

</div>

---

normly makes knowledge about norms and standards as freely accessible as
the law allows — and builds an open, machine-readable reference graph on top
of it: which standards reference each other, what was superseded by what,
and which legal provision references which standard.

> [!WARNING]
> **Early development stage.** This repository is under construction.
> Early releases are available, but the API is not stable yet.

## Why

Anyone who wants to know which standard applies to a task, whether it's still
valid, and what it superseded, finds no good answer today. Standards are
scattered across different publishers, their cross-references are nowhere
captured in a machine-readable way, and many freely available texts —
accident-prevention regulations, technical rules, EU directives — are public
in principle but hard to find in practice.

normly is built for the people who work with this material every day:
skilled trades, planning, occupational safety, and small to medium
businesses.

## What's free and what isn't

normly follows an **open-core model**. The line runs through content, not
through the access path.

| 🔓 Free | 💼 Paid |
|---|---|
| The core and the reference graph | Managed hosting with an SLA |
| Official works, DGUV Regeln, BAuA technical rules | Compliance instances with an audit trail |
| EU directives via EUR-Lex, open standards | Integrations into CAD and ERP systems |
| Usable without an account, without payment, self-hostable | Instances with contractually licensed full texts of standards |

The free part covers all content that may be freely redistributed.

Copyrighted full texts are **not** redistributed freely. Where they are
processed, that happens on a contractual basis — with revenue share for the
publishers.

What normly explicitly does **not** do: no personalized advertising, no user
profiles for advertising purposes, no scraping of commercially exploited
standards catalogs.

## Licenses

| Component | License |
|---|---|
| Core (server, application) | AGPL-3.0 |
| Client SDKs, API specification | Apache-2.0 |
| Data and reference graph | ODbL |
| `normly` trademark | see [TRADEMARK.md](TRADEMARK.md) |

The AGPL applies when someone modifies and operates the server itself. A
third-party system that talks to a normly instance over the HTTP API is a
separate program and unaffected — integrations are explicitly welcome.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for the contribution process, branches,
pull requests, and DCO. Please **do not** report security vulnerabilities as
an issue — see [SECURITY.md](SECURITY.md).

## Where the code lives

Source code, contributions, CI/CD, and the container registry for the free
core live on **GitHub**: [github.com/normly/web-app](https://github.com/normly/web-app)
(ADR-021) — easier collaboration was the reason for the move back. Operations,
user data, and the future standards knowledge base stay separate from that
and remain exclusively on STACKIT infrastructure in Germany.

Container images are published to `ghcr.io/normly/web-app`, signed and
reproducible (ADR-023); see [docs/guide/self-hosting.md](docs/guide/self-hosting.md).

## Documentation

| | |
|---|---|
| [docs/srs/](docs/srs/) | Requirements (SRS/SDD), 80 requirements |
| [docs/adr/](docs/adr/) | Architecture decisions with rationale |
| [docs/normly_processing-chain.svg](docs/normly_processing-chain.svg) | From source to delivery |
| [docs/normly_development-phases.svg](docs/normly_development-phases.svg) | Phase plan |
| [Developer onboarding](docs/guide/developer-onboarding.md) | Contributor entry point, repository map, and how specifications are maintained |
| [AGENTS.md](AGENTS.md) | Repository-wide instructions for contributors and coding agents |

If you want to understand **why** something is the way it is: `docs/adr/`
is the right place to start.

## Status

First working prototype: December 2026. The reference graph is built from
freely accessible sources — it needs no licensing agreement.

---

<sub>normly is an independent project and has no affiliation with DIN, VDI,
ISO, CEN, or other standards organizations.</sub>
