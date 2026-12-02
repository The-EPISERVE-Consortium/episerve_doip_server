# Python library

`doip_client.StrictDOIPClient` speaks the binary DOIP 2.0 protocol of the server, over TLS by
default. The [CLI](cli.md) is built on it. Use it from a checkout of the repository
(`PYTHONPATH=.`).

```python
from doip_client import StrictDOIPClient

client = StrictDOIPClient(host="doip.episerve.zib.de", port=3567)   # TLS, certificate verified
client.hello()                                                       # {"availableOperations": ...}

fdo = client.retrieve("Q1795713406703").metadata_blocks[0]
versions = client.retrieve("Q1795713406703", "versions", limit=5).metadata_blocks[0]["versions"]

r = client.retrieve("Q1795713406703", "output/predictions.tsv")
block = r.component_blocks[0]           # component_id, media_type, content (bytes)
```

For a local server without TLS: `StrictDOIPClient("127.0.0.1", 3567, use_tls=False)`. With a
self-signed certificate: `verify_tls=False`. `timeout` (seconds, default 30) applies to each
socket operation.

## Methods

| Method | Does |
|---|---|
| `hello()`, `list_ops()` | connection check and the list of operations |
| `retrieve(object_id, component_id=None, version=None, ...)` | the FDO, a component, or with `component_id="versions"` the version list (`limit`, `include_sizes`) |
| `purge(object_id)` | drops the server's cached FDO |
| `update_component(object_id, component_id, content, media_type=..., update_token=None)` | uploads one component and commits it to lakeFS |
| `invoke(object_id, workflow, params=None)` | runs a server workflow; the EPISERVE server has none |

A `DoipResponse` has `metadata_blocks`, `component_blocks` and `workflow_blocks`. An error from
the server, such as an unknown object, comes back as a metadata block with an error message.

## Partial retrieve

```python
c = "output/predictions.tsv"
r = client.retrieve("Q1795713406703", c, size=1024)               # the first KiB
r = client.retrieve("Q1795713406703", c, offset=8192, size=4096)
r = client.retrieve("Q1795713406703", c, offset=-8)               # the last 8 bytes
r.metadata_blocks[0]      # {"offset": ..., "totalSize": ..., "partial": True, ...}
```

`size` must be positive. A negative `offset` counts from the end and cannot be combined with
`size`. An `offset` beyond the end gives no component block and `rangeNotSatisfiable: true`
with `totalSize` in the metadata block.

## Restricted objects

Pass `token=` (read token) or `exp=` and `sig=` (signed link) to `retrieve`; see
[Restricted objects](access.md). The library never reads `DOIP_READ_TOKEN` from the
environment. `update_component` uses `update_token`, else `DOIP_UPDATE_TOKEN`.
