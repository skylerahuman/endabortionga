# End Abortion Georgia deployment

Public URLs are `/`, `/connect`, and `/support`. `/join` and `/donations` redirect for compatibility.
Old article routes, bill text and account screens are not exposed by the new frontend. The existing
application, data and payment integration are not deleted.

## Landing page

The landing page follows the [End Abortion Georgia NotebookLM notebook](https://notebook.google.com/notebook/da817bd5-4090-4862-9de6-c841434bcb1e), particularly the Foundation to Abolish Abortion's Dobbs amicus brief, *The Five Tenets of Abolitionism*, and the SBC resolution *On Abolishing Abortion*. The 501(c)(4) identity was supplied by the site owner. The artwork is a compressed copy of `static/images/backdrop.png` in Git history.

The logo, typography, and palette came from the previous production build. The engagement map,
its public data endpoint, and the archived pages are not served. `deploy/serve.py` serves only
published files in `deploy/manifest.py` and the Connect signup/confirmation flows. Give embeds
the existing campaign checkout directly and keeps a separate-page link only as a fallback. The
site does not process payments.

## Releases

Push to `dev` and open a PR from `dev` to protected `prd`. After the owner merges and the GitHub
`prd` workflow passes, `eag-public-deploy.timer` pulls allowlisted static assets from that exact
commit. It switches releases by atomic symlink and verifies all three pages locally. The poll runs about every five minutes; no secrets go to GitHub Actions.

The public frontend runs on port 3103 behind Caddy and the original backend remains on port 3101.
Neither port should be opened in the Lightsail firewall. The public Caddy apex upstream is
`host.docker.internal:3103`. Do not change the other sites or mail services.

Trusted host files in `deploy/` are installed separately by SSM. Install the Python files from
`deploy/` to `/opt/eag-public/` and the unit files to `/etc/systemd/system/`. Before restarting the
frontend, provision the unprivileged `eag-organize` system user and a `0700` state directory
`/var/lib/eag-organize` owned by that user. Create a random 32-byte `token.key` there, mode `0600`,
once; do not replace it on deploy. The SQLite DB is created mode `0600`. Install a root-only
`/etc/eag/organizing-resend.env` (mode `0600`) with just `RESEND_API_KEY`, `RESEND_FROM_EMAIL`, and
`RESEND_AUDIENCE_ID` from the existing platform configuration. Rotate that copy when the platform
credentials rotate. The public HTTP process does not get the Resend credentials. Reload systemd,
restart `eag-public.service`, and enable `eag-public-deploy.timer` and `eag-organize-sync.timer`.

## Organizing records

Connect records email, optional ZIP, and versioned email consent. Submitting the form redirects to
Give with an explicit note that giving is optional. A short-lived confirmation link must be
followed by a button press before adding a confirmed signup. The worker retries outages, purges
unconfirmed signups after 48 hours and leaves existing Resend unsubscribes intact. Only email goes
to Resend; the existing platform sync imports confirmed signups from the same audience. There is
no public login, account creation form, or recipient preference menu.

Authorized staff can export local confirmed records via the host (no public export endpoint):

```sh
sudo install -d -m 0700 /root/organizing
sudo sh -c 'umask 077; python3 /opt/eag-public/organize_export.py > /root/organizing/connect.csv'
```

Do not send from this CSV; current unsubscribe status in Resend/the platform governs outreach.
Treat exports and SQLite backups as private. Use SQLite's online backup API rather than copying a
live WAL-mode database file; keep encrypted restricted backups and test restores. Handle removal
requests in both systems. This is an organizing contact list, not the PAC campaign-finance ledger.
Check queue health via `journalctl -u eag-organize-sync -n 30`, which reports counts/status only.

To roll back a compatible frontend, stop the timer and atomically repoint
`/var/lib/eag-public/current` to `previous`. To restore the original full site, point the apex
reverse proxy at port 3101. Restore a known-good `prd` through the PR process before restarting
the timer. Check deploy logs with `journalctl -u eag-public-deploy -n 30`.
