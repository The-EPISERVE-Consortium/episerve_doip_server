# HTTP gateway

The gateway (`doip_server/http_gateway.py`, FastAPI) makes the objects available over plain
HTTP. It runs in the same container as the DOIP server, on port 80, and passes every request on
to it. In EPISERVE it is <https://doip.episerve.zib.de>.

| Endpoint | Returns |
|---|---|
| `GET /doip/retrieve/<QID>` | the object's FDO (JSON); `?version=<commit>` at that version |
| `GET /doip/retrieve/<QID>/<component>` | the component as a file; see below |
| `HEAD /doip/retrieve/<QID>/<component>` | its headers, with the real `Content-Length`, without loading it |
| `GET /doip/versions/<QID>` | the versions (lakeFS commits) of the object; `?limit=N`, `?include_sizes=true` |
| `POST /doip/purge/<QID>` | drops the cached FDO, so the next request reads it again |
| `GET /` | a landing page |
| `GET /<QID>` | a page with the links for that object |

```bash
D=https://doip.episerve.zib.de/doip
curl -s $D/retrieve/Q1795713406703 | jq -r '.kernel."fdo:hasComponent"[]."@id"'
curl -s "$D/versions/Q1795713406703?limit=5&include_sizes=true" | jq .
```

## Components

`<component>` is the file's path below the object's `components/` folder, such as
`output/predictions.tsv`: the `@id` in the FDO's `fdo:hasComponent` without the leading
`components/`. It is an exact name: no extension is added or guessed.

- `Content-Type` is the component's media type (else `application/octet-stream`), and
  `Content-Disposition` names the file, so `curl -OJ` keeps the name.
- `?version=<commit>` returns the component at that version; the commit IDs come from
  `/doip/versions/<QID>`.
- `?force_reload` drops the cached FDO first.
- `404` means the object or component does not exist, `502` that lakeFS or the DOIP server
  failed. For restricted objects see [Restricted objects](access.md).

## Partial downloads

Large components, such as Parquet files, don't have to be loaded completely. Only the requested
bytes are read from lakeFS:

- `Range: bytes=a-b`, `bytes=a-` and `bytes=-n` give `206 Partial Content` with
  `Content-Range: bytes start-end/total`. A start beyond the end gives `416`.
- `?size=N` gives the first `N` bytes (`206`), or the whole component with `200` if it is not
  longer. With both, `size` wins.
- Several ranges, a malformed header and `bytes=0-` give the whole component.

```bash
F=$D/retrieve/Q1795713406703/output/predictions.tsv
curl -sI $F                       # size, without loading the file
curl -s -r 0-1023 $F              # the first KiB
curl -s -r -8 -o tail.bin $F      # the last 8 bytes, e.g. a Parquet footer
curl -s "$F?size=1024"
```

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `DOIP_BACKEND_HOST`, `DOIP_BACKEND_PORT` | `127.0.0.1`, `3567` | the DOIP server; `DOIP_HOST`/`DOIP_PORT` are older names. Port `80` is replaced by `3567` |
| `DOIP_USE_TLS` | on if `certs/server.crt` exists | TLS to the DOIP server |
| `DOIP_VERIFY_TLS` | `false` | verify its certificate |
| `CORS_ALLOWED_ORIGINS` | — | comma-separated origins allowed to fetch components from a browser (`GET` with `Range`) |

Run it on its own:

```bash
uvicorn doip_server.http_gateway:app --host 0.0.0.0 --port 80
```
