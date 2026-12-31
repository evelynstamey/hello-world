# The Hello World Corporation

A web page that says "Hello World", made by siloed AI Suppliers that a Publisher coordinates but cannot control. The product is a joke and the engineering is not.

## Read first

- [CONTEXT.md](CONTEXT.md): the glossary. Read it before naming anything or writing any prose.
- [docs/design.md](docs/design.md): the design, the six-week plan and what is not built yet. Read it before starting a new piece of work.
- [docs/adr/](docs/adr/): why the big decisions were made. Read the relevant ones before changing how Suppliers, publishing, the page or the sandbox work. [ADR 0007](docs/adr/0007-few-deep-modules-with-enforced-layers.md) covers the layers inside each part.

## Commands

```sh
mise run setup    # install dependencies and the git hooks, and create the local secrets
mise run format   # isort, ruff, prettier
mise run check    # every commit hook, then import boundaries and types
mise run test     # every test, with a real Postgres and Chrome
mise run up       # publish the Greeting and show it at http://127.0.0.1:8080
mise run down     # stop what `up` started, and keep the database
mise run eval <name>  # run the evals of QA or a Supplier (qa, hat, summarizer); costs money, ask the Owner first
mise run deploy   # put merged code on the server (docs/production.md); ask the Owner first
mise run deploy-page   # upload the merged page to Cloudflare; ask the Owner first
```

- Work is done when `check` and `test` both pass.
- `check` also formats, so it fails once when it changes a file. Stage the changes and run it again. It always fails on `main`, because of the branch hook.
- A push runs the types, import boundaries and every test. It needs a clean working tree with the pushed branch checked out.
- A new worktree needs `mise trust`, which you must ask the Owner for, and then `mise run setup`. Until then, the hooks refuse to run.
- In a worktree, run `scripts/git-hooks/mise-run check` and `scripts/git-hooks/mise-run test`. Plain `mise run` can check the main checkout's code instead, even after `mise trust`.
- `up` needs Docker running, and the development AI key for a new database to publish ([docs/gateway.md](docs/gateway.md#the-development-ai-key)). `test` uses no Docker, but needs Google Chrome, and Postgres 17's `initdb` and `postgres` on the PATH.
- No test covers `compose.yaml`, `compose.production.yaml`, the deploy scripts or the Dockerfiles. After changing them, run `mise run up` and open the page.
- After changing `scripts/git-hooks/`, run `mise run setup` to install the change.
- To test one Supplier against the Contract, start it, then run `uv run pytest contract-tests --supplier <url> --character <character>`.

## Hard rules

- **Language:** use the glossary's main terms in code, tests, documents and commit messages. Add a missing term to CONTEXT.md before using it.
- **Boundaries:** the AI Gateway, the Publisher, QA and each Supplier import only their own code and `contract`. When two of them need the same thing, it goes through the Contract or is written twice.
- **Swapping a Supplier** changes `suppliers.toml` and nothing in the Publisher.
- **ADRs are settled.** If work conflicts with one, say so and ask before going further.
- **Secrets** live only in `secrets/`, which git ignores, or for production in the Owner's Keychain and a private folder on the server. This repo will be public, so everything committed is published. There is no `.env` file.
- **Git:** work on a short-lived branch and merge through a pull request, which the Owner merges. Ask before each commit and each push.
- **Hooks** always run in full. When one fails, fix the cause.
