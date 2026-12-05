# Review and deploy

## Review the copy

Read the three HTML files in `site/` (51 words in the main content including headings and
buttons). Verify that the home page's single mission sentence reflects the organization's position,
the Givebutter campaign is receiving donations, and someone monitors `info@endabortionga.org` for
join requests. The campaign link matched the prior live site's donation configuration, and the
address was listed on its join page; this does not establish that mail is being delivered.

The [End Abortion Georgia NotebookLM notebook](https://notebook.google.com/notebook/da817bd5-4090-4862-9de6-c841434bcb1e)
provided background on equal protection and Christian framing. Its cited sources (including *The
Five Tenets of Abolitionism* and *On Abolishing Abortion*) are not statements by End Abortion
Georgia. The site does not attribute those organizations' positions, programs, or claims to us.
The old content and bill text, including the coercion language, are not in the deployable site.
Archived source remains in Git history. Existing private data is not migrated or deleted.

## Normal release

1. Push to `dev` and create a PR from `dev` into `prd`.
2. Review copy in that PR and wait for the required `build` check. The repository owner merges.
3. The `prd` push workflow tests and publishes a ZIP to a commit-specific GitHub Release.
   The Lightsail timer polls protected `prd`, accepts only a successful push workflow for its
   exact HEAD, checks the GitHub asset digest, and atomically switches the active files.
   PRs and dev prereleases cannot deploy. No GitHub or AWS credential is needed for the pull.
4. Check the public site and `journalctl -u eag-public-deploy -n 30`. The public paths are `/`,
   `/donations/`, and `/join/`; legacy content and APIs return 404.

## Lightsail bootstrap

This targets `endabortionga-inbox-vm` in `us-east-2`. Use Systems Manager for host access. The
existing Caddy reverse proxy for the apex must continue to forward to host port 3101. Only
Caddy should expose web ports publicly; do not open 3101 in the Lightsail firewall.

As root, from a trusted checkout (repeat when the trusted host code or units change):

```sh
install -d -m 0755 /opt/eag-public /var/lib/eag-public
install -m 0644 deploy/{serve.py,pull-release.py} /opt/eag-public/
install -m 0644 deploy/eag-public.service deploy/eag-public-deploy.{service,timer} /etc/systemd/system/
systemctl daemon-reload
python3 /opt/eag-public/pull-release.py --verify-dev
systemctl enable --now eag-public-deploy.timer
```

Install these three unit files: `eag-public.service`, `eag-public-deploy.service`, and
`eag-public-deploy.timer`. On the first compatible production release, the new service takes
over port 3101 and disables the old service after a successful health check. If the health
check fails, the old service is restored. Subsequent releases switch the symlink without
restarting. The host is never sent application code to execute as part of an ordinary release.

For rollback, stop the timer and atomically replace `/var/lib/eag-public/current` with a
symlink to the absolute path returned by `readlink /var/lib/eag-public/previous`. If there is
no previous static release, disable/stop `eag-public.service`, remove only the `current` symlink,
and enable/start `eag-site.service` if still installed. Restore a known-good `prd` through the PR
process before restarting the timer.
