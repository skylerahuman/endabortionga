# End Abortion Georgia deployment

Public URLs are `/`, `/connect`, and `/support`. `/join` and `/donations` redirect for compatibility.
Old article routes, bill text and account screens are not exposed by the new frontend. The existing
application, data and payment integration are not deleted.

## Frontend assets

The logo, typography, palette, map CSS, map data and map JavaScript assets came from the previous
public production build. `site/assets/connect.js` mounts that exact map component without loading
the old site navigation or sections. `deploy/serve.py` serves only files in `deploy/manifest.py`
and forwards the single read-only aggregate endpoint to the legacy app over loopback. Give embeds
the existing campaign checkout directly and keeps a separate-page link only as a fallback. The
site does not process payments.

## Releases

Push to `dev` and open a PR from `dev` to protected `prd`. After the owner merges and the GitHub
`prd` workflow passes, `eag-public-deploy.timer` pulls allowlisted static assets from that exact
commit. It switches releases by atomic symlink and verifies all three pages and the live region API
locally. The poll runs about every five minutes; no secrets go to GitHub Actions.

The public frontend runs on port 3103 behind Caddy and the original backend remains on port 3101.
Neither port should be opened in the Lightsail firewall. The public Caddy apex upstream is
`host.docker.internal:3103`. Do not change the other sites or mail services.

Trusted host files in `deploy/` are installed separately by SSM. Install `serve.py`,
`pull-release.py`, and `manifest.py` to `/opt/eag-public/` and the three `eag-public*` unit files
to `/etc/systemd/system/`. Reload systemd and enable `eag-public-deploy.timer`.

To roll back a compatible frontend, stop the timer and atomically repoint
`/var/lib/eag-public/current` to `previous`. To restore the original full site, point the apex
reverse proxy at port 3101. Restore a known-good `prd` through the PR process before restarting
the timer. Check deploy logs with `journalctl -u eag-public-deploy -n 30`.
