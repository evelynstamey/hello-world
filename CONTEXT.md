# The Hello World Corporation

A heavily siloed fictional enterprise, staffed by AI agents, whose flagship product is a web page that says "Hello World".

## Language

Some entries have a supply chain synonym. Use it only to explain an idea. Use the main term in documents, code and tests.

**Corporation**:
The fictional enterprise as a whole, including every agent that works for it.
_Supply chain_: Manufacturer
_Avoid_: Company, org, system

**Greeting**:
The phrase that the Corporation must show. It sets the Positions and their Characters. "Hello World" is the first and "Goodbye World" is the second.
_Supply chain_: Bill of materials
_Avoid_: Page, output, message

**Published Greeting**:
The result that Visitors see: the Current Letter in every Position, with their Provenance Records. A new Greeting has none until every Position has a Current Letter.
_Supply chain_: Finished product
_Avoid_: Edition, output

**Character**:
One distinct symbol that a Greeting uses. "Hello World" has seven: H, e, l, o, W, r and d.
_Supply chain_: Part number
_Avoid_: Distinct letter, symbol, glyph

**Position**:
One place in the Greeting. One Current Letter fills it. "Hello World" has ten, and three of them use the Character "l".
_Supply chain_: Reference designator (the place where one part goes)
_Avoid_: Place, index, slot

**Letter**:
One item that a Supplier makes for one Position. Each Letter shows one Character and belongs to one Order.
_Supply chain_: Part
_Avoid_: Glyph, component

**Supplier**:
An independent part of the Corporation that makes Letters for exactly one Character by its own peculiar method. It can use one agent, many agents or no AI. Any Supplier can be swapped for another that makes the same Character and honors the same Contract. Suppliers follow the Strategy pattern, and the Publisher reaches each one through a Proxy.
_Supply chain_: Single-source supplier
_Avoid_: Silo, vendor, provider, department

**Contract**:
What every Supplier must honor, however it works. It has two parts. The delivery is the Character, its drawing, evidence of how it was made, and the time and Supplier Rounds it used. The protocol is the web requests that start an Order Attempt and check for its result. The messages between the Publisher and QA are not part of the Contract, although the `contract` package holds them too.
_Supply chain_: Purchase specification
_Avoid_: Interface, schema, API

**Procurement Stats**:
The recorded cost of making one Letter, which leaves out the AI calls of QA and the Publisher: tokens, money, time, Order Attempts and Supplier Rounds. The AI Gateway records tokens and money for each Order Attempt ID, and the Publisher counts Order Attempts and adds up the cost of those in one Order. The Supplier reports its own time and Supplier Rounds, so those two are claims, not independent measurements.
_Supply chain_: Landed cost
_Avoid_: Metrics, usage

**Order**:
A request to the Publisher for one new Letter in one Position. It is open until it succeeds or fails. It does not affect any other Order, with one exception: when its Letter becomes the Current Letter, older open Orders for the same Position fail. An Order also fails when it passes its age limit.
_Supply chain_: Work order
_Avoid_: Run, job, request

**Bulk Order**:
A set of Orders submitted together, one for each Position. The daily schedule submits one each day, and the Owner can submit one by hand. The Publisher handles each Order separately.
_Supply chain_: Scheduled replenishment order
_Avoid_: Daily run, refresh

**Replacement Order**:
An ad hoc Order for a new Letter in one Position. Only the Owner can submit it.
_Supply chain_: Rush order, expedited order
_Avoid_: Replacement, web order, regeneration

**Order Attempt**:
One try to get a Letter from a Supplier for an Order. It ends with a Letter or a failure. The Publisher gives each one a unique ID before it starts, and the Supplier sends that ID to the AI Gateway with each AI call.
_Supply chain_: Purchase order
_Avoid_: Attempt, try, retry

**Supplier Round**:
One cycle of work in a Supplier during an Order Attempt, such as one draw from the hat or one question to the pirate.
_Supply chain_: Production cycle
_Avoid_: Attempt, iteration, loop

**AI Gateway**:
The only route from the Corporation to AI, and the only source of token and money figures.
_Avoid_: Proxy, AI service

**Caller**:
A part of the Corporation that uses the AI Gateway: each Supplier Seat that uses AI, QA and the Publisher. The AI Gateway knows each one by its Gateway key.
_Avoid_: Client, user, consumer

**AI call**:
One request for an answer from a model, which a caller sends through the AI Gateway. The AI Gateway records the tokens and cost of each.
_Avoid_: Prompt, completion, API request

**Daily limit**:
The most that one caller may spend on AI from one midnight UTC to the next.
_Avoid_: Quota, allowance, daily budget

**Spent limit**:
A limit with nothing left to spend: a caller's daily limit, or the monthly limit that Anthropic enforces on a workspace. The AI Gateway gives the same error for both.
_Avoid_: Exhausted quota, rate limit (which limits speed, and passes by itself)

**AI Budget**:
The most that the Corporation may spend on AI in one calendar month. Hosting is not part of it.
_Avoid_: Budget, cap

**Supplier Seat**:
The Publisher's standing place for the Supplier of one Character, always filled by exactly one Supplier. The Supplier can change, but the Supplier Seat stays. "Hello World" needs seven.
_Supply chain_: Source list entry
_Avoid_: Port, slot, socket, plugin

**Stand-in**:
The plain default Supplier that fills a Supplier Seat until a real one is plugged in.
_Supply chain_: Interim supplier
_Avoid_: Mock, stub, placeholder

**QA**:
The independent role that approves or rejects each Letter a Supplier delivers. Only QA can reject a Letter, and one reason is a delivery that does not obey the Contract. A result that breaks the protocol gives QA nothing to judge, so the Publisher counts it as a failed Order Attempt.
_Supply chain_: Incoming inspection
_Avoid_: Reviewer, validator

**Approved Letter**:
A Letter that has passed QA. It becomes the Current Letter unless its Position already has one from a newer Order.
_Supply chain_: Accepted part
_Avoid_: Cached letter, fallback

**Current Letter**:
The Approved Letter that fills a Position: of all the Approved Letters for that Position, the one from the newest Order. It stays until an Approved Letter from a newer Order replaces it, so a failed Order changes nothing. Visitors see it as part of the Published Greeting.
_Supply chain_: Installed part
_Avoid_: Live letter, latest letter, edition

**Publisher**:
The agent responsible for filling every Position and publishing the Greeting. It is the only role accountable for more than its own work, but it cannot change a QA verdict. The Publisher follows the Process Manager pattern.
_Supply chain_: Prime contractor
_Avoid_: Orchestrator, release agent, assembler

**Trapdoor**:
A hidden way for a Visitor to get from the Published Greeting to the machinery behind it, without changing how the Published Greeting looks.
_Avoid_: Easter egg, about link

**Provenance Record**:
The history of how one Current Letter came to be, combining recorded facts with pre-written jokes.
_Supply chain_: Chain-of-custody record
_Avoid_: Trace, log, audit entry

**Owner**:
The human who runs the Corporation, and the only person who can submit a Replacement Order.
_Avoid_: Admin, user

**Visitor**:
Anyone viewing the Published Greeting. A Visitor can read Provenance Records but cannot change anything.
_Avoid_: User, customer

## Secrets and tokens

"Token" alone always means an AI token. Call every access credential by its full name below, because some providers also call theirs a token.

**Token**:
The unit that AI reads and writes, and that Anthropic charges for. It grants no access to anything.
_Avoid_: Using it for any secret, such as "the token" for the Cloudflare API token

**Secret**:
Any value that grants access to something and so must never be committed. Every entry below is one.
_Avoid_: Credential

**AI key**:
What Anthropic issues to allow AI calls. Only the AI Gateway holds one. The **production AI key** is on the server, and the **development AI key** is on the laptop.
_Avoid_: API key, Claude token

**Gateway key**:
What a caller of the AI Gateway sends to show who it is. Each Supplier Seat that uses AI has its own, as do QA and the Publisher. It is made by the Corporation, not by Anthropic, and the AI Gateway accepts it in place of an AI key, which the caller never sees.
_Avoid_: API key, caller token

**Cloudflare API token**:
What Cloudflare issues to allow uploads to Cloudflare Pages. `mise run deploy-page` uses it on the laptop, and the Publisher uses it on the server.
_Avoid_: Cloudflare token, Cloudflare API key

**DigitalOcean personal access token**:
What DigitalOcean issues to allow control of the account. The Owner gives it to `doctl` on the laptop to shut down and power on the server. It never goes on the server.
_Avoid_: DigitalOcean token, DigitalOcean API key

**SSH key**:
The key pair on the laptop that signs the Owner in to the server, both to deploy and to run commands there.
_Avoid_: Deploy key

**Database password**:
What a part of the Corporation uses to connect to Postgres. The Publisher and the AI Gateway each have their own, which differ between the laptop and the server.
_Avoid_: Postgres key

## Design patterns

Use these names only for the patterns, and only with the meanings here. Strategy and Proxy come from the [Refactoring Guru catalog](https://refactoring.guru/design-patterns/catalog), and [ADR 0008](docs/adr/0008-suppliers-are-strategies-behind-proxies.md) says how the code must follow them. Process Manager comes from [Enterprise Integration Patterns](https://www.enterpriseintegrationpatterns.com/patterns/messaging/ProcessManager.html), and [ADR 0002](docs/adr/0002-langgraph-for-the-publisher-only.md) says why the Publisher is one.

**Strategy**:
The behavioral pattern that makes Suppliers interchangeable within one Supplier Seat. Each Supplier is one strategy: its own method of making Letters, used by the Publisher through one shared interface. Suppliers of different Characters share that interface but cannot replace each other.
_Avoid_: Plugin, driver

**Proxy**:
The structural pattern that lets the Publisher use a Supplier in another container as if it were local. The Proxy represents the Supplier inside the Publisher and carries each call to it. It is not the Supplier, and it is not the whole Publisher. The AI Gateway may also follow this pattern, but always call it the AI Gateway.
_Avoid_: Wrapper, adapter

**Process Manager**:
The pattern in which one central part remembers how far each piece of work has got and chooses the next step from the last result. The Publisher does this for each Order. It directs the sequence of steps, not how a Supplier or QA does its work. The pattern alone does not survive a crash or an overnight wait: an Order does because the Publisher saves its progress in the database.
_Avoid_: Mediator, controller, saga
