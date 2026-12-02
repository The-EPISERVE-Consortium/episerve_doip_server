"""CLI --output: a file, or a folder that keeps the component's file name."""

import json
import os

from client_cli import main as cli
from doip_client.client import StrictDOIPClient
from doip_client.messages import ComponentBlock, DoipResponse
from doip_client.protocol import Header

ARGS = ["--no-tls", "--no-cli-update-check", "--action", "retrieve", "--object-id", "Q1",
        "--component", "output/predictions.tsv"]


def _serve(monkeypatch, component_id="output/predictions.tsv"):
    resp = DoipResponse(
        header=Header(2, 1, 0, 0, 0, 0),
        metadata_blocks=[{"element": component_id}],
        component_blocks=[ComponentBlock(component_id=component_id, content=b"a\tb\n", media_type="text/tab-separated-values")],
        workflow_blocks=[],
    )
    monkeypatch.setattr(StrictDOIPClient, "retrieve", lambda self, oid, *a, **k: resp)


def test_output_file(monkeypatch, tmp_path):
    _serve(monkeypatch)
    out = tmp_path / "x.tsv"
    assert cli.main(ARGS + ["--output", str(out)]) == 0
    assert out.read_bytes() == b"a\tb\n"


def test_output_existing_folder_keeps_the_file_name(monkeypatch, tmp_path):
    _serve(monkeypatch)
    assert cli.main(ARGS + ["--output", str(tmp_path)]) == 0
    assert (tmp_path / "predictions.tsv").read_bytes() == b"a\tb\n"


def test_output_dot_is_the_current_folder(monkeypatch, tmp_path):
    _serve(monkeypatch)
    monkeypatch.chdir(tmp_path)
    assert cli.main(ARGS + ["--output", "."]) == 0
    assert (tmp_path / "predictions.tsv").exists()


def test_json_mode_reports_the_file_in_the_folder(monkeypatch, tmp_path, capsys):
    _serve(monkeypatch)
    assert cli.main(ARGS + ["--force-json-output", "--output", str(tmp_path) + os.sep]) == 0
    env = json.loads(capsys.readouterr().out)
    assert env["ok"] is True
    assert env["result"]["saved_to"] == str(tmp_path / "predictions.tsv")


def test_folder_name_cannot_escape_the_folder(tmp_path):
    for cid in ("../../etc/passwd", "..", "a/..", "dir/", ""):
        target = cli._output_path(str(tmp_path) + os.sep, cid)
        assert os.path.dirname(os.path.abspath(target)) == str(tmp_path), cid
