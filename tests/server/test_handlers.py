import asyncio
from pathlib import Path

import pytest
import yaml

from doip_server import handlers, object_registry, protocol, storage_lakefs


class StubRegistry(object_registry.ObjectRegistry):
    def __init__(self, components):
        """Initialize stub registry with predefined components.

        Args:
            components: Component entries to return for any request.
        """
        super().__init__()
        self._components = components

    async def get_components(self, qid):
        """Return stubbed components for any QID.

        Args:
            qid: Ignored object identifier.

        Returns:
            list[dict]: Predefined component metadata.
        """
        return self._components

    async def fetch_fdo_object(self, pid):
        """Return a minimal manifest to avoid network access during tests."""
        return {"kernel": {"fdo:hasComponent": self._components}}

    async def _resolve(self, pid: str) -> tuple[dict, str]:
        """Route through fetch_fdo_object so instance-level patches are honoured."""
        pid = pid.upper()
        manifest = await self.fetch_fdo_object(pid)
        return manifest, "test-repo"


@pytest.mark.asyncio
async def test_handle_hello_returns_capabilities():
    """Ensure hello handler returns basic status and operations metadata.

    Returns:
        None
    """
    registry = StubRegistry([])
    request = protocol.DOIPMessage(
        version=protocol.DOIP_VERSION,
        msg_type=protocol.MSG_TYPE_REQUEST,
        operation=protocol.OP_HELLO,
        flags=0,
        object_id="",
        metadata_blocks=[{"operation": "hello"}],
    )

    response = await handlers.handle_hello(request, registry)

    assert response.msg_type == protocol.MSG_TYPE_RESPONSE
    assert response.operation == protocol.OP_HELLO
    meta = response.metadata_blocks[0]
    assert meta["operation"] == "hello"
    assert meta["status"] == "ok"
    assert "availableOperations" in meta


@pytest.mark.asyncio
async def test_retrieve_metadata_for_qid(monkeypatch):
    registry = StubRegistry([])
    request = protocol.DOIPMessage(
        version=protocol.DOIP_VERSION,
        msg_type=protocol.MSG_TYPE_REQUEST,
        operation=protocol.OP_RETRIEVE,
        flags=0,
        object_id="Q123",
        metadata_blocks=[]
    )

    response = await handlers.handle_retrieve(request, registry)

    assert response.msg_type == protocol.MSG_TYPE_RESPONSE
    assert response.operation == protocol.OP_RETRIEVE
    assert len(response.metadata_blocks) == 1
    assert response.component_blocks == []


@pytest.mark.asyncio
async def test_retrieve_fdo_metadata(monkeypatch):
    async def fake_fetch_fdo(pid):
        return {"foo": "bar"}

    # Registry returns JSON-LD FDO metadata
    registry = StubRegistry([])
    registry.fetch_fdo_object = fake_fetch_fdo

    request = protocol.DOIPMessage(
        version=protocol.DOIP_VERSION,
        msg_type=protocol.MSG_TYPE_REQUEST,
        operation=protocol.OP_RETRIEVE,
        flags=0,
        object_id="Q123",
        metadata_blocks=[]
    )

    response = await handlers.handle_retrieve(request, registry)

    assert response.msg_type == protocol.MSG_TYPE_RESPONSE
    assert response.operation == protocol.OP_RETRIEVE

    # Metadata present, no binary components
    assert response.component_blocks == []
    assert response.metadata_blocks == [{"foo": "bar"}]


@pytest.mark.asyncio
async def test_retrieve_specific_component(monkeypatch):
    async def fake_ensure(): return True
    async def fake_get_bytes(qid, comp, repo, version=None): return b"hello"
    async def fake_fetch_fdo(pid):
        return {
            "kernel": {
                "fdo:hasComponent": [
                    {
                        "@id": "components/primary.pdf",
                        "componentId": "primary.pdf",
                        "mediaType": "application/pdf",
                    }
                ]
            }
        }

    monkeypatch.setattr(handlers.storage_lakefs, "ensure_lakefs_available", fake_ensure)
    monkeypatch.setattr(handlers.storage_lakefs, "get_component_bytes", fake_get_bytes)

    registry = StubRegistry([])
    registry.fetch_fdo_object = fake_fetch_fdo

    request = protocol.DOIPMessage(
        version=protocol.DOIP_VERSION,
        msg_type=protocol.MSG_TYPE_REQUEST,
        operation=protocol.OP_RETRIEVE,
        flags=0,
        object_id="Q123",
        metadata_blocks=[{"element": "primary.pdf"}],
    )

    response = await handlers.handle_retrieve(request, registry)

    assert response.msg_type == protocol.MSG_TYPE_RESPONSE
    assert response.operation == protocol.OP_RETRIEVE
    assert response.metadata_blocks == []

    assert len(response.component_blocks) == 1
    comp = response.component_blocks[0]
    assert comp.component_id == "primary.pdf"
    assert comp.content == b"hello"
    assert comp.media_type == "application/pdf"


@pytest.mark.asyncio
async def test_retrieve_component_from_fdo_json_manifest(monkeypatch):
    """Component retrieval works when the manifest uses the FDO JSON kernel structure."""

    async def fake_ensure():
        return True

    async def fake_get_bytes(qid, comp, repo, version=None):
        return b"parquet-data"

    async def fake_fetch_fdo(pid):
        return {
            "@id": pid,
            "kernel": {
                "fdo:hasComponent": [
                    {
                        "@id": "components/data.parquet",
                        "componentId": "data.parquet",
                        "mediaType": "application/vnd.apache.parquet",
                    }
                ]
            },
        }

    monkeypatch.setattr(handlers.storage_lakefs, "ensure_lakefs_available", fake_ensure)
    monkeypatch.setattr(handlers.storage_lakefs, "get_component_bytes", fake_get_bytes)

    registry = StubRegistry([])
    registry.fetch_fdo_object = fake_fetch_fdo

    request = protocol.DOIPMessage(
        version=protocol.DOIP_VERSION,
        msg_type=protocol.MSG_TYPE_REQUEST,
        operation=protocol.OP_RETRIEVE,
        flags=0,
        object_id="Q123",
        metadata_blocks=[{"element": "data.parquet"}],
    )

    response = await handlers.handle_retrieve(request, registry)

    assert response.metadata_blocks == []
    assert len(response.component_blocks) == 1
    comp = response.component_blocks[0]
    assert comp.component_id == "data.parquet"
    assert comp.content == b"parquet-data"
    assert comp.media_type == "application/vnd.apache.parquet"


@pytest.mark.asyncio
async def test_retrieve_component_defaults_when_manifest_missing(monkeypatch):
    """Component retrieval falls back to octet-stream when media type unknown."""

    async def fake_ensure():
        return True

    async def fake_get_bytes(qid, comp, repo, version=None):
        return b"content"

    async def fake_fetch_fdo(pid):
        return {
            "kernel": {
                "fdo:hasComponent": [
                    {
                        "@id": "components/primary",
                        "componentId": "primary",
                    }
                ]
            }
        }

    monkeypatch.setattr(handlers.storage_lakefs, "ensure_lakefs_available", fake_ensure)
    monkeypatch.setattr(handlers.storage_lakefs, "get_component_bytes", fake_get_bytes)

    registry = StubRegistry([])
    registry.fetch_fdo_object = fake_fetch_fdo

    request = protocol.DOIPMessage(
        version=protocol.DOIP_VERSION,
        msg_type=protocol.MSG_TYPE_REQUEST,
        operation=protocol.OP_RETRIEVE,
        flags=0,
        object_id="Q123",
        metadata_blocks=[{"element": "primary"}],
    )

    response = await handlers.handle_retrieve(request, registry)

    assert response.msg_type == protocol.MSG_TYPE_RESPONSE
    assert response.operation == protocol.OP_RETRIEVE
    assert response.metadata_blocks == []

    assert len(response.component_blocks) == 1
    comp = response.component_blocks[0]
    assert comp.component_id == "primary"
    assert comp.media_type == "application/octet-stream"
    assert comp.content == b"content"


# ── Restricted objects (profile.accessRights == "restricted") ───────────────────

_COMPONENT = {"@id": "components/data.parquet", "componentId": "data.parquet", "mediaType": "application/vnd.apache.parquet"}


def _access_registry(monkeypatch, access_rights, read_token="s3cret"):
    """Registry whose manifest carries ``accessRights``; storage returns fixed bytes."""

    async def fake_ensure():
        return True

    async def fake_get_bytes(qid, comp, repo, version=None):
        return b"secret-bytes"

    monkeypatch.setattr(handlers.storage_lakefs, "ensure_lakefs_available", fake_ensure)
    monkeypatch.setattr(handlers.storage_lakefs, "get_component_bytes", fake_get_bytes)
    monkeypatch.setattr(handlers.storage_lakefs, "get_read_token", lambda: read_token)

    async def fake_fetch_fdo(pid):
        profile = {"accessRights": access_rights} if access_rights else {}
        return {"kernel": {"fdo:hasComponent": [_COMPONENT]}, "profile": profile}

    registry = StubRegistry([])
    registry.fetch_fdo_object = fake_fetch_fdo
    return registry


def _retrieve_request(metadata, op=protocol.OP_RETRIEVE):
    return protocol.DOIPMessage(
        version=protocol.DOIP_VERSION,
        msg_type=protocol.MSG_TYPE_REQUEST,
        operation=op,
        flags=0,
        object_id="Q123",
        metadata_blocks=[metadata],
    )


@pytest.mark.asyncio
async def test_restricted_component_denied_without_token(monkeypatch):
    registry = _access_registry(monkeypatch, "restricted")
    with pytest.raises(protocol.AccessDeniedError):
        await handlers.handle_retrieve(_retrieve_request({"element": "data.parquet"}), registry)


@pytest.mark.asyncio
async def test_restricted_component_denied_with_wrong_token(monkeypatch):
    registry = _access_registry(monkeypatch, "restricted")
    with pytest.raises(protocol.AccessDeniedError):
        await handlers.handle_retrieve(_retrieve_request({"element": "data.parquet", "token": "nope"}), registry)


@pytest.mark.asyncio
async def test_restricted_component_served_with_valid_token(monkeypatch):
    registry = _access_registry(monkeypatch, "restricted")
    response = await handlers.handle_retrieve(
        _retrieve_request({"element": "data.parquet", "token": "s3cret"}), registry
    )
    assert response.component_blocks[0].content == b"secret-bytes"


@pytest.mark.asyncio
async def test_restricted_old_version_is_also_protected(monkeypatch):
    registry = _access_registry(monkeypatch, "restricted")
    with pytest.raises(protocol.AccessDeniedError):
        await handlers.handle_retrieve(
            _retrieve_request({"element": "data.parquet", "version": "abc123"}), registry
        )


@pytest.mark.asyncio
async def test_restricted_rocrate_denied_without_token(monkeypatch):
    registry = _access_registry(monkeypatch, "restricted")
    with pytest.raises(protocol.AccessDeniedError):
        await handlers.handle_retrieve(_retrieve_request({"element": "rocrate"}), registry)


@pytest.mark.asyncio
async def test_restricted_is_refused_for_everyone_when_server_token_unset(monkeypatch):
    registry = _access_registry(monkeypatch, "restricted", read_token=None)
    with pytest.raises(protocol.AccessDeniedError):
        await handlers.handle_retrieve(_retrieve_request({"element": "data.parquet", "token": "anything"}), registry)


@pytest.mark.asyncio
@pytest.mark.parametrize("access_rights", [None, "public", ""])
async def test_unrestricted_component_needs_no_token(monkeypatch, access_rights):
    registry = _access_registry(monkeypatch, access_rights)
    response = await handlers.handle_retrieve(_retrieve_request({"element": "data.parquet"}), registry)
    assert response.component_blocks[0].content == b"secret-bytes"


@pytest.mark.asyncio
async def test_restricted_metadata_stays_readable_without_token(monkeypatch):
    registry = _access_registry(monkeypatch, "restricted")
    response = await handlers.handle_retrieve(_retrieve_request({}), registry)
    assert response.metadata_blocks[0]["profile"]["accessRights"] == "restricted"


@pytest.mark.asyncio
async def test_restricted_check_fails_closed_when_manifest_unreadable(monkeypatch):
    registry = _access_registry(monkeypatch, "restricted")

    async def broken_fetch(pid):
        raise RuntimeError("lakeFS down")

    registry.fetch_fdo_object = broken_fetch
    with pytest.raises(KeyError, match="Object not found"):
        await handlers.handle_retrieve(_retrieve_request({"element": "data.parquet", "token": "s3cret"}), registry)


def _signed_request(component, secret="link", exp=None, qid="Q123", sign_component=None, **extra):
    import time
    from doip_shared import signing
    exp = exp if exp is not None else int(time.time()) + 600
    sig = signing.sign(secret, qid, sign_component or component, exp)
    return _retrieve_request({"element": component, "exp": str(exp), "sig": sig, **extra})


@pytest.mark.asyncio
async def test_restricted_component_served_with_valid_signed_link(monkeypatch):
    registry = _access_registry(monkeypatch, "restricted")
    monkeypatch.setattr(handlers.storage_lakefs, "get_link_secret", lambda: "link")
    response = await handlers.handle_retrieve(_signed_request("data.parquet"), registry)
    assert response.component_blocks[0].content == b"secret-bytes"


@pytest.mark.asyncio
async def test_signed_link_for_another_component_is_denied(monkeypatch):
    registry = _access_registry(monkeypatch, "restricted")
    monkeypatch.setattr(handlers.storage_lakefs, "get_link_secret", lambda: "link")
    with pytest.raises(protocol.AccessDeniedError):
        await handlers.handle_retrieve(_signed_request("data.parquet", sign_component="other.parquet"), registry)


@pytest.mark.asyncio
async def test_expired_signed_link_is_denied(monkeypatch):
    registry = _access_registry(monkeypatch, "restricted")
    monkeypatch.setattr(handlers.storage_lakefs, "get_link_secret", lambda: "link")
    with pytest.raises(protocol.AccessDeniedError):
        await handlers.handle_retrieve(_signed_request("data.parquet", exp=1), registry)


@pytest.mark.asyncio
async def test_signed_link_is_denied_when_no_link_secret_is_configured(monkeypatch):
    registry = _access_registry(monkeypatch, "restricted")
    monkeypatch.setattr(handlers.storage_lakefs, "get_link_secret", lambda: None)
    with pytest.raises(protocol.AccessDeniedError):
        await handlers.handle_retrieve(_signed_request("data.parquet"), registry)


@pytest.mark.asyncio
async def test_signed_link_does_not_unlock_rocrate(monkeypatch):
    registry = _access_registry(monkeypatch, "restricted")
    monkeypatch.setattr(handlers.storage_lakefs, "get_link_secret", lambda: "link")
    with pytest.raises(protocol.AccessDeniedError):
        await handlers.handle_retrieve(_signed_request("rocrate"), registry)


@pytest.mark.asyncio
async def test_signed_link_does_not_unlock_invoke(monkeypatch):
    registry = _access_registry(monkeypatch, "restricted")
    monkeypatch.setattr(handlers.storage_lakefs, "get_link_secret", lambda: "link")
    import time
    from doip_shared import signing
    exp = int(time.time()) + 600
    request = _retrieve_request(
        {"workflow": "equation_extraction", "params": {}, "exp": str(exp), "sig": signing.sign("link", "Q123", "equation_extraction", exp)},
        op=protocol.OP_INVOKE,
    )
    with pytest.raises(protocol.AccessDeniedError):
        await handlers.handle_invoke(request, registry)


@pytest.mark.asyncio
async def test_restricted_invoke_denied_without_token(monkeypatch):
    registry = _access_registry(monkeypatch, "restricted")
    request = _retrieve_request({"workflow": "equation_extraction", "params": {}}, op=protocol.OP_INVOKE)
    with pytest.raises(protocol.AccessDeniedError):
        await handlers.handle_invoke(request, registry)


@pytest.mark.asyncio
async def test_handle_update_stores_component_and_commits(monkeypatch):
    """Ensure authenticated updates write one component and commit it.

    Args:
        monkeypatch: Pytest monkeypatch fixture.

    Returns:
        None
    """
    calls = {}

    async def fake_fetch_fdo(pid):
        return {"@id": pid}

    async def fake_put_component_bytes(object_id, component_id, data, repo, media_type="application/octet-stream"):
        calls["put"] = {
            "object_id": object_id,
            "component_id": component_id,
            "data": data,
            "media_type": media_type,
        }
        return "main/00/00/01/Q1/components/primary.pdf"

    async def fake_commit_changes(message, repo, metadata=None, branch=None, allow_empty=True):
        calls["commit"] = {
            "message": message,
            "metadata": metadata,
            "branch": branch,
            "allow_empty": allow_empty,
        }
        return {"branch": "main", "commit_id": "abc123", "repo": repo}

    async def fake_reset_uncommitted_object(object_path, repo, branch=None):
        calls["reset"] = {"object_path": object_path, "branch": branch}

    registry = StubRegistry([])
    registry.fetch_fdo_object = fake_fetch_fdo

    monkeypatch.setattr(handlers.storage_lakefs, "get_update_token", lambda: "secret")
    monkeypatch.setattr(handlers.storage_lakefs, "put_component_bytes", fake_put_component_bytes)
    monkeypatch.setattr(handlers.storage_lakefs, "commit_changes", fake_commit_changes)
    monkeypatch.setattr(handlers.storage_lakefs, "reset_uncommitted_object", fake_reset_uncommitted_object)

    request = protocol.DOIPMessage(
        version=protocol.DOIP_VERSION,
        msg_type=protocol.MSG_TYPE_REQUEST,
        operation=protocol.OP_UPDATE,
        flags=0,
        object_id="Q1",
        metadata_blocks=[{"operation": "update", "element": "primary.pdf", "token": "secret"}],
        component_blocks=[
            protocol.ComponentBlock(
                component_id="primary.pdf",
                content=b"pdf-data",
                media_type="application/pdf",
            )
        ],
    )

    response = await handlers.handle_update(request, registry)

    assert calls["put"]["object_id"] == "Q1"
    assert calls["put"]["component_id"] == "primary.pdf"
    assert calls["put"]["data"] == b"pdf-data"
    assert "commit" in calls
    assert "reset" not in calls
    assert response.operation == protocol.OP_UPDATE
    assert response.metadata_blocks[0]["status"] == "committed"
    assert response.metadata_blocks[0]["commitId"] == "abc123"


@pytest.mark.asyncio
async def test_handle_update_rejects_multiple_components(monkeypatch):
    """Ensure update rejects requests carrying more than one component block.

    Args:
        monkeypatch: Pytest monkeypatch fixture.

    Returns:
        None
    """
    monkeypatch.setattr(handlers.storage_lakefs, "get_update_token", lambda: "secret")
    registry = StubRegistry([])
    metadata = [{"operation": "update", "element": "primary", "token": "secret"}]
    request = protocol.DOIPMessage(
        version=protocol.DOIP_VERSION,
        msg_type=protocol.MSG_TYPE_REQUEST,
        operation=protocol.OP_UPDATE,
        flags=0,
        object_id="Q1",
        metadata_blocks=metadata,
        component_blocks=[
            protocol.ComponentBlock(component_id="primary", content=b"one"),
            protocol.ComponentBlock(component_id="secondary", content=b"two"),
        ],
    )

    with pytest.raises(protocol.ProtocolError):
        await handlers.handle_update(request, registry)


@pytest.mark.asyncio
async def test_handle_update_rejects_mismatched_component_id(monkeypatch):
    """Ensure update rejects mismatched metadata and component identifiers.

    Args:
        monkeypatch: Pytest monkeypatch fixture.

    Returns:
        None
    """
    async def fake_fetch_fdo(pid):
        return {"@id": pid}

    registry = StubRegistry([])
    registry.fetch_fdo_object = fake_fetch_fdo
    monkeypatch.setattr(handlers.storage_lakefs, "get_update_token", lambda: "secret")

    request = protocol.DOIPMessage(
        version=protocol.DOIP_VERSION,
        msg_type=protocol.MSG_TYPE_REQUEST,
        operation=protocol.OP_UPDATE,
        flags=0,
        object_id="Q1",
        metadata_blocks=[{"operation": "update", "element": "primary", "token": "secret"}],
        component_blocks=[protocol.ComponentBlock(component_id="secondary", content=b"data")],
    )

    with pytest.raises(protocol.ProtocolError):
        await handlers.handle_update(request, registry)


@pytest.mark.asyncio
async def test_handle_update_resets_uncommitted_object_on_commit_failure(monkeypatch):
    """Ensure update resets staged lakeFS changes when commit creation fails.

    Args:
        monkeypatch: Pytest monkeypatch fixture.

    Returns:
        None
    """
    calls = {}

    async def fake_fetch_fdo(pid):
        return {"@id": pid}

    async def fake_put_component_bytes(object_id, component_id, data, repo, media_type="application/octet-stream"):
        calls["put"] = True
        return "main/00/00/01/Q1/components/primary"

    async def fake_commit_changes(message, repo, metadata=None, branch=None, allow_empty=True):
        raise RuntimeError("commit failed")

    async def fake_reset_uncommitted_object(object_path, repo, branch=None):
        calls["reset"] = {"object_path": object_path, "branch": branch}

    registry = StubRegistry([])
    registry.fetch_fdo_object = fake_fetch_fdo

    monkeypatch.setattr(handlers.storage_lakefs, "get_update_token", lambda: "secret")
    monkeypatch.setattr(handlers.storage_lakefs, "put_component_bytes", fake_put_component_bytes)
    monkeypatch.setattr(handlers.storage_lakefs, "commit_changes", fake_commit_changes)
    monkeypatch.setattr(handlers.storage_lakefs, "reset_uncommitted_object", fake_reset_uncommitted_object)

    request = protocol.DOIPMessage(
        version=protocol.DOIP_VERSION,
        msg_type=protocol.MSG_TYPE_REQUEST,
        operation=protocol.OP_UPDATE,
        flags=0,
        object_id="Q1",
        metadata_blocks=[{"operation": "update", "element": "primary", "token": "secret"}],
        component_blocks=[protocol.ComponentBlock(component_id="primary", content=b"data")],
    )

    with pytest.raises(RuntimeError):
        await handlers.handle_update(request, registry)

    assert calls["put"] is True
    assert calls["reset"]["object_path"] == "00/00/01/Q1/components/primary"


@pytest.mark.asyncio
async def test_handle_update_rejects_missing_token_before_fetch(monkeypatch):
    """Ensure update authorization happens before object lookup and storage writes.

    Args:
        monkeypatch: Pytest monkeypatch fixture.

    Returns:
        None
    """
    monkeypatch.setattr(handlers.storage_lakefs, "get_update_token", lambda: "secret")

    registry = StubRegistry([])

    async def fake_fetch_fdo(pid):
        raise AssertionError("fetch_fdo_object should not be called without auth")

    async def fake_put_component_bytes(*args, **kwargs):
        raise AssertionError("put_component_bytes should not be called without auth")

    async def fake_commit_changes(*args, **kwargs):
        raise AssertionError("commit_changes should not be called without auth")

    registry.fetch_fdo_object = fake_fetch_fdo
    monkeypatch.setattr(handlers.storage_lakefs, "put_component_bytes", fake_put_component_bytes)
    monkeypatch.setattr(handlers.storage_lakefs, "commit_changes", fake_commit_changes)

    request = protocol.DOIPMessage(
        version=protocol.DOIP_VERSION,
        msg_type=protocol.MSG_TYPE_REQUEST,
        operation=protocol.OP_UPDATE,
        flags=0,
        object_id="Q1",
        metadata_blocks=[{"operation": "update", "element": "primary"}],
        component_blocks=[protocol.ComponentBlock(component_id="primary", content=b"data")],
    )

    with pytest.raises(protocol.ProtocolError, match="update authorization failed"):
        await handlers.handle_update(request, registry)


@pytest.mark.asyncio
async def test_handle_update_rejects_invalid_token_before_storage(monkeypatch):
    """Ensure update rejects incorrect shared secrets before any side effects.

    Args:
        monkeypatch: Pytest monkeypatch fixture.

    Returns:
        None
    """
    monkeypatch.setattr(handlers.storage_lakefs, "get_update_token", lambda: "secret")

    registry = StubRegistry([])

    async def fake_fetch_fdo(pid):
        raise AssertionError("fetch_fdo_object should not be called with invalid auth")

    async def fake_put_component_bytes(*args, **kwargs):
        raise AssertionError("put_component_bytes should not be called with invalid auth")

    async def fake_commit_changes(*args, **kwargs):
        raise AssertionError("commit_changes should not be called with invalid auth")

    registry.fetch_fdo_object = fake_fetch_fdo
    monkeypatch.setattr(handlers.storage_lakefs, "put_component_bytes", fake_put_component_bytes)
    monkeypatch.setattr(handlers.storage_lakefs, "commit_changes", fake_commit_changes)

    request = protocol.DOIPMessage(
        version=protocol.DOIP_VERSION,
        msg_type=protocol.MSG_TYPE_REQUEST,
        operation=protocol.OP_UPDATE,
        flags=0,
        object_id="Q1",
        metadata_blocks=[{"operation": "update", "element": "primary", "token": "wrong"}],
        component_blocks=[protocol.ComponentBlock(component_id="primary", content=b"data")],
    )

    with pytest.raises(protocol.ProtocolError, match="update authorization failed"):
        await handlers.handle_update(request, registry)


@pytest.mark.asyncio
async def test_handle_update_rejects_when_server_token_is_unset(monkeypatch):
    """Ensure update rejects requests when the server lacks a configured token.

    Args:
        monkeypatch: Pytest monkeypatch fixture.

    Returns:
        None
    """
    monkeypatch.setattr(handlers.storage_lakefs, "get_update_token", lambda: None)

    registry = StubRegistry([])

    async def fake_fetch_fdo(pid):
        raise AssertionError("fetch_fdo_object should not run when auth is unconfigured")

    registry.fetch_fdo_object = fake_fetch_fdo

    request = protocol.DOIPMessage(
        version=protocol.DOIP_VERSION,
        msg_type=protocol.MSG_TYPE_REQUEST,
        operation=protocol.OP_UPDATE,
        flags=0,
        object_id="Q1",
        metadata_blocks=[{"operation": "update", "element": "primary", "token": "secret"}],
        component_blocks=[protocol.ComponentBlock(component_id="primary", content=b"data")],
    )

    with pytest.raises(protocol.ProtocolError, match="update authorization is not configured"):
        await handlers.handle_update(request, registry)


@pytest.mark.asyncio
async def test_handle_invoke_returns_workflow_results(monkeypatch):
    """Ensure invoke handler returns workflow metadata and derived components.

    Args:
        monkeypatch: Pytest monkeypatch fixture.

    Returns:
        None
    """
    registry = StubRegistry([])
    workflow_result = {
        "workflow": "equation_extraction",
        "sourceObject": "Q123",
        "derivedComponents": [
            {
                "componentId": "doip:bitstream/Q123/equations-json",
                "mediaType": "application/json",
                "size": 10,
            }
        ],
        "createdItems": ["Q999"],
    }

    async def fake_workflow(qid, params):
        """Return canned workflow results for invoke handler tests.

        Args:
            qid: Requested object identifier.
            params: Workflow parameters.

        Returns:
            dict: Stubbed workflow result.
        """
        return workflow_result

    monkeypatch.setitem(handlers.workflows.WORKFLOWS, "equation_extraction", fake_workflow)
    async def fake_get_component_bytes(object_id, component_id="primary", repo=None):
        """Return stubbed workflow-derived component bytes."""
        return b"{}"

    monkeypatch.setattr(handlers.storage_lakefs, "get_component_bytes", fake_get_component_bytes)

    request = protocol.DOIPMessage(
        version=protocol.DOIP_VERSION,
        msg_type=protocol.MSG_TYPE_REQUEST,
        operation=protocol.OP_INVOKE,
        flags=0,
        object_id="Q123",
        metadata_blocks=[{"workflow": "equation_extraction", "params": {}}],
    )

    response = await handlers.handle_invoke(request, registry)
    assert response.msg_type == protocol.MSG_TYPE_RESPONSE
    assert response.operation == protocol.OP_INVOKE
    assert response.workflow_blocks[0]["workflow"] == "equation_extraction"
    assert len(response.component_blocks) == 1
    comp = response.component_blocks[0]
    assert comp.component_id == "doip:bitstream/Q123/equations-json"
    assert comp.media_type == "application/json"
    assert comp.content == b"{}"


@pytest.mark.asyncio
async def test_handle_retrieve_uses_registry_and_storage(monkeypatch):
    """Retrieve on base PID returns metadata only; no storage access."""

    class StubRegistry:
        def __init__(self):
            self.fdo_call_count = 0

        async def fetch_fdo_object(self, pid):
            self.fdo_call_count += 1
            return {"@id": f"https://fdo.portal/fdo/{pid}"}

    registry = StubRegistry()

    # verify storage backend is NOT called for metadata PIDs
    async def fake_get_bytes(qid, comp, repo, version=None):
        assert False, "Should not fetch bitstream bytes for non-bitstream PID"

    async def fake_ensure():
        return True

    monkeypatch.setattr(handlers.storage_lakefs, "ensure_lakefs_available", fake_ensure)
    monkeypatch.setattr(handlers.storage_lakefs, "get_component_bytes", fake_get_bytes)

    request = protocol.DOIPMessage(
        version=protocol.DOIP_VERSION,
        msg_type=protocol.MSG_TYPE_REQUEST,
        operation=protocol.OP_RETRIEVE,
        flags=0,
        object_id="Q123",
        metadata_blocks=[],
    )

    response = await handlers.handle_retrieve(request, registry)

    assert response.msg_type == protocol.MSG_TYPE_RESPONSE
    assert response.operation == protocol.OP_RETRIEVE
    assert len(response.metadata_blocks) == 1
    assert response.component_blocks == []
    assert registry.fdo_call_count == 1



@pytest.mark.asyncio
async def test_retrieve_versions_returns_commit_history(monkeypatch):
    """Versions element returns a metadata block containing the commit list."""
    fake_versions = [
        {"commit_id": "abc123", "timestamp": 1700000000, "message": "initial", "committer": "alice"},
        {"commit_id": "def456", "timestamp": 1699999000, "message": "upload", "committer": "bob"},
    ]

    async def fake_list_versions(qid, repo, limit=None, include_sizes=False):
        return fake_versions

    monkeypatch.setattr(handlers.storage_lakefs, "list_versions_for_object", fake_list_versions)
    registry = StubRegistry([])

    request = protocol.DOIPMessage(
        version=protocol.DOIP_VERSION,
        msg_type=protocol.MSG_TYPE_REQUEST,
        operation=protocol.OP_RETRIEVE,
        flags=0,
        object_id="Q123",
        metadata_blocks=[{"element": "versions"}],
    )

    response = await handlers.handle_retrieve(request, registry)

    assert response.msg_type == protocol.MSG_TYPE_RESPONSE
    assert response.operation == protocol.OP_RETRIEVE
    assert response.component_blocks == []
    assert len(response.metadata_blocks) == 1
    meta = response.metadata_blocks[0]
    assert meta["element"] == "versions"
    assert meta["objectId"] == "Q123"
    assert meta["versions"] == fake_versions


@pytest.mark.asyncio
async def test_retrieve_versions_raises_when_object_not_found(monkeypatch):
    """Versions element propagates KeyError when the object is absent from all repos."""

    async def fake_list_versions(qid, repo, limit=None, include_sizes=False):
        raise AssertionError("list_versions_for_object should not be called for unknown objects")

    monkeypatch.setattr(handlers.storage_lakefs, "list_versions_for_object", fake_list_versions)
    registry = StubRegistry([])

    async def failing_get_repo(pid):
        raise KeyError(f"Not found: {pid}")

    registry.get_repo = failing_get_repo

    request = protocol.DOIPMessage(
        version=protocol.DOIP_VERSION,
        msg_type=protocol.MSG_TYPE_REQUEST,
        operation=protocol.OP_RETRIEVE,
        flags=0,
        object_id="Q999",
        metadata_blocks=[{"element": "versions"}],
    )

    with pytest.raises(KeyError, match="Q999"):
        await handlers.handle_retrieve(request, registry)


@pytest.mark.asyncio
async def test_retrieve_versions_returns_empty_list_when_no_commits(monkeypatch):
    """Versions element returns an empty list when no commits touch the object."""

    async def fake_list_versions(qid, repo, limit=None, include_sizes=False):
        return []

    monkeypatch.setattr(handlers.storage_lakefs, "list_versions_for_object", fake_list_versions)
    registry = StubRegistry([])

    request = protocol.DOIPMessage(
        version=protocol.DOIP_VERSION,
        msg_type=protocol.MSG_TYPE_REQUEST,
        operation=protocol.OP_RETRIEVE,
        flags=0,
        object_id="Q123",
        metadata_blocks=[{"element": "versions"}],
    )

    response = await handlers.handle_retrieve(request, registry)

    meta = response.metadata_blocks[0]
    assert meta["element"] == "versions"
    assert meta["objectId"] == "Q123"
    assert meta["versions"] == []


def _load_config_or_skip() -> dict:
    """Load config.yaml from repo root or skip if unavailable/invalid."""
    cfg_path = Path(__file__).resolve().parents[2] / "config.yaml"
    if not cfg_path.exists():
        pytest.skip("config.yaml not present; skipping lakeFS integration test")
    with cfg_path.open("r", encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh) or {}
    if not isinstance(cfg, dict):
        pytest.skip("config.yaml does not contain a mapping")
    return cfg


def test_no_workflows_are_registered():
    """The EPISERVE server offers no invoke workflows (the MaRDI one was removed)."""
    assert handlers.workflows.WORKFLOWS == {}


@pytest.mark.asyncio
async def test_invoke_unknown_workflow_is_refused_without_touching_storage(monkeypatch):
    """An unknown workflow, e.g. the removed equation_extraction, reads and writes nothing."""
    registry = _access_registry(monkeypatch, "public")

    async def forbidden(*args, **kwargs):
        raise AssertionError("storage must not be touched")

    monkeypatch.setattr(handlers.storage_lakefs, "get_component_bytes", forbidden)
    monkeypatch.setattr(handlers.storage_lakefs, "put_component_bytes", forbidden)
    request = _retrieve_request({"workflow": "equation_extraction", "params": {"componentId": "x"}}, op=protocol.OP_INVOKE)
    with pytest.raises(protocol.ProtocolError, match="Unsupported workflow equation_extraction"):
        await handlers.handle_invoke(request, registry)
