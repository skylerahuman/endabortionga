"""Only these files can be installed or served by the public frontend."""
PAGES = {"/": "index.html", "/connect": "connect/index.html", "/support": "support/index.html"}
ALIASES = {
    "/connect/": "/connect", "/join": "/connect#join-network", "/join/": "/connect#join-network",
    "/join-the-fight": "/connect#join-network", "/join-the-fight/": "/connect#join-network",
    "/support/": "/support", "/donate": "/support", "/donate/": "/support",
    "/donations": "/support", "/donations/": "/support",
}
ASSETS = {"site.css", "assets/theme.css", "assets/eag-logo.png", "assets/equal-protection.webp"}
FILES = set(PAGES.values()) | ASSETS
