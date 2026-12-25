# Running in production

`mise run deploy` puts the merged code and the secrets on the server and starts the Corporation. Run it after a merge. [ADR 0011](adr/0011-host-the-page-on-cloudflare-pages.md) says where the page is hosted and [ADR 0012](adr/0012-deploy-from-the-laptop-with-secrets-on-the-server.md) says how secrets are kept. The limits on spending are in [design.md](design.md#hosting).

## The server needs

- The outbound speed limit, before any code. Put this in `/etc/systemd/system/speed-limit.service`, then run `systemctl enable --now speed-limit`:

  ```ini
  [Unit]
  Description=Limit outbound traffic to 5 Mbps
  Wants=network-online.target
  After=network-online.target
  Before=docker.service

  [Service]
  Type=oneshot
  RemainAfterExit=yes
  ExecStart=/bin/sh -c 'tc qdisc replace dev "$(ip route show default | cut -d " " -f 5)" root tbf rate 5mbit burst 32kbit latency 400ms'

  [Install]
  WantedBy=multi-user.target
  RequiredBy=docker.service
  ```

  A deployment is refused if the limit is off. Docker does not start without it.

- Docker with Compose, started at boot, and an account that can use Docker and that you reach by SSH key. An account that can use Docker has full control of the server.
- Security updates installed automatically.
- No SSH password login, and a firewall that allows only SSH in.
- No DigitalOcean API key.

## The laptop needs

- A `Host hello-world` entry in `~/.ssh/config`, so the server's address stays out of this repo.
- Three Keychain entries. Each command asks for the value, so it stays out of the shell's history:

  ```sh
  security add-generic-password -s hello-world -a database_password -w
  security add-generic-password -s hello-world -a cloudflare_account_id -w
  security add-generic-password -s hello-world -a cloudflare_api_token -w
  ```

  Make the database password with `openssl rand -hex 32`.

## Cloudflare needs

- An account that holds nothing beyond this project, with no payment card attached.
- A Pages project named `hello-world` that uses Direct Upload, with `main` as its production branch. Its `pages.dev` address can differ from its name.
- An API token whose only permission is to edit Pages.

## After a reboot

The database, QA and the Suppliers start by themselves. The Publisher is a command, so Orders that were open wait until the next time it runs.

## Changing the database password

Postgres keeps the password it was given when the database was first created, and ignores the file after that. Change it in both places, when the Publisher is not working, because it cannot connect between steps 2 and 4.

1. On the server, open a database prompt from the `hello-world` folder. It asks for no password, because the connection comes from inside the database's own container:

   ```sh
   docker compose -f compose.yaml -f compose.production.yaml exec database psql -U postgres
   ```

2. Type `\password` and enter the new password, made with `openssl rand -hex 32`.
3. On the laptop, replace the Keychain entry. The command asks for the new password:

   ```sh
   security add-generic-password -U -s hello-world -a database_password -w
   ```

4. Run `mise run deploy`.

If only the Keychain was changed, the Publisher is locked out but nothing is lost. Do steps 1 and 2 with the password that is now in the Keychain.

## Not built yet

- The daily schedule. Until then, only an `order` command and then a `work` command run on the server produce new Letters.
- The check of the live site after each deployment. It needs the `pages.dev` address.
