"""Files and links, for applications."""
from __future__ import annotations

import io
import os
import re
import shutil
import uuid
import xml.etree.ElementTree as ElementTree
from dataclasses import dataclass
import base64
import hmac
import json
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import BinaryIO, Iterator, Mapping, Optional, Union, cast
from urllib.parse import unquote_plus

from ._connection import Address, Body, Connection, FilePath, NoglobeError, encode

DAY = 86_400
CONTENT_TYPES = {
    "pdf": "application/pdf",
    "txt": "text/plain; charset=utf-8",
    "csv": "text/csv; charset=utf-8",
    "html": "text/html; charset=utf-8",
    "json": "application/json",
    "xml": "application/xml",
    "zip": "application/zip",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "gif": "image/gif",
    "webp": "image/webp",
    "svg": "image/svg+xml",
    "mp4": "video/mp4",
    "mp3": "audio/mpeg",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}

Data = Union[str, bytes, bytearray, memoryview, BinaryIO]
Duration = Union[timedelta, int, float]


@dataclass(frozen=True)
class UploadResult:
    etag: str
    version_id: Optional[str]
    expires_at: Optional[datetime]


@dataclass(frozen=True)
class ObjectInfo:
    size: int
    content_type: Optional[str]
    etag: str
    last_modified: datetime
    version_id: Optional[str]
    expires_at: Optional[datetime]
    metadata: dict[str, str]


@dataclass(frozen=True)
class ObjectEntry:
    key: str
    size: int
    etag: str
    last_modified: datetime


class NoglobeClient:
    """Stores files and makes links to them.

    It signs each request with an access key, so there is nothing to open or
    close. One object can be used by many threads.

    ``public_endpoint`` is the address in links, if people reach the server
    under another one than this application. ``ca_file`` is a PEM file with the
    certificate of a private authority, trusted besides those of the system.
    """

    def __init__(
        self,
        endpoint: str,
        access_key: str,
        secret_key: str,
        *,
        region: str = "us-east-1",
        public_endpoint: Optional[str] = None,
        ca_file: Optional[FilePath] = None,
    ):
        self._connection = Connection(endpoint, access_key, secret_key, region, ca_file)
        self._public = Address(public_endpoint, "public_endpoint") if public_endpoint else self._connection.address

    def __repr__(self) -> str:
        return f"NoglobeClient({self._connection!r})"

    def upload(
        self,
        bucket: str,
        key: str,
        data: Data,
        *,
        content_type: Optional[str] = None,
        metadata: Optional[Mapping[str, str]] = None,
        expires_in: Optional[Duration] = None,
        overwrite: bool = True,
        size: Optional[int] = None,
    ) -> UploadResult:
        """Store text, bytes or a file opened in binary mode.

        ``content_type``: without it, the ending of the key decides.
        ``expires_in``: a ``timedelta`` or seconds, 60 seconds to 3650 days; then
        the server deletes the file.
        ``overwrite=False``: fail with the code ``PreconditionFailed`` if the key
        exists.
        ``size``: the exact length, needed only for a stream that cannot seek.
        """
        path = _object_path(bucket, key)
        headers = {"content-type": _content_type(key) if content_type is None else content_type}
        if not re.fullmatch(r"[!-~]([ -~]*[!-~])?", headers["content-type"]):
            raise ValueError("content_type is not plain ASCII text")
        for name, value in (metadata or {}).items():
            if not re.fullmatch(r"[A-Za-z0-9-]+", name):
                raise ValueError(f"metadata: {name!r} is not a name of letters, digits and -")
            if not isinstance(value, str) or not re.fullmatch(r"([!-~]([ -~]*[!-~])?)?", value):
                raise ValueError(f"metadata: the value of {name!r} is not plain ASCII text")
            headers[f"x-amz-meta-{name.lower()}"] = value
        if expires_in is not None:
            headers["x-noglobe-expires-in"] = str(_seconds(expires_in, 60, 3650 * DAY))
        if not overwrite:
            headers["if-none-match"] = "*"
        answer = self._connection.send("PUT", path, headers=headers, body=Body(data, size), repeat=overwrite)
        return UploadResult(
            etag=answer.headers["etag"],
            version_id=answer.headers["x-amz-version-id"],
            expires_at=_from_unix(answer.headers["x-noglobe-expires-at"]),
        )

    def upload_file(
        self,
        bucket: str,
        key: str,
        path: FilePath,
        *,
        content_type: Optional[str] = None,
        metadata: Optional[Mapping[str, str]] = None,
        expires_in: Optional[Duration] = None,
        overwrite: bool = True,
    ) -> UploadResult:
        """Store a file from the disk; the options are those of :meth:`upload`."""
        with open(path, "rb") as file:
            return self.upload(
                bucket,
                key,
                file,
                content_type=content_type,
                metadata=metadata,
                expires_in=expires_in,
                overwrite=overwrite,
            )

    def download(self, bucket: str, key: str) -> BinaryIO:
        """The content as a binary stream; use it with ``with``.

        Reading raises ``ConnectionError`` if the connection ends too early.
        """
        answer = self._connection.send("GET", _object_path(bucket, key), stream=True)
        return cast(BinaryIO, io.BufferedReader(answer, 64 * 1024))

    def download_file(self, bucket: str, key: str, path: FilePath) -> None:
        """Save the content in a file, which appears only when it is complete."""
        target = Path(path)
        part = target.with_name(f"{target.name}.{uuid.uuid4().hex}.part")
        with self.download(bucket, key) as source:
            try:
                with open(part, "xb") as file:
                    shutil.copyfileobj(source, file)
                    file.flush()
                    os.fsync(file.fileno())
                os.replace(part, target)
            except BaseException:
                part.unlink(missing_ok=True)
                raise

    def get_info(self, bucket: str, key: str) -> ObjectInfo:
        """Everything about a file but its content."""
        headers = self._connection.send("HEAD", _object_path(bucket, key)).headers
        prefix = "x-amz-meta-"
        return ObjectInfo(
            size=int(headers["content-length"]),
            content_type=headers["content-type"],
            etag=headers["etag"],
            last_modified=parsedate_to_datetime(headers["last-modified"]),
            version_id=headers["x-amz-version-id"],
            expires_at=_from_unix(headers["x-noglobe-expires-at"]),
            metadata={n.lower()[len(prefix):]: v for n, v in headers.items() if n.lower().startswith(prefix)},
        )

    def exists(self, bucket: str, key: str) -> bool:
        """False only if the server says so; any other failure is an error."""
        try:
            self._connection.send("HEAD", _object_path(bucket, key))
            return True
        except NoglobeError as e:
            if e.status == 404:
                return False
            raise

    def delete(self, bucket: str, key: str) -> None:
        """Delete a file. Also succeeds if there is none."""
        self._connection.send("DELETE", _object_path(bucket, key))

    def list(self, bucket: str, prefix: str = "") -> Iterator[ObjectEntry]:
        """Every file whose key begins with the prefix."""
        return self._pages(_bucket_path(bucket), prefix)

    def _pages(self, path: str, prefix: str, page_size: int = 1000) -> Iterator[ObjectEntry]:
        query = {"encoding-type": "url", "list-type": "2", "max-keys": str(page_size), "prefix": prefix}
        while True:
            page = ElementTree.fromstring(self._connection.send("GET", path, query=query).content)
            for entry in page.iterfind("{*}Contents"):
                yield ObjectEntry(
                    key=unquote_plus(entry.findtext("{*}Key", "")),
                    size=int(entry.findtext("{*}Size", "")),
                    etag=entry.findtext("{*}ETag", ""),
                    last_modified=datetime.fromisoformat(entry.findtext("{*}LastModified", "").replace("Z", "+00:00")),
                )
            token = page.findtext("{*}NextContinuationToken")
            if page.findtext("{*}IsTruncated") != "true":
                return
            if not token:
                raise ConnectionError("the list is cut off: the server gave no token for the rest")
            query["continuation-token"] = token

    def create_link(self, bucket: str, key: str, expires_in: Duration, *, download_as: Optional[str] = None) -> str:
        """A link that opens this file for anybody who has it, without an account.

        ``expires_in``: a ``timedelta`` or seconds, at most 366 days.
        ``download_as``: browsers save the file under this name instead of
        showing it.
        """
        query = {}
        if download_as is not None:
            plain = re.sub(r"[^A-Za-z0-9 ._-]", "_", download_as)
            query["response-content-disposition"] = (
                f"attachment; filename=\"{plain}\"; filename*=UTF-8''{encode(download_as)}"
            )
        seconds = _seconds(expires_in, 1, 366 * DAY)
        return self._connection.link(self._public, "GET", _object_path(bucket, key), seconds, query)

    def create_upload_link(self, bucket: str, key: str, expires_in: Duration) -> str:
        """A link that takes one ``PUT`` with the content, for at most 7 days."""
        seconds = _seconds(expires_in, 1, 7 * DAY)
        return self._connection.link(self._public, "PUT", _object_path(bucket, key), seconds, {})

    def create_upload_form(self, bucket: str, *, key_prefix: str = "", max_bytes: Optional[int] = None, expires_in: Duration = 3600, content_type: Optional[str] = None, now: Optional[datetime] = None) -> dict:
        """A signed HTML form for a browser to upload a file straight to the
        bucket, without this key reaching the browser. ``key_prefix`` ends the
        allowed key prefix (``${filename}`` becomes the uploaded file's name);
        ``max_bytes`` caps the size. Returns ``{"url", "fields"}`` for a
        ``<form method=post enctype=multipart/form-data>`` with the fields as
        hidden inputs and ``<input type=file name=file>`` last."""
        if not isinstance(key_prefix, str):
            raise TypeError("key_prefix must be a string")
        conn = self._connection
        at = now or datetime.now(timezone.utc)
        seconds = _seconds(expires_in, 1, 7 * DAY)
        date = at.strftime("%Y%m%dT%H%M%SZ")
        day = date[:8]
        expiration = (at + timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%SZ")
        credential = f"{conn._access_key}/{day}/{conn._region}/s3/aws4_request"
        conditions: list = [{"bucket": bucket}, ["starts-with", "$key", key_prefix]]
        if max_bytes is not None:
            conditions.append(["content-length-range", 0, int(max_bytes)])
        if content_type is not None:
            conditions.append({"Content-Type": content_type})
        policy = base64.b64encode(json.dumps({"expiration": expiration, "conditions": conditions}, separators=(",", ":")).encode()).decode()
        key = f"AWS4{conn._secret_key}".encode()
        for part in (day, conn._region, "s3", "aws4_request"):
            key = hmac.digest(key, part.encode(), "sha256")
        signature = hmac.digest(key, policy.encode(), "sha256").hex()
        fields = {"key": f"{key_prefix}${{filename}}", "x-amz-algorithm": "AWS4-HMAC-SHA256", "x-amz-credential": credential, "x-amz-date": date, "policy": policy, "x-amz-signature": signature}
        if content_type is not None:
            fields["Content-Type"] = content_type
        return {"url": f"{self._public.origin}/{bucket}", "fields": fields}


def _bucket_path(bucket: str) -> str:
    if not isinstance(bucket, str) or not re.fullmatch(r"[a-z0-9][a-z0-9.-]+", bucket):
        raise ValueError(f"{bucket!r} is not a bucket name")
    return f"/{bucket}"


def _object_path(bucket: str, key: str) -> str:
    if not isinstance(key, str) or not key:
        raise ValueError("the key is empty or not a str")
    if any(part in (".", "..") for part in key.split("/")):
        raise ValueError('a key cannot have "." or ".." between slashes')
    return f"{_bucket_path(bucket)}/{encode(key, safe='/')}"


def _content_type(key: str) -> str:
    _, dot, ending = key.rpartition(".")
    return CONTENT_TYPES.get(ending.lower() if dot else "", "application/octet-stream")


def _seconds(duration: Duration, least: int, most: int) -> int:
    seconds = duration.total_seconds() if isinstance(duration, timedelta) else duration
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
        raise TypeError("expires_in must be a timedelta or a number of seconds")
    if not least <= seconds <= most or seconds != int(seconds):
        raise ValueError(f"expires_in must be {least} to {most} whole seconds")
    return int(seconds)


def _from_unix(seconds: Optional[str]) -> Optional[datetime]:
    return datetime.fromtimestamp(int(seconds), timezone.utc) if seconds else None
