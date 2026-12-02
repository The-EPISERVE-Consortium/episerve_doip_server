# CLI

`episerve-doip-cli` talks DOIP 2.0 to the server. By default it connects to
`doip.episerve.zib.de:3567` with TLS.

## Install

Every [release](https://github.com/The-EPISERVE-Consortium/episerve_doip_server/releases) has
a single-file program for Linux, macOS and Windows; it needs no Python.

```bash
mkdir -p ~/.local/bin
curl -fsSL -o ~/.local/bin/episerve-doip-cli \
  https://github.com/The-EPISERVE-Consortium/episerve_doip_server/releases/latest/download/episerve-doip-cli-linux
chmod +x ~/.local/bin/episerve-doip-cli
episerve-doip-cli --cli-version
```

On macOS use `episerve-doip-cli-macos`, on Windows `episerve-doip-cli-windows.exe`. From the
source code, `PYTHONPATH=. python -m client_cli.main` is the same program.

## Actions

| `--action` | Does |
|---|---|
| `hello` | checks the connection and lists the operations |
| `list_ops` | lists the operations |
| `retrieve` | without `--component`: the FDO; with it: the component |
| `versions` | the versions (lakeFS commits) of the object |
| `update` | uploads one component (needs the update token, see [Restricted objects](access.md)) |
| `invoke` | runs a server workflow; the EPISERVE server has none (see [Running the server](server.md#operations)) |
| `purge` | drops the server's cached FDO of the object |
| `demo` | `hello`, then `retrieve` |

```bash
episerve-doip-cli --action retrieve --object-id Q1795713406703
episerve-doip-cli --action versions --object-id Q1795713406703
episerve-doip-cli --action retrieve --object-id Q1795713406703 \
  --component output/predictions.tsv --output .                # saves predictions.tsv
episerve-doip-cli --action retrieve --object-id Q1795713406703 \
  --component output/predictions.tsv --version <commit> --output old.tsv
```

## Options

| Option | Meaning |
|---|---|
| `--host`, `--port` | server, default `doip.episerve.zib.de` and `3567` |
| `--no-tls` | plaintext, for a local server |
| `--secure` | verify the TLS certificate |
| `--object-id` | the QID |
| `--component` | component ID: the path below the object's `components/` folder, such as `output/predictions.tsv` |
| `--version` | commit ID for `retrieve`, default `latest` |
| `--output` | file or folder to save the component to; a folder keeps its file name (`predictions.tsv`). Without it, the component goes to stdout |
| `--size`, `--offset` | only part of the component, see below |
| `--read-token` | token for restricted objects; else `DOIP_READ_TOKEN`, else `DOIP_UPDATE_TOKEN` |
| `--input`, `--media-type`, `--update-token` | file, media type and token for `update`; the token defaults to `DOIP_UPDATE_TOKEN` |
| `--workflow`, `--params` | workflow name and JSON parameters for `invoke` |
| `--force-json-output` | print one JSON result, see below |
| `--cli-version`, `--no-cli-update-check` | see below |

## Partial retrieve

`--size N` fetches `N` bytes from `--offset` (default the start). A negative `--offset` counts
from the end and cannot be combined with `--size`. Only those bytes are read from lakeFS.

```bash
C="--action retrieve --object-id Q1795713406703 --component output/predictions.tsv"
episerve-doip-cli $C --size 4096 --output head.tsv
episerve-doip-cli $C --offset 8192 --size 4096 --output part.bin
episerve-doip-cli $C --offset -8 --output tail.bin
```

An offset beyond the end is an error that reports the component's size.

## JSON output

With `--force-json-output` the CLI prints exactly one JSON object on stdout and nothing else:

```json
{"action": "retrieve", "object_id": "Q1795713406703", "ok": true, "result": {"metadata_blocks": [...]}}
```

On failure it is `{"action": ..., "object_id": ..., "ok": false, "error": "..."}` with exit code
`1`; an error reported by the server, such as an unknown object, is a failure too. A component
retrieve needs `--output` in this mode. For partial retrieves the result also has `offset`,
`totalSize` and `partial`. `demo` is not available.

## Version and updates

```bash
episerve-doip-cli --cli-version     # exit code 0: up to date, 1: newer release, 2: check failed
```

When run in a terminal, the CLI checks once a day for a newer release and prints a notice on
stderr. It never checks in CI, when stderr is not a terminal, or for development builds, and
never offers `rc` releases. `--no-cli-update-check` or `EPISERVE_NO_CLI_UPDATE_CHECK=1` turn the
check off. The result is cached for 24 hours in `~/.cache/episerve/` (`%LOCALAPPDATA%` on
Windows); a failed check counts as "no update".
