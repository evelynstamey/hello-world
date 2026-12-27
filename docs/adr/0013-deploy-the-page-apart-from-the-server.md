# Deploy the page apart from the server

The page and the data it displays are two Cloudflare Pages projects. `helloworldcorp` holds the built page, which the Owner uploads from the laptop with `mise run deploy-page`. `helloworldcorp-data` holds the drawings and Provenance Records, which the Publisher uploads from the server when a Current Letter changes. The page reads the data from the other project's address.

At first one project held both. An upload replaces a whole project, so the Publisher's image contained the built page, every new Letter uploaded the page again, and a change to the page needed a deployment to the server. [ADR 0005](0005-react-page-with-drawings-as-textures.md) says that the page can change without touching the Publisher, and now it can. In the other direction, swapping a Supplier or changing QA's rules cannot touch the page's code.

A deployment to the server now replaces code and nothing else, so `mise run deploy` no longer runs `work`. It used to, because that was how a new page was uploaded, and it then waited for every open Order. An Order for "d" could have held it until night.

This extends [ADR 0011](0011-host-the-page-on-cloudflare-pages.md) and [ADR 0012](0012-deploy-from-the-laptop-with-secrets-on-the-server.md) and reverses neither.

## Considered Options

- **One project with two commands:** the laptop would have to download the live data and upload it again with each new page, and could overwrite a Letter published in between.
- **Cloudflare R2 for the data:** made for storing files, but its free public address is rate limited and not meant for production. Any other address needs a domain.
- **A second Cloudflare account for the data:** the only way we found to stop a Cloudflare API token stolen from the server from changing the page. It is one more account to look after, and can be added later.

## Consequences

- The format of `greeting.json` is all that the page and the Publisher share, and they are deployed at different times. Add a field to the data before the page uses it, and stop using it on the page before removing it from the data.
- A change to that format reaches Visitors when the Publisher next publishes, not when the server is deployed.
- Orders that are open during a deployment to the server wait until `work` next runs. A timer on the server must do that. Until it is built, the Owner does.
- The page must be told the data's address when it is built. `scripts/deploy-page` holds it, and refuses to run without it or when no Greeting is published there.
- The server's Cloudflare API token can still change both projects, as ADR 0011 accepts.
- A Visitor who opens a drawing by itself is at the data's address. If QA ever missed a script in one, it could not act on the page.
