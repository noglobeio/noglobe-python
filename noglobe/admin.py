"""Buckets, users, access keys, policies and the cluster."""
from __future__ import annotations

import json
import re
from typing import Any, Mapping, Optional

from ._connection import Body, Connection, FilePath, encode
from .calls import _UNSET, Calls


class NoglobeAdmin(Calls):
    """Administers a noglobe server.

    Names in the path come first, everything else by keyword. Users, keys,
    policies and the cluster need an access key with a policy of its own that
    allows the ``iam:`` or ``admin:`` actions. One object can be used by many
    threads. ``ca_file`` is a PEM file with the certificate of a private
    authority, trusted besides those of the system.
    """

    def __init__(
        self,
        endpoint: str,
        access_key: str,
        secret_key: str,
        *,
        region: str = "us-east-1",
        ca_file: Optional[FilePath] = None,
    ):
        self._connection = Connection(endpoint, access_key, secret_key, region, ca_file)

    def __repr__(self) -> str:
        return f"NoglobeAdmin({self._connection!r})"

    def request(self, method: str, path: str, *, query: Optional[Mapping[str, Any]] = None, body: Any = None) -> Any:
        """Any call of the management API, for which there is no method here.

        ``path`` is like ``/buckets``, with names in it percent-encoded.
        """
        if not re.fullmatch(r"(/[A-Za-z0-9._~%-]+)+", path):
            raise ValueError("path must be like /buckets/photos, percent-encoded and without a query")
        given = {name: value for name, value in (query or {}).items() if value is not None}
        answer = self._connection.send(
            method,
            f"/_noglobe/v1{path}",
            query={name: str(value).lower() if isinstance(value, bool) else value for name, value in given.items()},
            headers={} if body is None else {"content-type": "application/json"},
            body=None if body is None else Body(json.dumps(body)),
            repeat=method == "GET",
        )
        return json.loads(answer.content) if answer.content else None

    def _call(self, method: str, path: Any, query: Any = None, body: Any = None) -> Any:
        """What the generated methods use: ``path`` is a template and its names."""
        template, *names = path
        for name in names:
            if not isinstance(name, str) or name in ("", ".", ".."):
                raise ValueError(f"{name!r} is not a name for {template}")
        rest = iter(names)
        return self.request(
            method,
            re.sub(r"\{\w+\}", lambda _: encode(next(rest)), template),
            query=_given(query),
            body=_given(body),
        )


def _given(arguments: Optional[Mapping[str, Any]]) -> Optional[dict[str, Any]]:
    if arguments is None:
        return None
    return {name: value for name, value in arguments.items() if value is not _UNSET}
