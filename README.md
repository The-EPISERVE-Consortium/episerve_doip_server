# EPISERVE DOIP server

The DOIP server gives access to the FAIR Digital Objects of the EPISERVE platform, the processed
datasets and model runs stored in lakeFS, over DOIP 2.0 and plain HTTP.

**Documentation: <https://the-episerve-consortium.github.io/episerve_doip_server/>**

| Access | Address |
|---|---|
| HTTP gateway | `https://doip.episerve.zib.de/doip/retrieve/<QID>[/<component>]` |
| DOIP 2.0 (TLS) | `doip.episerve.zib.de:3567` |
| CLI | `episerve-doip-cli`, from the [releases](https://github.com/The-EPISERVE-Consortium/episerve_doip_server/releases) |

```bash
curl -s https://doip.episerve.zib.de/doip/retrieve/Q1795713406703 | jq .
curl -OJ https://doip.episerve.zib.de/doip/retrieve/Q1795713406703/output/predictions.tsv
episerve-doip-cli --action retrieve --object-id Q1795713406703
```

## Development

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
PYTHONPATH=. .venv/bin/python -m pytest -q
PYTHONPATH=. .venv/bin/python -m doip_server.main     # needs LAKEFS_URL, LAKEFS_USER, LAKEFS_PASSWORD, LAKEFS_REPOS
```

Configuration, Docker, releases and the documentation itself: see
[Running the server](https://the-episerve-consortium.github.io/episerve_doip_server/server/) and
[Development](https://the-episerve-consortium.github.io/episerve_doip_server/development/).
