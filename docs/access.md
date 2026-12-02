# Restricted objects

Objects are public unless their FDO has `profile.accessRights: restricted`. Then their content
is served only to requests with the **read token** or a valid **signed link**. Their FDO and
their version list stay public.

The check covers component retrieves (also older versions), the `rocrate` element and `invoke`.

## Read token

The server's read token is `DOIP_READ_TOKEN` (or `access.read_token` in `config.yaml`). If it
is unset, the update token is used instead (see below); then anyone who can read can also
update, so set a separate read token to hand out read access only. If neither is set,
restricted objects are refused to everyone.

| Client | How to send it |
|---|---|
| HTTP gateway | `Authorization: Bearer <token>`; missing: `401`, wrong: `403` |
| DOIP | `"token"` in the request's metadata block; `StrictDOIPClient.retrieve(..., token=...)` |
| CLI | `--read-token`, else `DOIP_READ_TOKEN`, else `DOIP_UPDATE_TOKEN` |

The Python library never reads `DOIP_READ_TOKEN` from the environment: the gateway runs next
to the server, and such a fallback would authorize every request it passes on.

## Signed links

A browser cannot send a token, for example the Parquet preview in the catalog. For that, a
component of a restricted object can be requested with `?exp=<unix seconds>&sig=<signature>`:

```
sig = hex( HMAC-SHA256( DOIP_LINK_SECRET, "<QID>\n<component>\n<exp>" ) )
```

`doip_shared/signing.py` creates and checks them. A link is valid for that object and
component until `exp`, for `GET` and `HEAD` of components (not for `rocrate` or `invoke`). A
missing or wrong signature gives `403`. `DOIP_LINK_SECRET` can only create read links; CKAN has
the same secret. Unset means signed links are refused.

## Changes take up to five minutes

The server caches each FDO for `DOIP_MANIFEST_CACHE_TTL` seconds (default `300`; `0`: until a
purge or restart), and the check reads that copy. A change of `accessRights` therefore takes
effect within five minutes, or at once after `POST /doip/purge/<QID>` or `?force_reload`.

## Updates

`update` writes one component of an existing object and commits it to lakeFS; the other
components stay unchanged. It needs the **update token**, which is the server's lakeFS password
(`LAKEFS_PASSWORD`). The CLI takes it from `--update-token` or `DOIP_UPDATE_TOKEN`:

```bash
episerve-doip-cli --host localhost --no-tls --action update --object-id Q1795713406703 \
  --component output/predictions.tsv --input predictions.tsv \
  --media-type text/tab-separated-values --update-token "$DOIP_UPDATE_TOKEN"
```

Component IDs are exact: a file uploaded as `output/report` is retrieved as `output/report`,
not `output/report.pdf`.
