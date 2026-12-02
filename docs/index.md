# EPISERVE DOIP server

The DOIP server gives access to the FAIR Digital Objects (FDOs) of the EPISERVE platform: the
processed datasets and the model runs. Each object has a QID such as `Q1795713406703`, a
metadata record (its FDO) and files, the **components**. The server reads both from lakeFS and
serves them over the [Digital Object Interface Protocol](https://www.dona.net/digitalobjectarchitecture)
(DOIP 2.0) and over plain HTTP.

| Access | Address |
|---|---|
| HTTP gateway | <https://doip.episerve.zib.de/doip/retrieve/&lt;QID&gt;> |
| DOIP 2.0 (binary, TLS) | `doip.episerve.zib.de`, port `3567` |
| Source | <https://github.com/The-EPISERVE-Consortium/episerve_doip_server> |

## Quick start

With `curl`:

```bash
D=https://doip.episerve.zib.de/doip
curl -s $D/retrieve/Q1795713406703 | jq .                       # the FDO
curl -s "$D/versions/Q1795713406703?limit=3" | jq .             # its versions
curl -OJ $D/retrieve/Q1795713406703/output/predictions.tsv
```

With the [CLI](cli.md):

```bash
episerve-doip-cli --action hello
episerve-doip-cli --action retrieve --object-id Q1795713406703
episerve-doip-cli --action retrieve --object-id Q1795713406703 \
  --component output/predictions.tsv --output .
```

The files of an object are listed in its FDO under `kernel` → `fdo:hasComponent`. The
component ID is the `@id` there without the leading `components/`: `@id`
`components/output/predictions.tsv` is the component `output/predictions.tsv`.

Most users don't need DOIP directly: the [EPISERVE client](https://the-episerve-consortium.github.io/episerve_client/)
and the catalog at <https://data.episerve.zib.de> link to these files.

## In this documentation

- [HTTP gateway](http-gateway.md): the HTTP endpoints, partial downloads, versions.
- [CLI](cli.md): the command line program `episerve-doip-cli`.
- [Python library](python-client.md): `StrictDOIPClient`.
- [Restricted objects](access.md): read tokens, signed links, updates.
- [Running the server](server.md): configuration, ports, TLS, Docker, the protocol.
- [Development](development.md): tests, releases, this documentation.

## How it fits together

```
lakeFS (data-processed, model-runs)
   │  <QID>.fdo.json and components, sharded 2-2-2: 17/95/71/Q1795713406703/
   ▼
DOIP server ── port 3567: DOIP 2.0 ──► CLI, Python library
   │
   └─ HTTP gateway (port 80, https://doip.episerve.zib.de) ──► browsers, CKAN, API server
```

The server tries the configured lakeFS repositories in order and caches each object's FDO for
five minutes. The HTTP gateway is a client of the DOIP server in the same container.

## Why DOIP, when there is the EPISERVE client?

The [EPISERVE client](https://the-episerve-consortium.github.io/episerve_client/) builds on
this server rather than replacing it: it downloads its files from here, and so do the catalog,
the model runs and the API server. The DOIP server provides:

- **a stable address per object** (`/doip/retrieve/<QID>`), independent of where the data is stored;
- **exact versions** (`?version=<commit>`), so model runs can be reproduced;
- **access without storage credentials**, with tokens or signed links for restricted objects;
- **partial reads**, so large files can be previewed without downloading them;
- **an open standard** (DOIP 2.0, FAIR Digital Objects), usable without our client.
