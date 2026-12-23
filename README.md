# fitlog.

Fitlog is a self-hosted running and strength journal for one person. Plan your week, log completed workouts, compare working sets and track weekly distance. The recovery view shows sleep, resting heart rate and overnight HRV when available.

The Next.js frontend builds to static files. A Python service serves those files and stores the journal in SQLite. A separate gateway accepts connections from devices owned by the same Tailscale user as the host.

In **History → Running**, choose a year to see monthly distances, the longest run and the change from the previous year. The current year compares through the same calendar date. Choose **Yearly** for all years. Possible duplicates awaiting review stay out of totals.

## Read-only workout integration

Use the existing private socket and an allowed Host header. `GET /api/workouts` returns completed session references and timing. `POST /api/workouts/query` accepts JSON with `ids` and optional kilometre bounds `gt`, `gte`, `lt`, `lte`. Send `X-Workout-Read: 1`. The response contains `details` by ID, `matches` and `total_km` for those matches. Both reads use the same corrected sessions as History. Neither returns plans, notes or recovery records. Protect the socket like the database: the server also has write routes.

## Data and privacy

- Start with an empty journal or upload an Apple Health ZIP and a Hevy CSV from **Import**. Imports are manual. The upload limit is 300 MB per file.
- The importer keeps running summaries, selected Watch recovery metrics and lifting sets. It discards the upload after processing. Reimporting a workout with the same source and start time replaces that record.
- The importer groups days in India Standard Time. Hevy timestamps are interpreted as local time.
- Keep the database, exports, race settings and backups outside the checkout. Protect your data directory and backups as sensitive files. SQLite does not encrypt the database by default.
- The app relies on the private gateway for access control. It has no separate login. Do not publish the API or the Unix socket to the internet.

## Run the tests and frontend build

Use Python 3.11 or newer and Node.js 24 with npm.

```sh
npm ci
npm test
npm run build
```

Tests use synthetic exports and temporary databases. To check a running instance, set `CHROME` to your Chromium executable and run `node smoke.mjs http://<host>:8091`.

## Private deployment

The provided units assume Linux with systemd user services, rootless Podman, `podman-compose`, Python and an untagged Tailscale device. Install the repository at `~/Projects/fitlog` or adjust both units.

```sh
cd ~/Projects/fitlog
umask 077
mkdir -p ~/.local/share/fitlog ~/.local/state/fitlog/socket ~/.config/fitlog ~/.config/systemd/user
podman build -t localhost/fitlog:stable .
```

Create `~/.config/fitlog/host` with these three values from `tailscale status --json`. Use the host's Tailscale IPv4 address, short DNS name and full DNS name without a trailing dot.

```ini
FITLOG_IP=<tailscale-ipv4>
FITLOG_NAME=<short-hostname>
FITLOG_DNS=<full-dns-name>
```

```sh
install -m 600 deploy/fitlog*.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now fitlog.service fitlog-access.service
```

Open `http://<tailscale-ipv4>:8091` on another device signed in to the same Tailscale account. HTTP runs inside the encrypted Tailscale connection. The container has no network interface beyond loopback. To start the user services after reboot without an interactive login, enable systemd user lingering on the host.

To display a countdown, create `~/.local/share/fitlog/race.json` using the following format. The app reads the file on refresh.

```json
{"name":"Example 10K","date":"2030-05-11","target":"Finish comfortably"}
```
