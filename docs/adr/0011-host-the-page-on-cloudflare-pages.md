# Host the page on Cloudflare Pages' free plan

The page and the Published Greeting's files are hosted on Cloudflare Pages, on the free plan, with no payment card attached. This keeps them apart from the server, as [ADR 0004](0004-publish-the-greeting-as-static-files.md) requires. Requests for static files are free and unlimited, so a busy day or an attack on the page should not create a bill. The server uploads the files with Direct Upload, because the Letters come from the database and not from the repo.

Cloudflare's documentation was checked in December 2026. It does not say whether the free plan needs a payment card, so confirm that when creating the account. If it does, revisit this decision.

## Considered Options

- **Cloudflare Workers static assets:** also serves static files for free, and Cloudflare now recommends it for new sites. Pages is not marked as deprecated, and the Owner chose it. Workers is the first alternative if that changes.
- **GitHub Pages:** also free, but not compared in detail.
- **DigitalOcean Spaces:** charges for traffic above its allowance, and we found no way to cap that.
- **The Droplet:** costs nothing extra, but the page would go down with the server, which ADR 0004 rules out.

## Consequences

- The free plan lists 500 deployments a month, and it is unclear whether Direct Upload counts towards them. Assume that it does. One deployment for each Position each day is at most 310 a month, which leaves 190 for Replacement Orders and changes to the page. A longer Greeting could need several Letters in each deployment.
- The server must hold a Cloudflare API token with permission to edit Pages. We found no way to limit it to one project, so the Cloudflare account must hold nothing beyond this project, as [ADR 0003](0003-build-our-own-sandbox.md) requires of the server. Only the part that uploads the files receives the token.
- A deployment is a whole site, so the Publisher uploads the built page together with the Greeting. Its production image therefore holds the page and Wrangler, Cloudflare's upload tool.
- Someone who steals the token can change the page, so the Owner's kill switch includes revoking it.
- Use static files only. Pages Functions have their own daily limit, and the page does not need them.
- A Direct Upload project cannot switch to deploying from Git later. That would need a new project.
- The page gets a `pages.dev` address, so no domain has to be bought.
