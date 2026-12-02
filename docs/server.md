# Running the server

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
export LAKEFS_URL=https://lake-episerve.zib.de LAKEFS_USER=<key> LAKEFS_PASSWORD=<secret>
export LAKEFS_REPOS=data-processed,model-runs
PYTHONPATH=. .venv/bin/python -m doip_server.main            # --port 3567 is the default
```

The server checks at start whether lakeFS can be reached and logs its configuration with the
secrets masked.

## Ports and TLS

| Port | What |
|---|---|
| `3567` (`--port`) | DOIP 2.0, binary |
| `3568` (`--port` + 1) | a JSON listener with its own framing; see [below](#the-port-3568-listener) |
| `80` | the [HTTP gateway](http-gateway.md), in the Docker image |

TLS is on for both TCP ports when `certs/server.crt` and `certs/server.key` (PEM) exist,
otherwise they are plaintext. In EPISERVE, port 3567 is public with TLS; port 3568 is not
exposed.

## Configuration

`config.yaml` in the working folder is read first (`config.yaml.txt` is a template); environment
variables override it.

| Variable | `config.yaml` | Meaning |
|---|---|---|
| `LAKEFS_URL` | `lakefs.url` | lakeFS address; `https://` is added if missing |
| `LAKEFS_USER`, `LAKEFS_PASSWORD` | `lakefs.user`, `lakefs.password` | lakeFS access key and secret; the password is also the update token |
| `LAKEFS_REPOS` | `lakefs.repos` | repositories to search, in this order, e.g. `data-processed,model-runs` |
| — | `lakefs.branch` | branch, default `main` |
| `DOIP_READ_TOKEN` | `access.read_token` | token for [restricted objects](access.md) |
| `DOIP_LINK_SECRET` | `access.link_secret` | secret for [signed links](access.md#signed-links) |
| `DOIP_MANIFEST_CACHE_TTL` | — | seconds an FDO stays cached, default `300`; `0`: until purge or restart |
| `OLLAMA_API_KEY` | `ollama.api_key` | read but not used at present |

The gateway has its own settings, see [HTTP gateway](http-gateway.md#settings).

## Storage

An object `Q1795713406703` is the folder `17/95/71/Q1795713406703/` (`doip_shared/sharding.py`)
on the branch `main` (`lakefs.branch`) of one of the repositories: `Q1795713406703.fdo.json` is its FDO, its files
are below `components/`. The server takes the first repository that has the object. Older
versions are read at a lakeFS commit.

## Docker

The image `ghcr.io/the-episerve-consortium/episerve_doip_server` runs the DOIP server and the
HTTP gateway (Uvicorn, port 80) in one container; `docker/entrypoint.sh` starts both.

```bash
docker build -f docker/Dockerfile -t episerve-doip .
docker run --rm -p 80:80 -p 3567:3567 \
  -e LAKEFS_URL=https://lake-episerve.zib.de \
  -e LAKEFS_USER=<key> -e LAKEFS_PASSWORD=<secret> \
  -e LAKEFS_REPOS=data-processed,model-runs \
  -v $PWD/certs:/app/certs \
  episerve-doip
```

The build creates a self-signed certificate (CN=localhost), so the image uses TLS by default;
`--build-arg GENERATE_SELF_SIGNED=false` leaves it out, and a mounted `/app/certs` replaces it.
The deployment in the cluster is in `episerve-k8s` (`apps/doip-server/`).

## Operations

| Operation | Code | Does |
|---|---|---|
| `hello` | `0x01` | status and available operations |
| `retrieve` | `0x02` | FDO, component, `versions` or `rocrate` (an RO-Crate built from the object) |
| `update` | `0x03` | writes one component and commits it; needs the [update token](access.md#updates) |
| `invoke` | `0x05` | runs a workflow; there are none, see below |
| `describe` | `0x06` | the FDO |
| `purge` | `0x07` | drops the cached FDO |
| `list_ops` | `0x04` | the operations |

`invoke` runs the workflows listed in `WORKFLOWS` in `doip_server/workflows.py`. The EPISERVE
server has none, so every `invoke` is refused with "Unsupported workflow". The former
`equation_extraction` workflow from the MaRDI project was removed. A workflow that changes data
has to check the update token itself: `invoke` only checks read access.

## Protocol

Each message is a header (`>BBBBHI`: version, message type, operation, flags, length of the
object ID, length of the payload), the object ID, and blocks: metadata (JSON), components
(bytes) and workflow results. `doip_server/protocol.py` has the details; `doip_client` mirrors
it.

## The port 3568 listener

This listener takes JSON segments, each a 4-byte big-endian length followed by that many bytes;
a zero length ends the message. It passes them to the same handlers and answers with a JSON
status segment and the component bytes.

This is **not** the DOIP 2.0 text framing that `doipy`/`doip-sdk` use: a JSON segment ended by
a `#` line, an empty `#` line at the end, `@` before byte segments. A `doipy` request to this
port hangs, because the server reads the first four bytes of the JSON as a length of about
2 GB. No known client uses this listener.
