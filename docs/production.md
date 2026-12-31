# Running in production

Three things reach production, each in its own way ([ADR 0013](adr/0013-deploy-the-page-apart-from-the-server.md)):

| What | How | When |
| --- | --- | --- |
| The server's code: the Publisher, QA, the AI Gateway, the Suppliers and `suppliers.toml` | `mise run deploy` | After merging a change to any of them |
| The page | `mise run deploy-page` | After merging a change in `page/` |
| The Greeting's data | The Publisher uploads it while it runs `work` | When a Current Letter changes |

The first two are deployments: they replace code, and make no Letters. Both run on the laptop and accept only merged code. The third needs no deployment.

[ADR 0011](adr/0011-host-the-page-on-cloudflare-pages.md) says where the page and the data are hosted and [ADR 0012](adr/0012-deploy-from-the-laptop-with-secrets-on-the-server.md) says how secrets are kept. The limits on spending are in [design.md](design.md#hosting).

## The server needs

Set up the server once, in this order. Put no DigitalOcean personal access token on it. Replace `<droplet-ip>` with the Droplet's address, and keep that address out of this repo.

### 1. Make an SSH key

On the laptop:

```sh
ssh-keygen -t ed25519 -f ~/.ssh/hello-world
```

### 2. Create the Droplet

On DigitalOcean's create Droplet page, choose:

| Setting | Choose |
| --- | --- |
| Region | The one closest to you |
| Image | **OS** tab, **Ubuntu 24.04 LTS**, not the Docker image under **Solutions** |
| Configuration type | **Bundled**, not v5, which has no monthly cap |
| Plan | **Shared CPU**, **Basic** |
| CPU option | **Regular** |
| Size | $12 a month: 2 GiB of memory, 1 vCPU, 50 GiB SSD, 2,000 GiB of transfer (`s-1vcpu-2gb`) |
| Backups | Off |
| Authentication | **SSH key**: paste the contents of `~/.ssh/hello-world.pub` |
| Hostname, under **Finalize Details** | `hello-world` |

### 3. Add the firewall and the spending alert

- Under **Networking**, then **Firewalls**, create a firewall that allows only SSH (TCP 22) in. Leave the outbound rules as they are, and apply it to the Droplet.
- Under **Billing**, then **Spend alerts**, create an alert at $15 a month. It only sends email and does not cap spending.

### 4. Connect as root

```sh
ssh -i ~/.ssh/hello-world root@<droplet-ip>
```

Run the commands in steps 5 to 9 in this session. If it says `Permission denied (publickey)`, add the contents of `~/.ssh/hello-world.pub` to `/root/.ssh/authorized_keys` from the Droplet's **Console** on DigitalOcean's website.

### 5. Limit the outbound speed

Do this before putting any code on the server. A deployment is refused if the limit is off, and Docker does not start without it.

```sh
cat >/etc/systemd/system/speed-limit.service <<'EOF'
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
EOF
systemctl daemon-reload
systemctl enable --now speed-limit
```

A message that the unit is "added as a dependency to a non-existent unit docker.service" is expected, because Docker is not installed yet.

To measure the limit, run this on the laptop, once [the laptop is set up](#the-laptop-needs). It downloads 20 MB from the server:

```sh
time ssh hello-world 'head -c 20000000 /dev/zero' >/dev/null
```

At 5 Mbps this takes at least 32 seconds, plus the time to connect. On 26 December 2026 it took 34.6 seconds, an average of 4.6 Mbps including the connection, so the limit works.

### 6. Add swap

Add 2 GiB of swap before the first deployment ([ADR 0014](adr/0014-stay-on-2-gib-until-measured.md)). Run this once:

```sh
fallocate -l 2G /swapfile
chmod 600 /swapfile
mkswap /swapfile
swapon /swapfile
echo '/swapfile none swap sw 0 0' >>/etc/fstab
```

The last line turns it on again after a reboot.

### 7. Install Docker

Install Docker with Compose from Docker's own repository. No Docker account is needed.

```sh
apt-get update && apt-get install -y ca-certificates curl
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" >/etc/apt/sources.list.d/docker.list
apt-get update && apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

`systemctl show docker -p Requires` now lists `speed-limit.service`.

### 8. Make the account that deploys, and turn off password login

`deploy` is a Linux account on the server, which `mise run deploy` signs in to. It can use Docker, which gives it full control of the server.

```sh
adduser --disabled-password --gecos "" deploy
usermod -aG docker deploy
install -d -m 700 -o deploy -g deploy /home/deploy/.ssh
install -m 600 -o deploy -g deploy /root/.ssh/authorized_keys /home/deploy/.ssh/
printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\n' >/etc/ssh/sshd_config.d/00-no-passwords.conf
systemctl restart ssh
loginctl enable-linger deploy
```

The last line lets the timers of [the daily schedule](#the-daily-schedule) run while nobody is signed in as `deploy`. A deployment is refused if it is off.

On a server that was set up without it, turn it on from the laptop, then check it. These commands need the `Host hello-world` entry in [The laptop needs](#the-laptop-needs), and `root@` signs in as root instead of `deploy`:

```sh
ssh root@hello-world loginctl enable-linger deploy
ssh root@hello-world loginctl show-user deploy --property=Linger
```

The second command prints `Linger=yes`.

### 9. Check the results

```sh
tc qdisc show
swapon --show
sshd -T | grep -i passwordauth
apt-config dump APT::Periodic::Unattended-Upgrade
loginctl show-user deploy --property=Linger
```

Expect:

- A `tbf` line for `eth0` with `rate 5Mbit`. The lines for `lo`, `eth1` and `docker0` need no limit.
- `/swapfile`, with a size of 2G.
- `passwordauthentication no`.
- `APT::Periodic::Unattended-Upgrade "1";`, which means security updates are installed automatically.
- `Linger=yes`.

## The laptop needs

- A `Host hello-world` entry in `~/.ssh/config`, so the server's address stays out of this repo:

  ```
  Host hello-world
    HostName <droplet-ip>
    User deploy
    IdentityFile ~/.ssh/hello-world
    AddKeysToAgent yes
    UseKeychain yes
  ```

  `ssh hello-world docker ps` then prints a row of column headings, starting with `CONTAINER ID`.

- Nine Keychain entries. Each command asks for the value, so it stays out of the shell's history. Generate the two database passwords and the four Gateway keys, each separately, with `openssl rand -hex 32`. The AI key is the one for the production workspace ([Anthropic needs](#anthropic-needs)). The Cloudflare account ID can be grabbed from the `https://dash.cloudflare.com/` URL. The Cloudflare API token must be generated in the Cloudflare console.

  ```sh
  security add-generic-password -s hello-world -a database_password -w
  ```

  ```sh
  security add-generic-password -s hello-world -a gateway_database_password -w
  ```

  ```sh
  security add-generic-password -s hello-world -a gateway_key_publisher -w
  ```

  ```sh
  security add-generic-password -s hello-world -a gateway_key_qa -w
  ```

  ```sh
  security add-generic-password -s hello-world -a gateway_key_l -w
  ```

  ```sh
  security add-generic-password -s hello-world -a gateway_key_w -w
  ```

  ```sh
  security add-generic-password -s hello-world -a ai_key -w
  ```

  ```sh
  security add-generic-password -s hello-world -a cloudflare_account_id -w
  ```

  ```sh
  security add-generic-password -s hello-world -a cloudflare_api_token -w
  ```

## Anthropic needs

- Two workspaces in the Claude Console, not the default one: one for production, with a monthly spend limit of $10, and one for development, with $20 ([ADR 0015](adr/0015-separate-ai-limits-for-production-and-development.md)).
- One AI key in each, limited to that workspace and named after it. The production AI key goes in the Keychain, and the development AI key [on the laptop](gateway.md#the-development-ai-key).
- Prepaid credits, at most $30 at a time, with automatic reload off.

## Cloudflare needs

- An account that holds nothing beyond this project, with no payment card attached.
- Two Pages projects that use Direct Upload, with `main` as their production branch: `helloworldcorp` for the page and `helloworldcorp-data` for the Greeting's data. They are at:
  - the page: `https://helloworldcorp.pages.dev`
  - the data: `https://helloworldcorp-data.pages.dev`
- A Cloudflare API token whose only permission is to edit Pages.

## The first time

The page cannot be deployed until there is a Greeting for it to show.

1. Check that `data_url` in `scripts/deploy-page` is the address of `helloworldcorp-data` that Cloudflare shows. The address is public, so it is not a secret.
2. Run `mise run deploy`.
3. On the server, from the `hello-world` folder, submit a Bulk Order and fulfil it:

   ```sh
   docker compose -f compose.yaml -f compose.production.yaml run --rm publisher order
   docker compose -f compose.yaml -f compose.production.yaml run --rm publisher work
   ```

   If `work` says that another process is working, the timer got there first. Wait a few minutes.

4. Run `mise run deploy-page`.

## Adding the AI Gateway to a running server

Do this once, for the first deployment that includes the AI Gateway. The server needs no changes by hand: the deployment makes the AI Gateway's database, and keeps the Orders and Letters.

1. Merge the code. Only merged code can be deployed.
2. In the Claude Console, check everything under [Anthropic needs](#anthropic-needs).
3. On the laptop, add three of the [Keychain entries](#the-laptop-needs): `gateway_database_password`, `gateway_key_publisher` and `ai_key`. For each of the first two, run `openssl rand -hex 32 | pbcopy` and paste at the prompt. For `ai_key`, paste the **production** AI key, not the development one.
4. Check that the Keychain has all three. This prints no secrets:

   ```sh
   for name in gateway_database_password gateway_key_publisher ai_key; do security find-generic-password -s hello-world -a "$name" >/dev/null && echo "$name is there"; done
   ```

5. Run `mise run deploy`.
6. On the server, from the `hello-world` folder, check the containers:

   ```sh
   docker compose -f compose.yaml -f compose.production.yaml ps -a gateway gateway-database
   ```

   `gateway` is healthy, and `gateway-database` has exited with code 0. This does not show that the AI key works. The first W that the hat makes does.

7. Measure the server's memory again with `free -h` and `docker stats --no-stream`, and add the result to [ADR 0014](adr/0014-stay-on-2-gib-until-measured.md#measurements).

## The check of the live site

There is no staging environment, so `deploy` and `deploy-page` each end by opening `https://helloworldcorp.pages.dev` in Chrome on the laptop. The check passes when every drawing of the Published Greeting loads and a Letter opens its Provenance Record. After `deploy-page`, the page must also be the build that was just uploaded.

Until the first `deploy-page` there is no page, so `deploy` says that there is nothing to check.

A failed check does not undo the deployment. To run it again without deploying:

```sh
uv run python scripts/check_live_site.py
```

## The daily schedule

Each deployment installs two systemd timers for the `deploy` account, from [`scripts/schedule`](../scripts/schedule/):

| Timer | When | What it runs |
| --- | --- | --- |
| `hello-world-order` | Each day at 09:00 UTC | `order`, which submits a Bulk Order |
| `hello-world-work` | Every five minutes | `work`, which fulfils every open Order |

A day that passes while the server is off gets one Bulk Order when it starts. To see when the timers run next, and what the Publisher said, connect with `ssh hello-world` and run:

```sh
systemctl --user list-timers
journalctl --user -u hello-world-order -u hello-world-work
```

On 26 December 2026 the timer's Bulk Order, Orders 21 to 30, was fulfilled and published.

To change the time of the daily Bulk Order, change `hello-world-order.timer`, merge that and deploy.

## After a reboot or a deployment

The database, QA, the AI Gateway and the Suppliers start by themselves. Orders that were open wait at most five minutes, until the timer runs `work`. A deployment stops a Publisher that is still working, so that the next `work` runs the new code.

This was checked on 26 December 2026 by shutting the server down and powering it on again. The database, QA and the Suppliers came back healthy, the speed limit and swap were on, both timers were scheduled and `work` ran by itself.

### Shutting down and powering on

These steps use `doctl`, DigitalOcean's command-line tool, on the laptop. Never put the DigitalOcean personal access token or `doctl` on the server. Replace `<droplet-id>` with the Droplet's ID, which `doctl compute droplet list` shows.

1. Generate a DigitalOcean personal access token with full access at <https://cloud.digitalocean.com/account/api/tokens>.
2. Install `doctl`:

   ```sh
   brew install doctl
   ```

3. Give `doctl` the DigitalOcean personal access token:

   ```sh
   doctl auth init
   ```

4. Shut down the Droplet:

   ```sh
   doctl compute droplet-action shutdown <droplet-id>
   ```

5. Check that its status is `off`:

   ```sh
   doctl compute droplet get <droplet-id>
   ```

6. Power it on:

   ```sh
   doctl compute droplet-action power-on <droplet-id> --wait
   ```

## Changing other secrets

To change an AI key, a Gateway key or the AI Gateway's Database password, replace its Keychain entry with `security add-generic-password -U`, then run `mise run deploy`. The deployment replaces the AI Gateway, which reads them only when it starts.

When merged code adds a new secret, such as the Gateway key of another caller, add its [Keychain entry](#the-laptop-needs) before the next deployment. Until then, `mise run deploy` stops without changing anything on the server.

If an AI key might be stolen, disable it in the Claude Console first.

## What AI has cost

On the server, from the `hello-world` folder, this adds up what the AI Gateway recorded for each caller each day, in UTC:

```sh
docker compose -f compose.yaml -f compose.production.yaml exec database psql -U postgres -d gateway -c "SELECT (called_at AT TIME ZONE 'UTC')::date AS day, caller, count(*), sum(cost_usd) FROM ai_calls GROUP BY 1, 2 ORDER BY 1, 2"
```

## Changing the database password

This is the Publisher's Database password, which is also the administrator's. Postgres keeps the password it was given when the database was first created, and ignores the file after that. Change it in both places. The Publisher cannot connect between steps 2 and 4, so start when it is not working, and not near the time of the daily Bulk Order. The timer's `work` fails until step 4 and then carries on.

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

## Memory limits

`compose.yaml` limits the memory of each container, so a part that uses too much is stopped instead of taking memory from the others ([ADR 0014](adr/0014-stay-on-2-gib-until-measured.md)). Each may use as much swap again. To see whether Linux has stopped a process for passing a limit, run this on the server from the `hello-world` folder. The number after `oom_kill` should be 0. It starts again from 0 when a container is recreated or the server reboots:

```sh
for c in $(docker compose -f compose.yaml -f compose.production.yaml ps -q); do docker inspect -f '{{.Name}}' $c; docker exec $c grep -w oom_kill /sys/fs/cgroup/memory.events; done
```

This does not cover the Publisher, whose container is gone when its work ends. `journalctl --user -u hello-world-work` shows its failures, and `journalctl -k | grep -i oom` on the server, run as `root`, shows what Linux stopped.
