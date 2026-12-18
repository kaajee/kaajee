# GitHub profile refresh

- [x] Confirm the approved Developer Terminal + Activity design.
- [x] Write and review the implementation plan.
- [x] Implement the terminal header and README.
- [x] Implement and test contribution calendar generation with actual public data.
- [x] Implement and validate automatic GitHub Actions refresh locally.
- [x] Verify the README with GitHub's Markdown API and validate both chart variants.
- [ ] Activate the profile and check the first live workflow run.

## Review

- All 25 original technologies are preserved, and the renderer supports the three expandable sections and theme-aware chart images.
- Initial public data: 370 day records, 217 contributions. The dark and light SVGs use identical daily dates, counts and levels.
- All 13 generator tests and the local publication simulation passed. Local generation uses anonymous public data. GitHub Actions uses its repository token with an anonymous fallback.
