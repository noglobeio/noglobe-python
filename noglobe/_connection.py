"""Signs requests and sends them: what both classes have in common. How it
behaves is described in clients/DESIGN.md in the noglobe repository."""
from __future__ import annotations

import hashlib
import hmac
import http.client
import io
import json
import os
import random
import re
import ssl
import time
import urllib.parse
import xml.etree.ElementTree as ElementTree
from datetime import datetime, timezone
from typing import Any, Iterator, Mapping, Optional, Union

CONNECT_TIMEOUT = 10  # seconds
IDLE_TIMEOUT = 60  # seconds without any data, never a limit for a whole transfer
ATTEMPTS = 3
PIECE = 64 * 1024

FilePath = Union[str, "os.PathLike[str]"]


class NoglobeError(Exception):
    """The server refused a request.

    ``code`` is stable, such as ``NoSuchKey`` or ``AccessDenied``. ``request_id``
    finds the request in the log of the server.
    """

    def __init__(self, status: int, code: str, message: str, request_id: str = ""):
        super().__init__(status, code, message, request_id)
        self.status = status
        self.code = code
        self.message = message
        self.request_id = request_id

    def __str__(self) -> str:
        return f"{self.message} ({self.code}, HTTP {self.status})"


def encode(text: str, safe: str = "") -> str:
    """Percent-encode everything but ``A-Z a-z 0-9 - . _ ~``."""
    return urllib.parse.quote(text, safe=safe)


def query_text(query: Mapping[str, Any]) -> str:
    pairs = sorted((encode(name), encode(str(value))) for name, value in query.items())
    return "&".join(f"{name}={value}" for name, value in pairs)


def now() -> datetime:
    return datetime.now(timezone.utc)


class Address:
    """The scheme, host and port of a server."""

    def __init__(self, url: str, name: str = "endpoint"):
        problem = f"{name} must be like https://files.example.com"
        if not isinstance(url, str):
            raise TypeError(problem)
        try:
            parts = urllib.parse.urlsplit(url)
            port = parts.port
            host = (parts.hostname or "").encode("idna").decode()
        except ValueError:
            raise ValueError(problem) from None
        if (
            parts.scheme not in ("http", "https")
            or not re.fullmatch(r"[a-z0-9._-]+|[0-9a-f:.]*:[0-9a-f:.]*", host)
            or "@" in parts.netloc
            or parts.path not in ("", "/")
            or parts.query
            or parts.fragment
        ):
            raise ValueError(problem)
        self.secure = parts.scheme == "https"
        self.host = host
        self.port = port or (443 if self.secure else 80)
        # As in the Host header: with the port unless it is the usual one.
        self.netloc = f"[{host}]" if ":" in host else host
        if self.port != (443 if self.secure else 80):
            self.netloc += f":{self.port}"
        self.origin = f"{parts.scheme}://{self.netloc}"


class Body:
    """What a request sends: text, bytes or a binary stream.

    A stream that can seek is read twice, for the digest and to send it, and can
    be sent again. Any other stream needs its ``size`` and is sent once.
    """

    def __init__(self, data: Any = b"", size: Optional[int] = None):
        if isinstance(data, str):
            data = data.encode()
        if isinstance(data, (bytes, bytearray, memoryview)):
            data = io.BytesIO(data)
        if isinstance(data, io.TextIOBase) or not hasattr(data, "read"):
            raise TypeError("data must be text, bytes or a file opened in binary mode")
        self._stream = data
        try:
            self._start = data.tell()
            data.seek(0, io.SEEK_END)
            self.size = max(data.tell() - self._start, 0)
            self.repeatable = True
        except (AttributeError, OSError):
            if not isinstance(size, int) or size < 0:
                raise ValueError("a stream that cannot seek needs its size") from None
            self.size = size
            self.repeatable = False
        if size is not None and size != self.size:
            raise ValueError(f"size is {size}, but the data has {self.size} bytes")

    def digest(self) -> str:
        if not self.repeatable:
            return "UNSIGNED-PAYLOAD"
        digest = hashlib.sha256()
        for piece in self.pieces():
            digest.update(piece)
        return digest.hexdigest()

    def pieces(self) -> Iterator[bytes]:
        """All of it, or an error before the last piece if the size is wrong."""
        if self.repeatable:
            self._stream.seek(self._start)
        left = self.size
        while left:
            piece = self._stream.read(min(left, PIECE))
            if not piece:
                raise ValueError("the stream is shorter than its size")
            left -= len(piece)
            if not left and self._stream.read(1):
                raise ValueError("the stream is longer than its size")
            yield piece


class Answer(io.RawIOBase):
    """An answer of the server as a stream that fails if the end is missing."""

    def __init__(self, connection: http.client.HTTPConnection, response: http.client.HTTPResponse):
        super().__init__()
        self.status = response.status
        self.reason = response.reason
        self.headers = response.headers
        self.content = b""
        self._connection = connection
        self._response = response
        self._left = response.length  # None if the server did not say it

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: Any) -> int:
        try:
            count = self._response.readinto(buffer)
        except http.client.HTTPException as e:
            raise ConnectionError("the answer is not complete") from e
        if self._left is not None:
            self._left -= count
        # http.client itself only notices a missing end of chunked answers.
        if not count and len(buffer) and self._left != 0 and not self._response.chunked:
            raise ConnectionError("the answer is not complete")
        return count

    def close(self) -> None:
        if not self.closed:
            self._response.close()
            self._connection.close()
        super().close()


class Connection:
    """Holds an address and an access key. Every request has a socket of its own,
    so nothing is shared between threads and nothing has to be closed."""

    def __init__(self, endpoint: str, access_key: str, secret_key: str, region: str, ca_file: Optional[FilePath]):
        for name, value in (("access_key", access_key), ("secret_key", secret_key)):
            if not isinstance(value, str) or not value:
                raise ValueError(f"{name} is missing")
        self.address = Address(endpoint)
        self._access_key = access_key
        self._secret_key = secret_key
        self._region = region
        self._tls = ssl.create_default_context() if self.address.secure else None
        if self._tls and ca_file is not None:
            self._tls.load_verify_locations(cafile=ca_file)  # besides those of the system

    def __repr__(self) -> str:
        return f"endpoint={self.address.origin!r}, region={self._region!r}"

    # ---- signing: AWS Signature Version 4

    def _scope(self, date: str) -> str:
        return f"{date[:8]}/{self._region}/s3/aws4_request"

    def _signature(self, date: str, canonical_request: str) -> str:
        scope = self._scope(date)
        key = f"AWS4{self._secret_key}".encode()
        for part in scope.split("/"):
            key = hmac.digest(key, part.encode(), "sha256")
        digest = hashlib.sha256(canonical_request.encode()).hexdigest()
        text = f"AWS4-HMAC-SHA256\n{date}\n{scope}\n{digest}"
        return hmac.digest(key, text.encode(), "sha256").hex()

    def _signed_headers(self, method: str, path: str, query: str, headers: Mapping[str, str], digest: str) -> dict[str, str]:
        date = now().strftime("%Y%m%dT%H%M%SZ")
        headers = {**headers, "host": self.address.netloc, "x-amz-content-sha256": digest, "x-amz-date": date}
        names = sorted(n for n in headers if n in ("host", "content-type") or n.startswith(("x-amz-", "x-noglobe-")))
        lines = "".join(f"{n}:{' '.join(headers[n].split())}\n" for n in names)
        signed = ";".join(names)
        signature = self._signature(date, f"{method}\n{path}\n{query}\n{lines}\n{signed}\n{digest}")
        headers["authorization"] = (
            f"AWS4-HMAC-SHA256 Credential={self._access_key}/{self._scope(date)}, "
            f"SignedHeaders={signed}, Signature={signature}"
        )
        return headers

    def link(self, address: Address, method: str, path: str, seconds: int, query: Mapping[str, str]) -> str:
        """An address with the signature in it, made without asking the server."""
        date = now().strftime("%Y%m%dT%H%M%SZ")
        text = query_text({
            **query,
            "X-Amz-Algorithm": "AWS4-HMAC-SHA256",
            "X-Amz-Credential": f"{self._access_key}/{self._scope(date)}",
            "X-Amz-Date": date,
            "X-Amz-Expires": seconds,
            "X-Amz-SignedHeaders": "host",
        })
        signature = self._signature(date, f"{method}\n{path}\n{text}\nhost:{address.netloc}\n\nhost\nUNSIGNED-PAYLOAD")
        return f"{address.origin}{path}?{text}&X-Amz-Signature={signature}"

    # ---- sending

    def send(
        self,
        method: str,
        path: str,
        *,
        query: Optional[Mapping[str, Any]] = None,
        headers: Optional[Mapping[str, str]] = None,
        body: Optional[Body] = None,
        repeat: bool = True,
        stream: bool = False,
    ) -> Answer:
        """Send a request, again if that is harmless and may help.

        ``path`` is percent-encoded. The answer is a success; its ``content`` is
        read already, except with ``stream``: then the caller reads and closes it.
        """
        body = body or Body()
        digest = body.digest()
        text = query_text(query or {})
        for attempt in range(ATTEMPTS):
            last = not (repeat and body.repeatable) or attempt == ATTEMPTS - 1
            signed = self._signed_headers(method, path, text, headers or {}, digest)
            try:
                answer = self._attempt(method, f"{path}?{text}" if text else path, signed, body)
                ok = 200 <= answer.status < 300
                if not (ok and stream):
                    with answer:
                        answer.content = answer.readall()
                if ok:
                    return answer
                if last or answer.status not in (500, 502, 503, 504):
                    raise _failure(answer)
            except OSError:
                if last:
                    raise
            time.sleep(0.2 * 3**attempt * random.uniform(0.5, 1.5))
        raise AssertionError("unreachable")

    def _attempt(self, method: str, target: str, headers: Mapping[str, str], body: Body) -> Answer:
        host, port = self.address.host, self.address.port
        connection: http.client.HTTPConnection
        if self._tls:
            connection = http.client.HTTPSConnection(host, port, timeout=CONNECT_TIMEOUT, context=self._tls)
        else:
            connection = http.client.HTTPConnection(host, port, timeout=CONNECT_TIMEOUT)
        try:
            connection.connect()
            connection.sock.settimeout(IDLE_TIMEOUT)
            # http.client sends the target as it is, and follows no redirects.
            connection.putrequest(method, target, skip_host=True)
            for name, value in headers.items():
                connection.putheader(name, value)
            if body.size or method not in ("GET", "HEAD", "DELETE"):
                connection.putheader("content-length", str(body.size))
            connection.putheader("connection", "close")
            connection.endheaders()
            return Answer(connection, _exchange(connection, body))
        except http.client.HTTPException as e:
            connection.close()
            raise ConnectionError(f"no usable answer from {self.address.origin}: {e}") from e
        except BaseException:
            connection.close()
            raise


def _exchange(connection: http.client.HTTPConnection, body: Body) -> http.client.HTTPResponse:
    for piece in body.pieces():
        try:
            connection.send(piece)
        except (ConnectionError, ssl.SSLError):
            # A server that refuses a request may answer before it has read all.
            response = connection.getresponse()
            if response.status < 300:
                raise
            return response
    return connection.getresponse()


def _failure(answer: Answer) -> NoglobeError:
    """The S3 API explains errors in XML, the management API in JSON, and an
    answer to HEAD not at all."""
    code = {403: "AccessDenied", 404: "NotFound", 412: "PreconditionFailed"}.get(answer.status)
    message = None
    try:
        if answer.content.lstrip().startswith(b"{"):
            explained = json.loads(answer.content)
            code, message = explained.get("error") or code, explained.get("message")
        elif answer.content:
            root = ElementTree.fromstring(answer.content)
            code, message = root.findtext("{*}Code") or code, root.findtext("{*}Message")
    except (ValueError, ElementTree.ParseError):
        pass  # not from noglobe but from something before it
    return NoglobeError(
        answer.status,
        code or "Unknown",
        message or answer.reason or f"status {answer.status}",
        answer.headers.get("x-amz-request-id", ""),
    )
