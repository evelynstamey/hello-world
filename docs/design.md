# The Hello World Corporation: design and build plan

**Status:** design settled. Week 1 is built: the scaffolding, Contract, Contract tests, Publisher, QA's code checks, seven Stand-ins and a plain page with Provenance Records. `mise run up` publishes "Hello World" on a laptop with Docker Compose and no AI. Week 2 is built: `mise run deploy` puts the Corporation on a server and `mise run deploy-page` uploads the page to Cloudflare, each ending with a check of the live site ([production.md](production.md)). The Greeting is public, the daily schedule publishes a new one, and the server's speed limit and restart have been checked. Each container has a memory limit. Week 3 has started: the AI Gateway runs beside the other parts, and the Publisher asks it what each Order Attempt cost ([gateway.md](gateway.md)). It is on the server with the first two real Suppliers, and their Letters are on the public page. In a test there, with the W Supplier Seat's daily limit set to $0, the AI Gateway refused the hat's calls and that Order failed, while the summarizer still made an l (28 December 2026, UTC). [The Suppliers](#the-suppliers) table says which Supplier Seats have a real Supplier. QA does not use AI yet, and a Provenance Record does not show cost yet. Nothing else from week 3 onward is built.

Terms in capitals are defined in [CONTEXT.md](../CONTEXT.md). The reasons behind the biggest decisions are in [docs/adr](adr/).

## The idea

A web page says "Hello World" in large colorful letters. Behind it, seven siloed AI Suppliers each make the Letters for one Character by an absurd method, and a Publisher who controls none of them has to ship the result.

The product is a joke and the engineering is not. Everyone knows the right answer to "Hello World", so any failure is clearly the platform's fault.

## What people see

- **The Published Greeting:** ten colorful Letters and nothing else.
- **The Trapdoor:** clicking a Letter opens its Provenance Record. The browser console prints a short memo from the Corporation linking to the repo.
- **The Provenance Record:** recorded facts (Supplier, Order, Order Attempts, Supplier Rounds, QA rejections, tokens, cost, time) plus pre-written jokes chosen by code. No AI-written text appears in it.
- **No way to order:** the page has no button or login, so a Visitor can never submit an Order. The Owner submits [Replacement Orders](#replacement-orders) by typing a command on the server.

## How it works

```mermaid
flowchart LR
    T[Daily schedule] -->|Bulk Order| P[Publisher]
    O[Owner] -->|Replacement Order| P
    P -->|Order Attempt| S[Suppliers, one per Supplier Seat]
    S -->|Letter, evidence, time, Supplier Rounds| P
    P --> Q[QA]
    Q -->|approve or reject| P
    P -->|publish Current Letters| W[Static page and records]
    S --> G[AI Gateway]
    Q --> G
    P --> G
    S --> R[Sandbox runner]
    V[Visitor] --> W
```

| Part | Job |
|---|---|
| **Publisher** | Gets one Letter for each Order, sends it to QA and handles failures. When a Current Letter changes, publishes the Greeting as data for the page to display. Built with LangGraph. |
| **Suppliers** | One service per Character, in plain Python, all meeting the same Contract. |
| **QA** | Code checks that the delivery obeys the Contract. It also checks the Character, size and safety of the drawing. AI then checks that it is readable (from week 3). |
| **AI Gateway** | The only part holding an AI key. It identifies the caller, records tokens and cost for each Order Attempt, and enforces spending limits. It is our own service ([ADR 0016](adr/0016-write-our-own-ai-gateway.md)). The server and the laptop each run one, with different keys ([ADR 0015](adr/0015-separate-ai-limits-for-production-and-development.md)). |
| **Sandbox runner** | The only part allowed to start containers. It runs AI-written code and returns the output. |
| **Page** | A static React site. Displays the Current Letters and their Provenance Records. It is deployed apart from everything else ([ADR 0013](adr/0013-deploy-the-page-apart-from-the-server.md)). |
| **Database** | Postgres. Holds Orders, Order Attempts, QA verdicts, costs, Approved Letters, and which one is the Current Letter in each Position. Provenance Records are built from it. The AI Gateway keeps its records of AI calls in a database of its own here, and the Publisher asks it for them. |

### The Contract

The Publisher makes an ID for each Order Attempt, sends it in the request that starts the work, then checks for the result. Nothing assumes a quick answer, because "d" works only at night. Every delivery contains:

1. The Character
2. A colorful SVG drawing
3. Evidence of how it was made
4. The time and Supplier Rounds it used

The Order Attempt ID does two jobs ([ADR 0009](adr/0009-publisher-makes-the-order-attempt-id.md)):

- **Cost:** the Supplier sends it to the AI Gateway with each AI call, so the cost of one Letter is known even when a Supplier has several Orders open.
- **Duplicates:** a Supplier ignores a second request to start the same Order Attempt, so a Publisher that stops halfway can safely ask again.

The other Procurement Stats are not part of the delivery. The AI Gateway records tokens and cost for each Order Attempt ID, the Publisher asks it for them when the Order Attempt ends, and the Publisher counts Order Attempts. A Letter's recorded cost is what its Supplier spent.

**To swap a Supplier:** build a service that passes the Contract tests, then change which Supplier fills that Supplier Seat in a configuration file. The Publisher's code does not change.

### The Suppliers

| Supplier Seat | Filled by | Method | Main risk | Safeguard |
|---|---|---|---|---|
| **H** | Stand-in | An engineer agent writes code that draws an H | Unsafe code | Sandbox |
| **e** | Stand-in | A statistician agent writes code to find the most common letter in a public-domain novel | Unsafe or wrong code | Sandbox, QA |
| **l** | `summarizer` | Summarizes the start of the Wikipedia page for "L", its first 1,000 characters, in one letter | Prompt injection from the page | Page treated as data; answer limited to one character; access to Wikipedia only |
| **o** | Stand-in | One agent draws a circle; another certifies whether it is an "o", a zero or a circle | The judge is wrong | Labeled test set |
| **W** | `hat` | Draws from a hat of `W`, `w`, `VV` and `ω`, asking "is this the letter W?" until the answer is yes | The judge is wrong, or never says yes | Labeled test set; maximum 100 draws |
| **r** | Stand-in | Interviews a pirate who insists on "the C" | The conversation never ends | Turn limit |
| **d** | Stand-in | Accepts only correctly completed forms, through MCP tools, and works only at night | Long waits | Saved state; the Publisher resumes later |

The hat needs about two draws on average, which keeps its AI calls few. Its `W` and `w` are both the letter wanted, so the W that Visitors see may be either.

Each Bulk Order needs three Letters for "l" and two for "o", so one bad Supplier can affect several Positions.

### The daily schedule

Two systemd timers on the server run the Publisher's commands. One submits a Bulk Order each day, and the other runs `work` every five minutes. `work` picks up whatever is open, so Orders left by a reboot or a deployment need nothing else. The Publisher stays a command: it takes no memory between runs, and no container needs the power to start others. The units are in `scripts/schedule`, and [production.md](production.md#the-daily-schedule) says how to read their logs.

### Publishing

A Bulk Order is one Order for each Position, and no Order waits for another ([ADR 0006](adr/0006-publish-each-letter-independently.md)).

1. When QA approves a Letter, it becomes the Current Letter unless its Position already has one from a newer Order.
2. When a Current Letter changes, the Publisher rebuilds the static files from all the Current Letters in the database. Rebuilds run one at a time, so an older one cannot overwrite a newer one.
3. A new Greeting is not published until every Position has a Current Letter. This is the only time that one Position waits for another.

### When things go wrong

1. QA rejects a Letter. AI decides whether to start another Order Attempt with feedback or give up (from week 3; until then the Publisher always tries again). Code caps the number of Order Attempts. If AI is not available to decide, the Publisher gives up and the Order fails. Nothing good is lost, because QA has already rejected the Letter.
2. Every Order Attempt has a time limit. Passing it counts as a failure, so a Supplier that never answers cannot hold an Order open forever.
3. If QA cannot answer, the Order stays open and the Publisher asks again, because the Letter may be good. Every Order has an age limit of one day, counted from when it was submitted. Passing it fails the Order, so an outage cannot keep Orders open forever ([ADR 0010](adr/0010-open-orders-have-an-age-limit.md)).
4. If the Supplier still fails, the Order fails and the Current Letter stays. A change of Supplier does not affect this rule.
5. Each caller of the AI Gateway has a daily limit. When it is spent, the AI Gateway refuses that caller's calls, and the caller treats this as any other failure. If production's share of the AI Budget is spent, all AI calls in production stop. The Published Greeting stays up. Rules 1 to 3 decide what happens to each open Order, and the age limit stops them from piling up until the calls resume.

### Replacement Orders

The Owner connects to the server over SSH and runs two of the Publisher's commands, which week 1 already built:

1. `order 4` submits an Order for one Position. Positions count from 0 and skip the space, so 4 is the first "o". Without a number, `order` submits a Bulk Order.
2. `work` fulfils every open Order. If the Publisher is already working, this stops at once, and the working one takes the new Order.

The timer runs `work` too, so an `order` command alone is enough for someone who can wait five minutes.

There is no button, because it would need a login or a private page on the server, and only the Owner would use it.

### When Orders overlap

An Order for "d" can wait until night. The Owner can submit a Replacement Order for the same Position during that time.

1. For each Position, the Approved Letter from the newest Order is the Current Letter. The time when the Owner or the schedule submits the Order sets its age. The time of QA approval does not.
2. Each Letter records the Order that it came from, and the Provenance Record shows it.
3. The next Bulk Order is newer, so its Approved Letters replace those from earlier Replacement Orders.
4. When a Letter becomes the Current Letter, the Publisher closes every older open Order for that Position, because its Letter could never be shown. The closed Order counts as failed. The Publisher works on the newest Orders first, so older ones are closed before they cost more.

In supply chain terms, rule 1 is **supersession**, rule 2 is **pegging**, and "d" is a **long-lead item**.

### Security

- Each Supplier has its own container and cannot reach other Suppliers. Its Supplier Seat has a Gateway key and a daily spending limit, as QA and the Publisher do.
- Suppliers never hold an AI key and cannot start containers.
- Sandboxed code gets no internet, no credentials, a read-only filesystem, and limits on time, memory and processes. Its container is destroyed afterward.
- QA checks each drawing and rejects an unsafe one, but never changes it. Drawings are displayed only as images or image textures, so they cannot run scripts on the page. The check must still allow harmless animation. All page effects are code we write ([ADR 0005](adr/0005-react-page-with-drawings-as-textures.md)).
- The server accepts connections from the internet only over SSH, and only with the Owner's key. This is what stops anyone else from submitting an Order.

### Monthly budget: $50

- **AI Budget: $30.** Two workspaces in the Claude Console divide it, each with its own key and a monthly limit that Anthropic enforces ([ADR 0015](adr/0015-separate-ai-limits-for-production-and-development.md)):
  - **Production: $10.** Haiku 5.5 is the default, set per Supplier. At a generous 100 calls a day (3,000 tokens in and 1,000 out each), it costs about $2.40 a month. The rest covers any Supplier that needs a stronger model.
  - **Development: $20.** This includes evals.
  - **Each caller, each day:** $0.03 in production and $1 in development ([ADR 0016](adr/0016-write-our-own-ai-gateway.md)).
- **Hosting: $20.** One DigitalOcean Droplet at $12, plus tax, and Cloudflare Pages' free plan for the page.
- **Backstop:** buy at most $30 of AI credits at a time, with automatic reload turned off. Both workspaces spend the same credits, so before running evals, check that the balance covers what both may still spend that month.

### Hosting

Prices and billing rules were checked in December 2026. Buy nothing until week 2 is ready to deploy.

- **Server:** one Basic Droplet with a regular CPU, 2 GiB of memory and backups off. It runs everything except the page. Its price is fixed, and its charges stop adding up after 28 days' use in a month. Avoid v5 Droplets, which have no monthly cap.
- **Page and data:** two projects on Cloudflare Pages' free plan, with no payment card attached ([ADR 0011](adr/0011-host-the-page-on-cloudflare-pages.md)). They are apart from the server, as [ADR 0004](adr/0004-publish-the-greeting-as-static-files.md) requires, and from each other ([ADR 0013](adr/0013-deploy-the-page-apart-from-the-server.md)).

DigitalOcean's spend alerts do not cap spending, and we found no account-wide limit. These limits do the work instead:

- **Traffic:** the Droplet includes 2,000 GiB of outbound traffic a month, and more costs $0.01 per GiB. Limit the server's outbound speed to 5 Mbps before deploying any code. That is at most about 1,560 GiB a month, containers included. Someone with full control of the server could remove the limit, so it protects against bugs more than break-ins.
- **Account access:** never put a DigitalOcean personal access token on the server, because a bug or a thief could use it to create more resources.
- **Alert:** set one at $15, as a warning only.

There is no automatic kill switch, because it would need that personal access token. The Owner has a manual one:

1. Power off the Droplet from DigitalOcean's website. This stops its traffic and all the code on it. Billing continues and the data is kept.
2. If an AI key or the Cloudflare API token might be stolen, disable that key in the Claude Console and revoke the Cloudflare API token in Cloudflare. The server holds only the production key.
3. Destroy the Droplet only to end its charges or because it can no longer be trusted. This deletes the database, including every Order and Letter, unless there is a copy elsewhere.

The Published Greeting stays up throughout, but a thief with the Cloudflare API token can change it until that is revoked.

## How we prove it works

1. **Contract tests** every Supplier must pass before filling a Supplier Seat.
2. **Judge tests:** about 50 labeled images of "o", "0" and circles, plus a labeled set for the hat, to measure how often the AI judges are wrong. These are the first of our **evals**, which score how often an AI is right. Every agent that makes a judgment gets a small one when it is built, including QA's readability check, "l" resisting malicious pages, and how often the pirate gives up "R". Evals are run by hand on the laptop with `mise run eval <name>`, with the development key, when a prompt or model changes, because they cost money.
3. **Sabotage drills:** crash a Supplier, plant a malicious Wikipedia page, exhaust production's share of the AI Budget. The Published Greeting must survive each one. When the calls resume, only Orders less than a day old may continue.
4. **Goodbye World:** a second Greeting that reuses e, l, o, W, r and d and adds only G, b and y as Stand-ins. Success means no changes to the Publisher's code.

## Six-week plan

Based on 8-10 hours a week, or 48-60 hours in total. Every week ends with something that works.

| Week | Build | Done when |
|---|---|---|
| **1** | **First, scaffolding:** prepare the repo for development. **Then:** Contract, Contract tests, Publisher, QA's code checks, seven Stand-ins, a plain page with Provenance Records | The repo is ready to develop in, and "Hello World" ships on your laptop with no AI |
| **2** | Server, deployment pipeline, daily schedule, Replacement Orders over SSH | The Published Greeting is public and updates daily, the server's speed limit is shown to work, and everything restarts after the Droplet is powered off |
| **3** | AI Gateway with spending limits; separate AI limits for production and development; **l** and **W**; QA's readability check; first evals | Two real Suppliers are live and the limits are shown to work |
| **4** | Sandbox runner; **H** and **e** | AI-written code runs, and escape attempts fail |
| **5** | **d** with MCP; **o** with its judge test set | A Letter survives an overnight wait; judge accuracy is measured |
| **6** | Sabotage drills, Goodbye World, README and demo video; **r**, then one GPU effect on the page, if time allows | The project is ready to show to other people |

**If time runs short,** cut in this order: the GPU effect, then **r**, then **e**, then **o**. Supplier Seats without a real Supplier keep Stand-ins. Do not cut the sandbox, the judge tests or **d**, because they are the heart of the project.

Weeks 1, 2 and 5 are the tightest. If scaffolding runs long, finish the Provenance Records in week 2.

### Week 1 scaffolding

**Repo**

- One public GitHub repo with an MIT licence, public from the first push. Secret scanning must be working before that push.
- Changes go on short-lived branches and are merged through pull requests.
- **uv** manages Python 3.13 and its libraries, as one workspace of small projects, so each part installs only what it needs. 3.13 is the newest version LangGraph explicitly lists.
- **mise** installs the command-line tools, including uv, and runs common tasks such as `mise run setup`, `check`, `test`, `up` and `down`.

```text
contract/             shared message shapes, generated specification
contract-tests/       tests any Supplier must pass
publisher/            the LangGraph Publisher
gateway/              the AI Gateway
qa/                   checks on each Letter
suppliers/stand-in/   one codebase for every Supplier Seat with no real Supplier
page/                 the React page
publisher/wrangler/   the version of Cloudflare's upload tool
scripts/deploy        puts merged code and the secrets on the server
scripts/deploy-page   builds the merged page and uploads it to Cloudflare
scripts/schedule/     the server's timers for the daily schedule and `work`
scripts/git-hooks/    the push checks, and guards that keep agents off main
suppliers.toml        which Supplier fills each Supplier Seat
compose.yaml          runs everything locally
compose.production.yaml  what production changes
Dockerfile            builds one image for each Python package
page/Dockerfile       builds the page and serves it as static files
harness.py            runs QA and the Suppliers without Docker, for the tests
secrets/              local secrets, which git ignores
docs/
```

Each real Supplier is a folder in `suppliers/`, named for its method, such as `hat`. The tests find it by these names:

- **Name:** `suppliers.toml` calls it by its folder's name. It is the Python package of that name, with `_` for each `-`, in its `src` folder, and it has a `create_app` factory.
- **Tests:** they go in its `tests` folder. If it uses AI, `tests/fake_ai.py` there answers it in the end-to-end test ([tests/test_end_to_end.py](../tests/test_end_to_end.py) says what the file holds).
- **Evals:** they go in its `evals` folder.

A new one must still be listed in `pyproject.toml`, including the import boundaries, and given a service in `compose.yaml`. A test fails if the import boundaries miss one.

How the code inside each part is layered is in [ADR 0007](adr/0007-few-deep-modules-with-enforced-layers.md).

**Running locally**

- Docker Compose runs the Publisher, a Supplier for each Supplier Seat, QA, the AI Gateway, Postgres, the page and l's relay to Wikipedia. The Stand-ins share one codebase, and a setting tells each container its Character.
- `mise run up` builds the images, starts everything, submits a Bulk Order and waits until the Publisher has worked through it. The Published Greeting is then at `http://127.0.0.1:8080`, the only address open to the laptop. `mise run down` stops everything and keeps the database. A Supplier that uses AI needs the [development AI key](gateway.md#the-development-ai-key): without it, its Orders fail, so a new database has no Published Greeting.
- The Publisher is a command, not a server, so its container runs only while there is work. If one is already working, a second stops at once and leaves its Orders to the first ([ADR 0007](adr/0007-few-deep-modules-with-enforced-layers.md)).
- Each Supplier Seat has its own network, shared by its Supplier and the Publisher. QA and the database each share one with the Publisher too. None of these reaches the internet, so a Supplier that needs it must be given a route. "l" may reach only Wikipedia: a small nginx container, `wikipedia`, is on its Supplier Seat's network and on one with a route out. It answers one address, always by fetching the same page, and nothing that its caller sends goes on ([suppliers/summarizer/wikipedia.conf](../suppliers/summarizer/wikipedia.conf)). It names no contact in its User-Agent, though Wikipedia asks for one. The AI Gateway is on the database's network and has one of its own to the internet. It also joins the network of each Supplier Seat that uses AI.
- `suppliers.toml` holds the addresses that containers use, and the Publisher reads it when it starts. To swap a Supplier, run the new one on the Supplier Seat's network in `compose.yaml` and change its entry in `suppliers.toml`.
- The tests do not use Docker. `harness.py` runs the same QA and Suppliers as plain processes on free ports, which keeps the push check quick. The Compose setup itself is checked by running it.
- The Contract works over web requests, using FastAPI and Pydantic. The shared package is the source, and an OpenAPI specification is generated from it. Contract tests use only web requests, so a Supplier need not use our package.
- The page uses React, TypeScript and Vite. In week 1 it shows plain images, with real text for screen readers.

**Secrets**

- In production they come from the Owner's Keychain and stay in a private folder on the server ([ADR 0012](adr/0012-deploy-from-the-laptop-with-secrets-on-the-server.md)). The rest of this list is about running locally.
- Compose secrets, kept in a folder git ignores, and given only to the containers that need them. There is no `.env` file. Each goes only where it is used: the Publisher's Database password, the AI Gateway's Database password and the Gateway keys of the Publisher and of each Supplier Seat that uses AI.
- `mise run setup` and `mise run up` create each of these at random if there is none, and never replace one. Postgres stores the Publisher's password when the database is first created, so losing it means starting again with `docker compose down --volumes`, which deletes every Order and Letter. The AI Gateway's password is set again at each start.
- The development AI key is kept in `secrets/` too, and only the laptop's AI Gateway receives it ([gateway.md](gateway.md#the-development-ai-key)).
- Gitleaks scans each commit, and GitHub's push protection is turned on.

**Checks**

| When | What runs |
|---|---|
| At commit | Code style, secret scanning |
| At push | Types, import boundaries, and the unit, database, Contract, Publisher recovery, page and end-to-end tests |
| By hand, from week 3 | Evals: `mise run eval <name>` |

- **Code style:** copied from an existing repo. Ask the Owner which one when setting this up.
- **Types:** Pyright, strict for `contract/` and standard elsewhere, plus TypeScript's own checker for the page.
- **Import boundaries:** import-linter fails the check if one part imports another's code. Only `contract/` may be shared.
- **Database tests** use a real Postgres. **Recovery tests** stop the Publisher in the middle of an Order and check that it resumes. **Page tests** include opening the page in a real browser and clicking a Letter.
- The push check refuses to run with uncommitted files, so it tests what is actually pushed.
- Coverage is reported but never blocks a push.
- Checks run on the laptop, not on GitHub. They can therefore be skipped, and they do not prove the code works on the server.

**CLAUDE.md:** about one screen. It points to CONTEXT.md, this document and the ADRs, lists the `mise` commands, and sets the hard rules: use the glossary's terms, never import another part's code, never commit secrets, never skip the push checks, never reopen an ADR without saying so, work on a branch, and ask before committing or pushing.

## Left out on purpose

Kubernetes, AI-written jokes, live updates, Orders from Visitors and a staging environment. Without staging, each deployment gets a quick check of the live site instead.

## To settle during the build

- **GitHub Actions:** not used for deployment ([ADR 0012](adr/0012-deploy-from-the-laptop-with-secrets-on-the-server.md)). Decide later whether running the checks on Linux justifies it.
- **Test coverage (week 3):** decide whether to set a target once there is real code to judge.
- **Tracing tool (week 3):** the database supplies the Provenance Records either way.
- **Haiku 5.5's eyesight (week 3):** confirm it judges drawings well enough. If not, upgrade QA alone.
- **Time limits (week 5):** choose one per Supplier. The limit for "d" must allow for a full overnight wait, and each must be shorter than the age limit of an Order.
- **The pirate (week 6):** measure how often he gives up "R". If he rarely does, rewrite his instructions.
