"""Client for the management API of noglobe. For objects, use boto3 with the
settings from :meth:`Noglobe.s3_options`."""
import base64
import hashlib
import hmac
import http.client
import json
import ssl
import struct
import time
import urllib.parse
from typing import Any, Optional

from .calls import _UNSET, Calls

__all__ = ["Noglobe", "NoglobeError", "totp"]


class NoglobeError(Exception):
    """An answer that is not a success. ``code`` is stable, e.g. ``AccessDenied``."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(f"{message} ({code}, HTTP {status})")
        self.status, self.code, self.message = status, code, message


def totp(secret: str, at: Optional[float] = None) -> str:
    """The current code for a TOTP secret in base32."""
    s = secret.upper().replace(" ", "").replace("-", "").rstrip("=")
    key = base64.b32decode(s + "=" * (-len(s) % 8))
    counter = struct.pack(">Q", int((time.time() if at is None else at) // 30))
    h = hmac.new(key, counter, hashlib.sha1).digest()
    n = struct.unpack_from(">I", h, h[19] & 15)[0] & 0x7FFFFFFF
    return f"{n % 10**6:06}"


class Noglobe(Calls):
    """``Noglobe("https://storage.example.com")``; not for use by several threads
    at the same time. ``ca_file`` names a certificate authority of your own."""

    def __init__(self, address: str, *, ca_file: Optional[str] = None, timeout: float = 60):
        u = urllib.parse.urlsplit(address)
        if u.scheme not in ("http", "https") or not u.hostname:
            raise ValueError("the address must look like https://storage.example.com")
        self._origin = f"{u.scheme}://{u.netloc}"
        self._url, self._timeout = u, timeout
        self._tls = ssl.create_default_context(cafile=ca_file) if u.scheme == "https" else None
        self._cookie = self._csrf = ""

    def login(self, user: str, password: str, *, totp_secret: Optional[str] = None,
              code: Optional[str] = None, recovery_code: Optional[str] = None) -> dict:
        """Sign in. An account with a second factor needs one of the last three."""
        s = self._call("POST", ("/auth/login",), body={"user": user, "password": password})
        if s["status"] == "mfa_required":
            if totp_secret:
                code = totp(totp_secret)
            if not code and not recovery_code:
                raise NoglobeError(401, "MfaRequired", "this account needs a second factor")
            factor = {"code": code} if code else {"recovery_code": recovery_code}
            s = self._call("POST", ("/auth/mfa",), body=factor)
        return s

    def logout(self) -> None:
        self._call("POST", ("/auth/logout",))
        self._cookie = self._csrf = ""

    def s3_options(self, key: dict, region: str = "us-east-1") -> dict:
        """Arguments for ``boto3.client("s3", **options)``."""
        return {"endpoint_url": self._origin, "region_name": region,
                "aws_access_key_id": key["access_key_id"], "aws_secret_access_key": key["secret_key"]}

    def _call(self, method, path, query=None, body=None, data=None, raw=False) -> Any:
        template, *values = path
        for v in values:
            if not isinstance(v, str) or not v:
                raise ValueError(f"empty name in {template}")
            start, end = template.index("{"), template.index("}")
            template = template[:start] + urllib.parse.quote(v, safe="").replace("{", "%7B") + template[end + 1:]
        given = {k: v for k, v in (query or {}).items() if v is not _UNSET}
        given = {k: str(v).lower() if isinstance(v, bool) else str(v) for k, v in given.items()}
        target = f"/_noglobe/v1{template}" + (f"?{urllib.parse.urlencode(given)}" if given else "")
        headers = {"Origin": self._origin}
        if self._cookie:
            headers["Cookie"] = self._cookie
        if self._csrf and method != "GET":
            headers["X-CSRF-Token"] = self._csrf
        if body is not None:
            data = json.dumps({k: v for k, v in body.items() if v is not _UNSET}).encode()
            headers["Content-Type"] = "application/json"
        elif data is not None:
            headers["Content-Type"] = "application/octet-stream"
            if hasattr(data, "seek"):
                here = data.tell()
                headers["Content-Length"] = str(data.seek(0, 2) - here)
                data.seek(here)
        if self._tls:
            c = http.client.HTTPSConnection(self._url.hostname, self._url.port, timeout=self._timeout, context=self._tls)
        else:
            c = http.client.HTTPConnection(self._url.hostname, self._url.port, timeout=self._timeout)
        keep = False
        try:
            c.request(method, target, body=data, headers=headers)
            r = c.getresponse()
            cookie = r.getheader("Set-Cookie")
            if cookie:
                self._cookie = cookie.split(";", 1)[0]
            if raw and 200 <= r.status < 300:
                keep = True  # a readable response; the caller closes it
                return r
            text = r.read()
        finally:
            if not keep:
                c.close()
        try:
            answer = json.loads(text) if text else None
        except ValueError:
            answer = {"message": text[:200].decode("utf-8", "replace")}
        if not 200 <= r.status < 300:
            a = answer if isinstance(answer, dict) else {}
            raise NoglobeError(r.status, a.get("error", "Unknown"), a.get("message", r.reason))
        if isinstance(answer, dict) and answer.get("csrf_token"):
            self._csrf = answer["csrf_token"]
        return answer
