# Development

```bash
git clone https://github.com/The-EPISERVE-Consortium/episerve_doip_server.git
cd episerve_doip_server
python -m venv .venv && .venv/bin/pip install -r requirements.txt
```

Run everything from the repository root with `PYTHONPATH=.`: the packages `doip_server`,
`doip_client`, `doip_shared` and `client_cli` live there.

| Folder | What |
|---|---|
| `doip_server/` | server: `main.py` (start, configuration), `protocol.py`, `handlers.py` (one function per operation), `object_registry.py` (FDO cache), `storage_lakefs.py`, `http_gateway.py` |
| `doip_client/` | the Python library |
| `doip_shared/` | shared by both: constants, sharding, signed links |
| `client_cli/` | the CLI |
| `docker/` | Dockerfile, entrypoint, the gateway's landing page |
| `tests/` | `server/`, `client/`, `shared/`, `integration/` |

## Tests

```bash
PYTHONPATH=. .venv/bin/python -m pytest -q
PYTHONPATH=. .venv/bin/python -m pytest -m "not lakefs_write" -q    # without the manual lakeFS write tests
```

`pytest.ini` turns on the asyncio mode of pytest-asyncio.

## Release

A push to `main` runs `ci__test_build_push.yml`: the tests, then the Docker image
`ghcr.io/the-episerve-consortium/episerve_doip_server` (`latest` and a tag per commit). The
deployment in the cluster uses `latest`; restart it to take a new image:

```bash
kubectl -n default rollout restart deployment/doip-server
```

A tag such as `v0.0.10` runs `build-doip-cli-binary.yml`: it writes the version into the CLI,
runs the tests, builds the CLI for Linux, macOS and Windows and publishes them as a GitHub
release.

## Documentation

This site is built with [Zensical](https://zensical.org) from the folder `docs/` and the
settings in `zensical.toml`. The workflow `docs.yml` publishes it on GitHub Pages on every push
to `main`.

```bash
.venv/bin/pip install -r requirements-docs.txt
.venv/bin/zensical serve -a localhost:8003
.venv/bin/zensical build --clean --strict         # what the workflow runs
```

The look follows the [EPISERVE website](https://episerve.zib.de/). The colours and shapes are
in `docs/stylesheets/episerve.css`; `docs/assets/` holds the favicon, the wordmark (the letters
outlined from Inter Bold) and the Inter fonts (SIL Open Font License, `fonts/OFL.txt`). The site
loads nothing from other servers, not even fonts from Google (`font = false`). The same files are
in the documentation of `episerve_client` and `episerve_api_server`; when you change one, copy it
to the others. Zensical is pinned in `requirements-docs.txt`, because the stylesheet also styles
some of the theme's own classes: after raising the version, check the look before pushing.
