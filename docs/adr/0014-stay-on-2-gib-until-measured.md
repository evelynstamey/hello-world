# Stay on 2 GiB of memory until a measurement shows it is not enough

The server stays on the 2 GiB Droplet, at $12 a month. The Owner measures its memory during the first deployment, and pays for more only if 2 GiB is not enough.

Nothing shows yet that it is. The server runs Postgres, QA and seven Suppliers, and `mise run deploy` builds the images there while they run. Weeks 3 and 4 add the AI Gateway and the sandbox. When a server runs out of memory, Linux stops a process to recover, and that process can be Postgres.

Three safeguards make the smaller Droplet reasonable to try:

- **Swap:** 2 GiB of disk space that Linux uses as spare memory, set up before the first deployment ([production.md](../production.md#the-server-needs)). A short peak, such as a build, then slows the server instead of stopping a process.
- **A memory limit for each container:** a part that uses too much is stopped, instead of taking memory from the others. The measurement decides the limits, which are in `compose.yaml`.
- **Removal of old builds after each deployment:** Docker keeps the layers of old images in its build cache, and by default lets the cache grow to about three quarters of the 50 GiB disk. `mise run deploy` cuts it to about 10 GB and keeps the newest layers, because a build that starts from nothing takes much longer.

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
- Removing old images alone is not enough. In a test with Docker 29 it freed nothing, because the build cache still held their layers.
- The 4 GiB Droplet does not fit the $20 hosting limit. The Owner must first raise the $50 monthly budget or lower the $30 AI Budget, and raise the $15 spending alert.
- Moving to 4 GiB means powering off the Droplet. Keep the disk at its present size, because a larger disk cannot be made smaller again. DigitalOcean advises taking a snapshot first, but that would copy the secrets, so revisit ADR 0012 before doing it.

## Measurements

**26 December 2026**, with `free -h` and `docker stats --no-stream` on the server, while the Publisher was not running:

| What | Memory |
| --- | --- |
| Each of the seven Stand-ins | 35 MiB |
| QA | 41 MiB |
| Database | 42 MiB |
| All nine containers | 330 MiB |
| The whole server: used, of 1.9 GiB | 799 MiB |
| The whole server: available | 1.1 GiB |
| Swap in use, of 2 GiB | 28 MiB |

2 GiB is enough for what runs now, with nothing being built. This is one reading, so it does not show the peak during a build or while the Publisher works.

**27 December 2026**, the same way, after the deployment that added the AI Gateway, while the Publisher was not running:

| What | Memory |
| --- | --- |
| Each of the seven Stand-ins | 35 to 40 MiB |
| QA | 43 MiB |
| Database | 35 MiB |
| AI Gateway, without any AI call | 61 MiB |
| All ten containers | 389 MiB |
| The whole server: used, of 1.9 GiB | 869 MiB |
| The whole server: available | 1.1 GiB |
| Swap in use, of 2 GiB | 26 MiB |

2 GiB is still enough. The AI Gateway uses 61 of its 256 MiB.

**28 December 2026, UTC**, the same way, after the summarizer and the hat were deployed and had made 11 AI calls between them, while the Publisher was not running. The AI Gateway had been restarted a few minutes before.

| What | Memory |
| --- | --- |
| Each of the five Stand-ins | 44 to 49 MiB |
| The summarizer | 110 MiB |
| The hat | 114 MiB |
| QA | 50 MiB |
| Database | 19 MiB |
| AI Gateway | 48 MiB |
| l's relay to Wikipedia | 3 MiB |
| All eleven containers | 611 MiB |
| The whole server: used, of 1.9 GiB | 996 MiB |
| The whole server: available | 971 MiB |
| Swap in use, of 2 GiB | 106 MiB |

2 GiB is still enough: Linux had stopped no process in any container for passing its limit. More swap is in use than before, and one reading does not show whether the server keeps using it.

**The limits, set on 26 December 2026.** Each container may also use as much swap as its limit. Peaks are from one Bulk Order on the laptop.

| Container | Limit | Peak |
| --- | --- | --- |
| Each Stand-in | 128 MiB | 51 MiB |
| The hat, added on 27 December 2026 | 256 MiB | 101 MiB, after one Letter from a fake AI |
| QA | 256 MiB | 51 MiB |
| Database | 512 MiB | 76 MiB |
| Publisher | 512 MiB | 75 MiB, without the upload to Cloudflare |
| Page (laptop only) | 64 MiB | 16 MiB |
| AI Gateway, added on 27 December 2026 | 256 MiB | 49 MiB, without any AI call |
| The step that makes the AI Gateway's database | 128 MiB | Not measured: it runs for a moment |

The limits add up to more than the server has. They stop one part that runs away, and do not reserve memory.
