# GitHub profile design

## Intent

Kevin wants visitors to recognize him as a professional, creative backend engineer with a passion for technology. The profile should feel clean, approachable, and interactive. Keep the existing English content grounded in his actual skills and experience.

## Approaches

| Approach | Trade-off |
| --- | --- |
| Systems Blueprint | A technical architecture illustration emphasizes backend engineering but is less personal. |
| Developer Terminal | A terminal-inspired introduction and expandable technology directories provide a more distinctive, personal presentation. |
| Engineering Portfolio | A conventional portfolio layout is easy to scan and includes a dynamic contribution calendar. |

Kevin chose Developer Terminal with the contribution calendar from Engineering Portfolio. The revised mockup combines those two concepts.

## Design

- Use a terminal-inspired header with an animated cursor, an English introduction, and an explicit Backend Engineer title. Keep motion restrained and provide descriptive alternative text.
- Present the primary technologies in a compact YAML-inspired listing. Expandable sections modeled on terminal directory commands retain the additional technologies from the current README.
- Display a twelve-month GitHub contribution calendar using a muted green palette. The calendar links to Kevin's GitHub profile, where visitors can explore the underlying contribution activity.
- Keep the LinkedIn link as the primary contact option. The selected mockup omits the profile-view counter for a cleaner footer.
- Use dark and light variants for the chart. The terminal header uses a consistent dark terminal palette in both GitHub themes.

## Implementation proposal

Use GitHub-rendered Markdown, native <details> sections, and a small local SVG asset for the terminal header. A Python generator and scheduled GitHub Actions workflow will fetch actual publicly visible contribution calendar data via GitHub's GraphQL API and generate light and dark SVG calendars daily. Publish the generated charts on a dedicated assets branch, with manual workflow dispatch for troubleshooting. Initialize the charts before publishing the README link. Keep the previous successful charts if a refresh fails, and display a link to the native GitHub profile as a fallback.

The workflow should use the built-in GitHub token with only the permissions needed for querying and publishing. Confirm its access to public contribution data during implementation. If the GraphQL request fails or returns unusable data, fetch the anonymous contribution calendar directly from GitHub, which is also the source for local generation. Chart generation must never embed personal tokens or private repository names. Avoid external widget hosting, custom web pages, or guest submissions.

## Acceptance criteria

- Profile remains readable in GitHub light and dark mode, with a clear Backend Engineer identity.
- The terminal header has restrained animation and a useful static/accessible fallback.
- All the existing technologies remain discoverable, and each collapsed section opens using native GitHub interaction.
- Contribution charts represent real publicly visible GitHub data, have an accessible description, and update without manual README edits.
- Links, image references, the generator, and workflow are verified before the profile is published.

## References

- [GitHub collapsed sections](https://docs.github.com/en/get-started/writing-on-github/working-with-advanced-formatting/organizing-information-with-collapsed-sections)
- [GitHub profile README and theme-aware images](https://docs.github.com/en/get-started/writing-on-github/getting-started-with-writing-and-formatting-on-github/quickstart-for-writing-on-github)
- [GitHub GraphQL contribution calendar](https://docs.github.com/en/graphql/reference/users)
- [GitHub Actions scheduled workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)
