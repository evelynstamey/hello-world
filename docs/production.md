# Running in production

Three things reach production, each in its own way ([ADR 0013](adr/0013-deploy-the-page-apart-from-the-server.md)):

| What | How | When |
| --- | --- | --- |
| The server's code: the Publisher, QA, the Suppliers and `ports.toml` | `mise run deploy` | After merging a change to any of them |
| The page | `mise run deploy-page` | After merging a change in `page/` |
| The Greeting's data | The Publisher uploads it while it runs `work` | When a Current Letter changes |

The first two are deployments: they replace code, and make no Letters. Both run on the laptop and accept only merged code. The third needs no deployment.

[ADR 0011](adr/0011-host-the-page-on-cloudflare-pages.md) says where the page and the data are hosted and [ADR 0012](adr/0012-deploy-from-the-laptop-with-secrets-on-the-server.md) says how secrets are kept. The limits on spending are in [design.md](design.md#hosting).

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

- 2 GiB of swap, before the first deployment ([ADR 0014](adr/0014-stay-on-2-gib-until-measured.md)). Run this once, as root:

  ```sh
  fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  echo '/swapfile none swap sw 0 0' >>/etc/fstab
  ```

  The last line turns it on again after a reboot. `swapon --show` lists it when it is on.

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
- Two Pages projects that use Direct Upload, with `main` as their production branch: `hello-world` for the page and `hello-world-data` for the Greeting's data. A project's `pages.dev` address can differ from its name. They are at:
  - the page: `https://helloworldcorp.pages.dev`
  - the data: `https://helloworldcorp-data.pages.dev`
- An API token whose only permission is to edit Pages.

## The first time

The page cannot be deployed until there is a Greeting for it to show.

1. Put the address of `hello-world-data`, `https://helloworldcorp-data.pages.dev`, into `data_url` in `scripts/deploy-page`, and merge that. The address is public, so it is not a secret. Check it against Cloudflare before merging.
2. Run `mise run deploy`.
3. On the server, from the `hello-world` folder, submit a Bulk Order and fulfil it:

   ```sh
   docker compose -f compose.yaml -f compose.production.yaml run --rm publisher order
   docker compose -f compose.yaml -f compose.production.yaml run --rm publisher work
   ```

4. Run `mise run deploy-page`.

## After a reboot or a deployment

The database, QA and the Suppliers start by themselves. The Publisher is a command, so Orders that were open wait until the next time `work` runs. A change to what the Publisher uploads waits for that too.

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

- The daily schedule, and a timer that runs `work`. Until then, only an `order` command and then a `work` command run on the server produce new Letters.
- The memory limit for each container. The memory measured during the first deployment decides the limits ([ADR 0014](adr/0014-stay-on-2-gib-until-measured.md)).
- The check of the live site after each deployment. It can use the two `pages.dev` addresses in "Cloudflare needs".
