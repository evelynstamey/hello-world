# Stay on 2 GiB of memory until a measurement shows it is not enough

The server stays on the 2 GiB Droplet, at $12 a month. The Owner measures its memory during the first deployment, and pays for more only if 2 GiB is not enough.

Nothing shows yet that it is. The server runs Postgres, QA and seven Suppliers, and `mise run deploy` builds the images there while they run. Weeks 3 and 4 add the AI Gateway and the sandbox. When a server runs out of memory, Linux stops a process to recover, and that process can be Postgres.

Three safeguards make the smaller Droplet reasonable to try. None of them is built yet.

- **Swap:** 2 GiB of disk space that Linux uses as spare memory, set up before the first deployment. A short peak, such as a build, then slows the server instead of stopping a process.
- **A memory limit for each container:** a part that uses too much is stopped, instead of taking memory from the others. The measurement decides the limits.
- **Removal of old images after each deployment:** a build that changes an image leaves the old one on the 50 GiB disk, and nothing removes it today.

With these in place, 2 GiB is not enough if Linux still stops a process because the server is out of memory, or if the server keeps using swap when nothing is being built. The next step is then the 4 GiB Droplet at $24, or about $28 a month with tax. Droplet prices were checked in December 2026.

## Considered Options

- **Pay for 4 GiB now:** the simplest, but it doubles the price with no evidence that it is needed. Without limits, one faulty part could still use all of it.
- **Build the images on the laptop:** takes the build off the server, but the laptop has a different processor, and [ADR 0012](0012-deploy-from-the-laptop-with-secrets-on-the-server.md) builds on the server. Reconsider it if only builds run out of memory.
- **Stop the Corporation during each build:** frees memory at no cost, but a failed build would leave it stopped. It also does not help if the AI Gateway and the sandbox need more memory while they run.

## Consequences

- Measure again when the AI Gateway and the sandbox are added, because the first deployment has neither.
- The limits cover running containers, not builds. Only swap protects Postgres from a build that needs too much.
- Unless told otherwise, Docker lets a container use as much swap as its memory limit, on top of that limit. Set both.
- The database, QA and the Suppliers restart by themselves after being stopped. The Publisher does not, so its open Orders wait until `work` next runs. The Published Greeting stays up throughout ([ADR 0004](0004-publish-the-greeting-as-static-files.md)).
- Removing old images does not empty Docker's build cache, which also uses the disk. Check its size when measuring memory.
- The 4 GiB Droplet does not fit the $20 hosting limit. The Owner must first raise the $50 budget or lower the $30 for AI, and raise the $15 spending alert.
- Moving to 4 GiB means powering off the Droplet. Keep the disk at its present size, because a larger disk cannot be made smaller again. DigitalOcean advises taking a snapshot first, but that would copy the secrets, so revisit ADR 0012 before doing it.
