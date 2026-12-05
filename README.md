# End Abortion Georgia

- [Home](site/index.html): mission and two actions.
- [Connect](site/connect/index.html): email signup with optional ZIP.
- [Give](site/support/index.html): the live Givebutter form, embedded directly on the page.

```sh
python3 deploy/serve.py --root site
python3 -m unittest discover -s tests -v
```

Open http://127.0.0.1:8000. Local preview does not send email. See [deployment notes](DEPLOYMENT.md).
