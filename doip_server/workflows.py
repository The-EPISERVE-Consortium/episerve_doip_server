"""Workflows that the DOIP ``invoke`` operation can run.

``WORKFLOWS`` maps a workflow name to an async function ``(qid, params) -> dict``. The
result dict may list ``derivedComponents`` (``componentId``, ``mediaType``, ``size``),
which ``invoke`` returns as component blocks.

The EPISERVE server registers no workflows, so every ``invoke`` is refused. The former
``equation_extraction`` workflow (from the MaRDI project) was removed: anyone who could
reach the server could run it, and it was meant to write to lakeFS and to a MediaWiki.
A workflow added here that changes data must check the update token itself.
"""

from __future__ import annotations

from typing import Awaitable, Callable, Dict

Workflow = Callable[[str, Dict], Awaitable[Dict]]

WORKFLOWS: Dict[str, Workflow] = {}
