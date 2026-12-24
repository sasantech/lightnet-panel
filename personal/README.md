# Lightnet personal lab

Run commands from `/srv/lightnet-panel` on your host. The helper uses only
the Compose project `lightnet-private`. Never run it against the demo database.

The network-free app listens on a Unix socket. One Nginx entry point serves
HTTPS on PUBLIC_IPV4 TCP 8443. The issuer binds that IP on TCP 80 only during
HTTP-01 validation. No DNS or firewall edits are included. Public activation
requires the owner's approval for these listeners and the Let's Encrypt subscriber
agreement. The IP will appear in public certificate transparency logs.

## Administration

Use the provider's private server console as a Docker administrator. Set a new
unique password using the hidden prompts (at least 14 characters). Store it in
a password manager. Do not put the password on the command line.

```sh
cd /srv/lightnet-panel
sh personal/compose.sh exec app flask --app personal_app setup
```

Setup works once. There is no browser registration or default login. After
issuance open https://PUBLIC_IPV4:8443/ and sign in with username admin and your password.
Do not continue through certificate warnings. The login endpoint permits a burst
of eight requests per client IP and replenishes six per minute. Eight failed
attempts in five minutes also throttle access globally. Existing admin sessions
last up to eight hours. Closing the page does not sign out.

The private installer starts with an empty inventory. Protect the database and credentials key together.

## Operations

After approval, first activation is `sh personal/activate.sh`. Renewal is checked
every six hours. Nginx checks for certificate changes every minute. There is no
scheduled teardown. Verify the served certificate and check renewal logs regularly.

```sh
sh personal/compose.sh ps
sh personal/compose.sh logs --tail 30 issuer
openssl s_client -connect PUBLIC_IPV4:8443 -verify_ip PUBLIC_IPV4 -verify_return_error </dev/null | openssl x509 -noout -dates -issuer
```

Stop only this installation and retain containers and volumes.

```sh
sh personal/compose.sh stop
```

Remove only its containers and keep volumes.

```sh
sh personal/compose.sh down
```

Only after removal, explicitly opt in to deleting the database with
`docker volume rm lightnet-private_db`. Separately, delete certificate material,
the ACME account and socket storage only if permanently retiring the deployment
with `docker volume rm lightnet-private_tls lightnet-private_acme lightnet-private_ipc`.
This does not revoke a certificate. Do not delete the ACME account on routine upgrades.

## Isolated verification

`sh tests/personal.sh` uses temporary volumes and a test-only loopback certificate
inside a separate network namespace with no external interface. The test checks
the certificate, exercises the real proxy and login, and removes only its own project.
It cannot prove Internet reachability or production renewal.

## Live workspace

Visible tabs check for saved panel changes about every 1.5 seconds. The
authenticated state endpoint returns an unchanged marker when possible.
Activity updates can be delivered separately. Sync pauses while a dialog
or action menu is open and resumes after closing it. The header shows
the sync status and its tooltip shows the last successful check. Hidden
tabs catch up when they become visible. Network errors trigger retries
with a delay of up to 15 seconds.

Sync covers data saved in Lightnet. It does not import provider inventory
or change DNS. Existing SSH, topology and CDN checks keep their separate
schedules. Simultaneous edits to the same field are not merged.

## Inventory console upgrade

The public overlay connects the app to the inventory-reader service over a
private Unix socket. Rebuild both services together when changing the provider
protocol. The service accepts a fixed list of operations for Hetzner, DigitalOcean,
Linode, ManageIt and Doprax. The offline demo has no provider socket and uses sample accounts.

Use Providers → Edit to opt in to management per account. Leave management
disabled for inventory alone. Prefer a read-only token when available. For management, grant
only the permissions needed for the chosen actions and catalog reads. A connection
test checks inventory access only. Enter credentials over trusted HTTPS.

ManageIt uses a token from Profile → Tokens. Choose an existing project when
creating a VM. Doprax uses an API key and lists ProVM plans for creation.
Both integrations support power actions, deletion and snapshots. ManageIt
also supports resize and OS reinstall. Neither configures SSH keys or
scheduled backups. Check prices in the provider console if rates are missing.

Manage → Plans shows provider base rates by region. Additional charges
can apply. Create adds a pending inventory record using the provider account
and returned server ID. The panel checks for a public IP for up to 15 minutes.
Use Refresh imported after a timeout. Avoid repeating a billable create if the
response is lost. Check the provider inventory first.

When SSH is enabled, ManageIt offers encrypted SSH credential storage by
default during creation and import. To add credentials to an existing entry,
use Providers → Preview, select the VM and choose Import selected. Import
skips saved credentials and tunnel endpoints. Routine refresh does not fetch
credentials for existing, provisioned servers. For new servers the panel keeps
any initial login encrypted while waiting for the public IP. Credentials stay
outside inventory exports. The server may have a newer password than ManageIt.

Open Servers in the same tab to start the connection check. Verify the host
fingerprint independently in the provider console before confirming first
login. A failed or missing login can be corrected via Servers → More → Edit.
When automatic storage is off, save any initial password before closing the
creation result. The panel does not reset passwords, install keys or change
the SSH daemon as part of this flow.

Deleting a server through Providers also removes the matching account and
provider ID from Servers once both the inventory listing and a direct lookup
confirm absence. The panel removes linked credentials and detaches notes.
After 15 minutes without confirmation, use Refresh imported to retry the check.
Missing entries on a normal refresh are only marked stale. Removing a local record leaves the
cloud server intact. Disruptive commands check the configured LIGHTNET_PANEL_IP
and tunnel endpoints by provider ID or inventory address. Check aliases and
other workloads manually before confirming a command.

New tokens are encrypted in SQLite with a local key at /data/credentials.key.
The key is on the same volume and must be protected alongside the database.
Existing raw credentials remain readable until replaced. Neither tokens nor this
key are part of LN01 exports. After a restore, re-enter credentials separately.

No table migration is required. Legacy users, nodes and note links remain in
SQLite and LN01 backups. The inventory API omits them. Machine IDs remain
stable across refreshes within the same account. Profiles refer to inventory IDs
only. Profile save never contacts an agent. The previous deployed build stays in
place until an upgrade is approved. Before deploying, take an encrypted export
and retain the old images. Recheck that tunnel endpoints refer to inventory IDs.

## SSH access

The base Compose file disables SSH. The public override enables LIGHTNET_SSH=1
and routes SSH through the ssh-connect service via a dedicated Unix socket.
The application keeps network_mode: none. The connector runs on the host network
without a TCP listener or database mount. It passes a connected socket only after
receiving an SSH-2.0 identification prefix. Start ssh-connect with app after upgrades. Keep the existing single worker for PTY sessions.
Never supply production credentials to a test instance. The password is
encrypted using the volume key and excluded from exports. The server address,
port and username remain in the profile. Re-enter passwords after restore.
Compare the first SHA256 fingerprint with the provider console before approval.
A changed key blocks login. Forget saved access only after checking the new key.
Country detection uses the peer IP and the bundled DB-IP Lite database (CC BY 4.0).
Country is approximate. No online lookup is made. Update the pinned asset version
and checksum when refreshing the database. Only public IPs are accepted.

## Monitoring

While Servers is visible, the panel samples previously verified SSH hosts
approximately every 30 seconds. Metrics are cached in memory and excluded
from backups. No agent or sudo is required. Linux CPU is sampled over one
second using /proc/stat. Used memory is MemTotal minus MemAvailable.
Disk is used versus total on / only. Uptime comes from /proc/uptime.
TCP ping is the SSH connection's smoothed RTT from Linux TCP_INFO.
SSH offline means the SSH port refused a connection or timed out. It does
not establish that the machine is powered off. Authentication and key errors
pause polling for the affected credentials until manual reconnection or update.

## CDN accounts

The public overlay enables live CDN accounts with LIGHTNET_CDN=1 and the
private provider socket. Rebuild the app and inventory-reader together.
Existing sample accounts stay local. Add a separate live account in CDN.
Use a scoped Cloudflare API token with Zone Read and DNS Edit or an ArvanCloud
API key with domain listing and DNS record access. Opening CDN automatically reads the domain list and the selected domain’s
records. Test connection and Refresh run the same checks on demand.
Automatic checks run every 15 seconds while the page is visible and pause
during editing and confirmation. Failures back off to two minutes.

Review the zone, record name, value, TTL and proxy state before confirming.
A confirmation expires in three minutes and can be used once. Concurrent
changes detected during review require a new confirmation. Unsupported
record types and multi-address ArvanCloud records are read-only.
Disconnect removes the saved account and credential from the panel.
It does not revoke the credential at the provider or change DNS records.
