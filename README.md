# End Abortion Georgia

- [Home](site/index.html): mission and two actions.
- [Connect](site/connect/index.html): the original interactive Georgia map and email link.
- [Give](site/support/index.html): the live Givebutter form, embedded directly on the page.

```sh
python3 deploy/serve.py --root site --regions-url https://endabortionga.org/api/regions
python3 -m unittest discover -s tests -v
```

Open http://127.0.0.1:8000. See [deployment notes](DEPLOYMENT.md).
