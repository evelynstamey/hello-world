# Deploy from the laptop and keep production secrets on the server's disk

The Owner keeps production secrets in the macOS Keychain. `mise run deploy` sends them over SSH to a private folder on the server, sends the merged code, builds it there and starts it.

The secrets stay on the server's disk so that the Corporation restarts by itself after the Droplet is powered off. The usual argument against this is that every backup would hold the secrets, but the Droplet has no backups.

## Considered Options

- **Keep secrets only in the server's memory:** nothing is on the disk to steal, but the Corporation stays down after every reboot until the Owner deploys again.
- **Encrypted files, or a secrets service:** to restart by itself, the server needs a key to open them, and that key is a secret on the disk.
- **Deploy with GitHub Actions:** runs the checks on Linux, but gives a public repo's automation a way into the server.

## Consequences

- Anyone with full control of the server, or a copy of its disk, can read the secrets. Each one must therefore do as little as possible, and [ADR 0011](0011-host-the-page-on-cloudflare-pages.md) limits what the Cloudflare API token can reach.
- Turning on backups or taking a snapshot would copy the secrets, so revisit this decision first.
- Only merged code can be deployed, and only from a laptop that has the Keychain entries.
- Postgres stores its password when the database is first created, so changing it in the Keychain alone locks the Publisher out.
