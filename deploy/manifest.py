"""Only these files can be installed or served by the public frontend."""
PAGES = {"/": "index.html", "/connect": "connect/index.html", "/support": "support/index.html"}
ALIASES = {
    "/connect/": "/connect", "/join": "/connect", "/join/": "/connect",
    "/support/": "/support", "/donate": "/support", "/donate/": "/support",
    "/donations": "/support", "/donations/": "/support",
}
ASSETS = {
    "site.css", "assets/theme.css", "assets/map.css", "assets/connect.js",
    "assets/eag-logo.png", "assets/equal-protection.webp", "data/georgia-regions.json",
    *(f"assets/map/{name}.js" for name in (
        "66o085e4", "BCu18FGX", "BERz7Ce-", "BoZYqm-J", "CGC8qxgk", "COwYch1z",
        "CYSrjPyd", "CqQ2TslL", "DzbkBi-H", "LV_xhVHX", "P3ibP_We", "i-kiBC2E", "j9CQ_e78",
    )),
}
FILES = set(PAGES.values()) | ASSETS
