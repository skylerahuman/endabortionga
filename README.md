# End Abortion Georgia

Three static pages: [home](site/index.html), [donations](site/donations/index.html), and
[join the network](site/join/index.html). Donations go to the hosted Givebutter campaign.
Joining starts with an email; the site collects no personal information.

```sh
python3 deploy/serve.py --root site
python3 -m unittest discover -s tests -v
```

Open http://127.0.0.1:8000. See [deployment and copy review](DEPLOYMENT.md).
