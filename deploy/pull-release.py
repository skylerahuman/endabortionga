"""Trusted Lightsail updater. Never execute files from a downloaded release."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time
from urllib.error import URLError
from urllib.request import Request, urlopen

REPO = "skylerahuman/endabortionga"
BASE = Path("/var/lib/eag-public")
FILES = {"index.html", "donations/index.html", "join/index.html", "site.css"}
LIMIT = 256 * 1024
SERVICE = "eag-public.service"
LEGACY = "eag-site.service"


def get(url, limit):
    with urlopen(Request(url, headers={"User-Agent": "eag-lightsail"}), timeout=30) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Oversized response")
    return data


def api(endpoint):
    return json.loads(get(f"https://api.github.com/repos/{REPO}/{endpoint}", 2 * 1024 * 1024))


def head(branch):
    commit = api(f"branches/{branch}")["commit"]["sha"]
    if not re.fullmatch("[0-9a-f]{40}", commit):
        raise ValueError("Invalid commit")
    return commit


def select(link, target):
    next_link = link.with_suffix(".next")
    next_link.unlink(missing_ok=True)
    next_link.symlink_to(target)
    next_link.replace(link)


def systemctl(*args, check=True):
    return subprocess.run(["systemctl", *args], check=check).returncode


def fetch(branch, commit, target):
    runs = api(f"actions/workflows/tests.yml/runs?branch={branch}&head_sha={commit}"
               "&event=push&status=success&per_page=5")["workflow_runs"]
    if not any(r["head_sha"] == commit and r["head_branch"] == branch and r["event"] == "push"
               and r["conclusion"] == "success" and r["head_repository"]["full_name"] == REPO for r in runs):
        print(f"{branch}: waiting for a successful push workflow at {commit}", flush=True)
        return False
    # Static source is the release. Read only these files at the exact tested Git
    # commit; no mutable release tags, build credentials, or deployment scripts.
    source = f"https://raw.githubusercontent.com/{REPO}/{commit}/site/"
    try:
        for name in sorted(FILES):
            data = get(source + name, LIMIT)
            if not data:
                raise ValueError(f"Empty release file: {name}")
            path = target / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    except URLError as error:
        if getattr(error, "code", None) == 404:
            print(f"{branch}: {commit} has no complete static release", flush=True)
            return False
        raise
    return True


def validate_health(release):
    for _ in range(20):
        try:
            for path, name in (("", "index.html"), ("donations/", "donations/index.html"),
                               ("join/", "join/index.html"), ("site.css", "site.css")):
                if get("http://127.0.0.1:3101/" + path, LIMIT) != (release / name).read_bytes():
                    raise ValueError("Live content differs from release")
            return
        except (URLError, OSError, ValueError):
            time.sleep(0.5)
    raise RuntimeError("Local HTTP health check failed")


def deploy(verify_dev):
    branch = "dev" if verify_dev else "prd"
    commit = head(branch)
    current = BASE / "current"
    previous = current.resolve(strict=True) if current.is_symlink() else None
    release = BASE / commit
    if not verify_dev and previous == release:
        print(f"prd: already at {commit}", flush=True)
        return
    with tempfile.TemporaryDirectory(dir=BASE) as work:
        staging = Path(work) / "site"
        if not fetch(branch, commit, staging):
            if verify_dev:
                raise RuntimeError("No tested dev release")
            return
        if head(branch) != commit:
            raise RuntimeError("Branch changed during download; retry next poll")
        if verify_dev:
            print(f"dev: verified {commit}; production unchanged", flush=True)
            return
        if not release.exists():
            staging.rename(release)
        elif any((release / f).read_bytes() != (staging / f).read_bytes() for f in FILES):
            raise ValueError("Existing release differs from tested Git commit")
    select(current, release)
    try:
        if previous is None:
            systemctl("start", SERVICE)
        validate_health(release)
        if previous is None:
            systemctl("enable", SERVICE)
            if systemctl("is-enabled", "--quiet", LEGACY, check=False) == 0:
                systemctl("disable", LEGACY)
        else:
            select(BASE / "previous", previous)
    except Exception:
        if previous:
            select(current, previous)
        else:
            current.unlink(missing_ok=True)
            systemctl("disable", "--now", SERVICE, check=False)
            if Path("/etc/systemd/system/eag-site.service").is_file():
                systemctl("enable", "--now", LEGACY)
        raise
    print(f"prd: deployed {commit}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-dev", action="store_true", help="Fetch the tested dev release without deploying")
    deploy(parser.parse_args().verify_dev)
