# GitHub Profile Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement Kevin's approved Developer Terminal profile and automatically refresh a real-data contribution calendar.

**Architecture:** The README uses native Markdown and expandable HTML details with a repository-owned animated terminal SVG. A dependency-free Python script retrieves GitHub's contribution calendar and renders two SVG images, which a scheduled workflow publishes to a dedicated `profile-assets` branch.

**Tech Stack:** GitHub Flavored Markdown, SVG, Python 3.11+ standard library, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-19-github-profile-design.md`.

## Global constraints

- Use English for the public README. Retain all existing technologies and LinkedIn contact information.
- Use restrained animation with readable static text and alt text. Provide light and dark chart variants.
- Publish only genuine publicly visible contribution data. Never embed tokens or repository names in generated assets.
- Avoid hosted widget dependencies. Keep the previous asset revision if fetching or rendering fails.
- Generate charts before inserting remotely hosted chart references into the live profile.

## Review focus

- GitHub API failures and malformed calendar data must fail safely, with the public GitHub calendar available as a fallback.
- Partial first and last weeks and leap days must retain their actual calendar positions.
- The two chart themes must use identical dates and levels, including empty days, with contrast and readable labels.
- Workflow publication must bootstrap the generated branch, handle subsequent updates and avoid empty commits.
- README references and native expandable sections must function in GitHub's renderer.

## Task 1 — Terminal and README

**Files:** `README.md`, `assets/terminal.svg`.

- [x] Add the terminal SVG with a static title, role and body and a restrained cursor animation honoring reduced motion.
- [x] Rewrite README in the selected terminal style with a YAML code block, native details for additional technologies, theme-aware contribution image references, and LinkedIn link.
- [x] Verify SVG parses and all prior technology names, contact and accessible image descriptions remain present.

## Task 2 — Contribution generation

**Files:** `scripts/update_contributions.py`, `tests/test_update_contributions.py`.

**Interface:** `python3 scripts/update_contributions.py --username kaajee --output-dir <directory> [--source public]`; writes `contributions-light.svg` and `contributions-dark.svg`. The default uses the GitHub token if provided, with a verified public-profile fallback. The public source is also used for initial assets.

- [x] Test actual-date positioning, partial weeks, leap years, invalid payload rejection and both light/dark SVG outputs using synthetic input. Test parsing of the native public contribution calendar and malformed-response rejection.
- [x] Implement calendar fetching and rendering with the standard library, producing the two expected SVGs only from complete validated data.
- [x] Run `python3 -m unittest discover -s tests -v`; all tests pass.
- [x] Generate an initial chart pair using the real anonymous public GitHub contribution calendar. Validate both SVGs and compare the date/count/level inputs against that calendar.

## Task 3 — Scheduled refresh

**Files:** `.github/workflows/contributions.yml`.

- [x] Configure daily scheduling, manual dispatch and workflow-level concurrency. Use `contents: write` for asset publication and the built-in token for the query.
- [x] Execute the generator before touching the output branch. Use a temporary checkout or repository for publishing; create `profile-assets` if absent and fast-forward it only when actual assets change.
- [x] Test the initial and subsequent publication behavior with a temporary local git remote, including a no-change run and failed generation.
- [x] Validate workflow YAML and permissions. Verify real chart data, markup and expected reference paths before committing and publishing the approved profile.

## Full verification

- [ ] Run unit tests, inspect SVGs visually, check formatting and compare the final README to the original technology list.
- [ ] Publish initial genuine chart assets to `profile-assets` before activating the README references.
- [ ] Verify workflow execution and the live README/profile if authorized and remote access is available; otherwise record the precise activation blocker.
