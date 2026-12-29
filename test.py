"""node ../test-server.mjs -- python3 test.py

Without a server (python3 test.py) only the tests that need none run."""
import io
import json
import os
import pickle
import shutil
import socket
import ssl
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

from noglobe import NoglobeAdmin, NoglobeClient, NoglobeError

ENDPOINT = os.environ.get("NOGLOBE_ENDPOINT")
ACCESS_KEY = os.environ.get("NOGLOBE_ACCESS_KEY", "")
SECRET_KEY = os.environ.get("NOGLOBE_SECRET_KEY", "")
VECTOR = "https://files.example.com/statements/2026/m%C3%BC%C5%9Ft%C9%99ri%201.pdf?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Credential=AKIAIOSFODNN7EXAMPLE%2F20260102%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20260102T030405Z&X-Amz-Expires=2592000&X-Amz-SignedHeaders=host&response-content-disposition=attachment%3B%20filename%3D%22__xar__.pdf%22%3B%20filename%2A%3DUTF-8%27%27%25C3%2587%25C4%25B1xar%25C4%25B1%25C5%259F.pdf&X-Amz-Signature=2a96a70f4aaf81b8a3c3b0c5d7ccce5a92e4a89adb530f809b3f569c6b3af828"


class Unseekable(io.RawIOBase):
    """Like a socket or a pipe."""

    def __init__(self, data):
        self._data = io.BytesIO(data)

    def readable(self):
        return True

    def readinto(self, buffer):
        return self._data.readinto(buffer)


class TestCase(unittest.TestCase):
    def assertRefused(self, status, code, call, *args, **kwargs):
        with self.assertRaises(NoglobeError) as caught:
            call(*args, **kwargs)
        self.assertEqual((caught.exception.status, caught.exception.code), (status, code))
        return caught.exception

    def folder(self):
        folder = tempfile.TemporaryDirectory(prefix="noglobe-py-")
        self.addCleanup(folder.cleanup)
        return Path(folder.name)


class Offline(TestCase):
    def setUp(self):
        self.client = NoglobeClient("https://files.example.com", "AKIAIOSFODNN7EXAMPLE", "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY")

    def test_vector(self):
        at = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
        with mock.patch("noglobe._connection.now", return_value=at):
            for expires_in in (timedelta(days=30), 30 * 86_400):
                link = self.client.create_link("statements", "2026/müştəri 1.pdf", expires_in, download_as="Çıxarış.pdf")
                self.assertEqual(link, VECTOR)

    def test_public_endpoint(self):
        client = NoglobeClient("http://10.0.0.5:9000", "a", "b", public_endpoint="https://Files.Example.com:443/")
        self.assertTrue(client.create_link("b1b", "k", 60).startswith("https://files.example.com/b1b/k?"))

    def test_no_secret_is_printed(self):
        for made in (self.client, NoglobeAdmin("https://x", "AKIA", "EXAMPLEKEY")):
            self.assertNotIn("EXAMPLEKEY", f"{made!r} {made} {vars(made)}")

    def test_wrong_arguments(self):
        for endpoint in ("files.example.com", "ftp://x", "https://x/path", "https://u:p@x", "https://x?a=b", "https://", "https://x:y", "https://a b"):
            with self.subTest(endpoint), self.assertRaises(ValueError):
                NoglobeClient(endpoint, "a", "b")
        for keys in (("", "b"), ("a", ""), (None, "b")):
            with self.subTest(keys), self.assertRaises(ValueError):
                NoglobeAdmin("https://x", *keys)
        c = self.client
        for call in (
            lambda: c.create_link("b1b", "k", timedelta(days=367)),
            lambda: c.create_link("b1b", "k", 0),
            lambda: c.create_link("b1b", "k", 1.5),
            lambda: c.create_upload_link("b1b", "k", timedelta(days=8)),
            lambda: c.get_info("b1b", "a/../b"),
            lambda: c.get_info("b1b", ""),
            lambda: c.get_info("b1b/x", "k"),
            lambda: c.list("B"),
            lambda: c.upload("b1b", "k", "x", expires_in=5),
            lambda: c.upload("b1b", "k", "x", metadata={"a b": "x"}),
            lambda: c.upload("b1b", "k", "x", metadata={"a": "ü"}),
            lambda: c.upload("b1b", "k", "x", metadata={"a": "x\n"}),
            lambda: c.upload("b1b", "k", "x", content_type="a\r\nb: c"),
            lambda: c.upload("b1b", "k", Unseekable(b"x")),
            lambda: c.upload("b1b", "k", b"x", size=2),
            lambda: NoglobeAdmin("https://x", "a", "b").get_bucket(""),
            lambda: NoglobeAdmin("https://x", "a", "b").request("GET", "/buckets?a=b"),
        ):
            with self.assertRaises(ValueError):
                call()
        for data in (io.StringIO("x"), 5, None):
            with self.subTest(data), self.assertRaises(TypeError):
                c.upload("b1b", "k", data)
        with self.assertRaises(TypeError):
            c.create_link("b1b", "k", "60")

    def test_error_can_be_pickled(self):
        error = pickle.loads(pickle.dumps(NoglobeError(404, "NoSuchKey", "no such key", "id")))
        self.assertEqual((error.status, error.code, error.message, error.request_id), (404, "NoSuchKey", "no such key", "id"))


class FakeServer:
    """Gives the prepared answers, one for each connection, and keeps the requests."""

    def __init__(self, *answers):
        self.requests = []
        self._answers = answers
        self._socket = socket.create_server(("127.0.0.1", 0))
        self.endpoint = f"http://127.0.0.1:{self._socket.getsockname()[1]}"
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        for answer in self._answers:
            try:
                connection, _ = self._socket.accept()
            except OSError:
                return
            with connection, connection.makefile("rb") as source:
                head = b"".join(iter(source.readline, b"\r\n")).decode()
                length = [line.split(":")[1] for line in head.splitlines() if line.startswith("content-length:")]
                self.requests.append((head.splitlines()[0], source.read(int(length[0])) if length else b""))
                connection.sendall(answer)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self._socket.close()


OK = b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok"
BUSY = b"HTTP/1.1 503 Busy\r\nContent-Length: 0\r\n\r\n"
BROKEN = b""


@mock.patch("time.sleep", new=lambda seconds: None)
class Sending(TestCase):
    def requests(self, answers, call):
        """Calls with a client and an admin of a server that answers like this."""
        with FakeServer(*answers) as server:
            try:
                call(NoglobeClient(server.endpoint, "a", "b"), NoglobeAdmin(server.endpoint, "a", "b"))
            finally:
                self.seen = server.requests

    def test_repeats(self):
        self.requests([BUSY, BROKEN, OK], lambda c, _: c.upload("b1b", "k", io.BytesIO(b"hello")))
        self.assertEqual(self.seen, [("PUT /b1b/k HTTP/1.1", b"hello")] * 3)
        self.requests([BROKEN, b"HTTP/1.1 200 OK\r\nContent-Length: 9\r\n\r\n{", OK.replace(b"ok", b"{}")], lambda _, a: a.list_buckets())
        self.assertEqual(len(self.seen), 3)

    def test_gives_up(self):
        with self.assertRaises(NoglobeError) as caught:
            self.requests([BUSY] * 4, lambda c, _: c.delete("b1b", "k"))
        self.assertEqual((caught.exception.status, len(self.seen)), (503, 3))
        with self.assertRaises(ConnectionError):
            self.requests([BROKEN] * 4, lambda c, _: c.delete("b1b", "k"))
        self.assertEqual(len(self.seen), 3)

    def test_does_not_repeat_what_may_do_harm(self):
        for call in (
            lambda c, _: c.upload("b1b", "k", "x", overwrite=False),
            lambda c, _: c.upload("b1b", "k", Unseekable(b"x"), size=1),
            lambda _, a: a.create_bucket(name="b1b"),
        ):
            with self.assertRaises(NoglobeError):
                self.requests([BUSY, OK], call)
            self.assertEqual(len(self.seen), 1)
            with self.assertRaises(ConnectionError):
                self.requests([BROKEN, OK], call)
            self.assertEqual(len(self.seen), 1)

    def test_redirects_are_not_followed(self):
        moved = b"HTTP/1.1 307 Moved\r\nLocation: /elsewhere\r\nContent-Length: 0\r\n\r\n"
        with self.assertRaises(NoglobeError) as caught:
            self.requests([moved, OK], lambda c, _: c.download("b1b", "k"))
        self.assertEqual((caught.exception.status, len(self.seen)), (307, 1))

    def test_partial_download(self):
        folder = self.folder()
        (folder / "old").write_text("old")
        for half in (b"Content-Length: 9\r\n\r\nhalf", b"Transfer-Encoding: chunked\r\n\r\n4\r\nhalf\r\n", b"\r\nhalf"):
            answer = b"HTTP/1.1 200 OK\r\n" + half
            with self.subTest(half), self.assertRaises(ConnectionError):
                self.requests([answer], lambda c, _: c.download_file("b1b", "k", folder / "old"))
            with self.subTest(half), self.assertRaises(ConnectionError):
                self.requests([answer], lambda c, _: c.download("b1b", "k").read())
        self.assertEqual([(p.name, p.read_text()) for p in folder.iterdir()], [("old", "old")])

    def test_stream_of_another_length(self):
        for size in (1, 3):
            with self.subTest(size), self.assertRaises(ValueError):
                self.requests([OK], lambda c, _: c.upload("b1b", "k", Unseekable(b"xy"), size=size))


class HelloHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("content-length", "2")
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *_):
        pass


class QuietServer(HTTPServer):
    def handle_error(self, *_):
        pass  # a client that does not trust the certificate hangs up


@unittest.skipUnless(shutil.which("openssl"), "openssl is not installed")
@mock.patch("time.sleep", new=lambda seconds: None)
class PrivateAuthority(TestCase):
    def setUp(self):
        self.pem = self.folder()
        (self.pem / "config").write_text("""
[req]
distinguished_name = name
[name]
[ca]
basicConstraints = critical, CA:true
keyUsage = critical, keyCertSign, cRLSign
subjectKeyIdentifier = hash
[server]
basicConstraints = critical, CA:false
subjectAltName = DNS:localhost
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid
""")
        new = ["-newkey", "rsa:2048", "-nodes", "-config", "config"]
        for name in ("ca", "other"):
            self.openssl("req", "-x509", *new, "-extensions", "ca", "-subj", f"/CN={name}", "-days", "2",
                         "-keyout", f"{name}.key", "-out", f"{name}.pem")
        self.openssl("req", *new, "-subj", "/CN=localhost", "-keyout", "server.key", "-out", "server.csr")
        self.openssl("x509", "-req", "-in", "server.csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-set_serial", "2",
                     "-days", "2", "-extfile", "config", "-extensions", "server", "-out", "server.pem")
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(self.pem / "server.pem", self.pem / "server.key")
        server = QuietServer(("127.0.0.1", 0), HelloHandler)
        server.socket = context.wrap_socket(server.socket, server_side=True)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_port

    def openssl(self, *arguments):
        subprocess.run(["openssl", *arguments], cwd=self.pem, check=True, capture_output=True)

    def calls(self, host, **options):
        """One call of each class."""
        address = (f"https://{host}:{self.port}", "a", "b")
        return (
            lambda: NoglobeClient(*address, **options).download("b1b", "k").close(),
            lambda: NoglobeAdmin(*address, **options).list_buckets(),
        )

    def test_trusted_only_with_ca_file(self):
        for path in (self.pem / "ca.pem", str(self.pem / "ca.pem")):
            for call in self.calls("localhost", ca_file=path):
                call()
        for refused in (
            self.calls("localhost"),
            self.calls("localhost", ca_file=self.pem / "other.pem"),
            self.calls("127.0.0.1", ca_file=self.pem / "ca.pem"),  # another name than in the certificate
        ):
            for call in refused:
                with self.assertRaises(ssl.SSLCertVerificationError):
                    call()

    def test_adds_to_the_system(self):
        client = NoglobeClient("https://localhost", "a", "b", ca_file=self.pem / "ca.pem")
        trusted = client._connection._tls.get_ca_certs()
        system = ssl.create_default_context().get_ca_certs()
        self.assertEqual([c for c in system if c not in trusted], [])
        self.assertEqual([c["subject"] for c in trusted if c not in system], [((("commonName", "ca"),),)])

    def test_wrong_file(self):
        with self.assertRaises(FileNotFoundError):
            NoglobeClient("https://localhost", "a", "b", ca_file=self.pem / "none.pem")
        with self.assertRaises(ssl.SSLError):
            NoglobeAdmin("https://localhost", "a", "b", ca_file=self.pem / "config")


def fetch(link, data=None, method="GET"):
    """What a browser or any other plain HTTP client does."""
    return urllib.request.urlopen(urllib.request.Request(link, data=data, method=method), timeout=30)


@unittest.skipUnless(ENDPOINT, "NOGLOBE_ENDPOINT is not set")
class Server(TestCase):
    ODD = "a b/ü+?&%'()*!~.txt"

    @classmethod
    def setUpClass(cls):
        cls.client = NoglobeClient(ENDPOINT, ACCESS_KEY, SECRET_KEY)
        cls.admin = NoglobeAdmin(ENDPOINT, ACCESS_KEY, SECRET_KEY)
        cls.admin.create_bucket(name="py-test")
        cls.client.upload("py-test", "hello.txt", "hello")

    @classmethod
    def tearDownClass(cls):
        for entry in cls.client.list("py-test"):
            cls.client.delete("py-test", entry.key)
        cls.admin.delete_bucket("py-test")

    def read(self, key, client=None):
        with (client or self.client).download("py-test", key) as content:
            return content.read()

    def test_upload_form(self):
        c = self.client
        form = c.create_upload_form("py-test", key_prefix="forms/", max_bytes=1 << 20, content_type="text/plain")
        boundary = "----noglobeuploadtest"
        body = b""
        for name, value in form["fields"].items():
            body += f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        body += (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="note.txt"\r\n'
                 f'Content-Type: text/plain\r\n\r\n').encode() + b"browser upload via python" + f"\r\n--{boundary}--\r\n".encode()
        req = urllib.request.Request(form["url"], data=body, method="POST",
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        with urllib.request.urlopen(req) as r:
            self.assertEqual(r.status, 204)
        self.assertEqual(self.read("forms/note.txt"), b"browser upload via python")

    def test_upload_and_info(self):
        c = self.client
        up = c.upload("py-test", self.ODD, "hello", metadata={"Owner": "a  b", "empty": ""})
        self.assertTrue(up.etag)
        self.assertIsNone(up.expires_at)
        self.assertEqual(self.read(self.ODD), b"hello")
        info = c.get_info("py-test", self.ODD)
        self.assertEqual((info.size, info.content_type, info.etag), (5, "text/plain; charset=utf-8", up.etag))
        self.assertEqual(info.metadata["owner"].split(), ["a", "b"])
        self.assertLess(abs(info.last_modified - datetime.now(timezone.utc)), timedelta(minutes=1))
        self.assertRefused(412, "PreconditionFailed", c.upload, "py-test", self.ODD, "again", overwrite=False)
        c.upload("py-test", "empty", b"", content_type="x/y")
        info = c.get_info("py-test", "empty")
        self.assertEqual((info.size, info.content_type, self.read("empty")), (0, "x/y", b""))
        self.assertTrue(c.exists("py-test", self.ODD))
        c.delete("py-test", self.ODD)
        c.delete("py-test", self.ODD)
        self.assertFalse(c.exists("py-test", self.ODD))

    def test_streams(self):
        c, large = self.client, bytes(range(256)) * (3 << 12)
        c.upload("py-test", "stream", Unseekable(large), size=len(large))
        self.assertEqual(self.read("stream"), large)
        from_the_middle = io.BytesIO(b"skipped,sent")
        from_the_middle.seek(8)
        c.upload("py-test", "stream", from_the_middle)
        self.assertEqual(self.read("stream"), b"sent")
        for size in (1, 3):
            with self.assertRaises(ValueError):
                c.upload("py-test", "x", Unseekable(b"xy"), size=size)
        self.assertFalse(c.exists("py-test", "x"))
        c.upload("py-test", "lines", "ü\nb\n")
        with io.TextIOWrapper(c.download("py-test", "lines"), encoding="utf-8") as lines:
            self.assertEqual(list(lines), ["ü\n", "b\n"])

    def test_files(self):
        c, folder, large = self.client, self.folder(), os.urandom(3 << 20)
        (folder / "in.pdf").write_bytes(large)
        c.upload_file("py-test", "in.pdf", folder / "in.pdf")
        c.download_file("py-test", "in.pdf", str(folder / "out.pdf"))
        self.assertEqual((folder / "out.pdf").read_bytes(), large)
        self.assertRefused(404, "NoSuchKey", c.download_file, "py-test", "none", folder / "none")
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["in.pdf", "out.pdf"])

    def test_errors(self):
        c = self.client
        error = self.assertRefused(404, "NoSuchKey", c.download, "py-test", "none")
        self.assertTrue(error.request_id and error.message)
        self.assertRefused(404, "NotFound", c.get_info, "py-test", "none")
        self.assertRefused(404, "NoSuchBucket", lambda: list(c.list("no-such-bucket-1")))
        wrong = NoglobeClient(ENDPOINT, ACCESS_KEY, "wrong")
        self.assertRefused(403, "AccessDenied", wrong.get_info, "py-test", "hello.txt")
        self.assertRefused(403, "AccessDenied", wrong.exists, "py-test", "hello.txt")
        self.assertRefused(403, "SignatureDoesNotMatch", wrong.download, "py-test", "hello.txt")
        with self.assertRaises(urllib.error.HTTPError) as caught:
            fetch(wrong.create_link("py-test", "hello.txt", 60))
        self.assertEqual(caught.exception.code, 403)
        caught.exception.close()

    def test_expiry_and_links(self):
        c, days = self.client, timedelta(days=90)
        statement = c.upload("py-test", "statement.pdf", b"%PDF-1.7", expires_in=days)
        self.assertLess(abs(statement.expires_at - datetime.now(timezone.utc) - days), timedelta(minutes=1))
        self.assertEqual(c.get_info("py-test", "statement.pdf").expires_at, statement.expires_at)
        with fetch(c.create_link("py-test", "statement.pdf", timedelta(days=60), download_as="Çıxarış.pdf")) as mail:
            self.assertEqual((mail.status, mail.headers["content-type"], mail.read()), (200, "application/pdf", b"%PDF-1.7"))
            self.assertRegex(mail.headers["content-disposition"], r"""^attachment; filename="__xar__\.pdf"; filename\*=UTF-8''%C3%87""")
        odd = f"links/{self.ODD}"
        c.upload("py-test", odd, "x")
        with fetch(c.create_link("py-test", odd, 60)) as answer:
            self.assertEqual(answer.read(), b"x")
        with fetch(c.create_upload_link("py-test", "from-browser.txt", 60), b"sent", "PUT") as answer:
            self.assertEqual(answer.status, 200)
        self.assertEqual(self.read("from-browser.txt"), b"sent")

    def test_list(self):
        c = self.client
        keys = {f"many/ü+ {i}" for i in range(1001)}
        with ThreadPoolExecutor(16) as threads:
            list(threads.map(lambda key: c.upload("py-test", key, ""), keys))
        entries = list(c.list("py-test", "many/"))
        self.assertEqual((len(entries), {e.key for e in entries}), (1001, keys))
        self.assertEqual(entries[0].size, 0)
        self.assertEqual(entries[0].etag, c.get_info("py-test", entries[0].key).etag)
        self.assertLess(abs(entries[0].last_modified - datetime.now(timezone.utc)), timedelta(minutes=2))
        more = True
        while more:
            more = self.admin.delete_objects("py-test", prefix="many/")["more"]
        self.assertEqual(list(c.list("py-test", "many/")), [])

    def test_users_and_keys(self):
        a = self.admin
        document = json.dumps({"Version": "2012-10-17", "Statement": [
            {"Effect": "Allow", "Action": "s3:GetObject", "Resource": "arn:aws:s3:::py-test/*"}]})
        a.set_policy(name="read-py", document=document)
        a.create_user(name="robot", policies=["read-py"])
        a.create_group(name="team")
        a.add_group_member("team", user="robot")
        self.assertEqual(a.get_group("team")["members"], ["robot"])
        answer = a.simulate_policy(user="robot", action="s3:GetObject", resource="arn:aws:s3:::py-test/x")
        self.assertIs(answer["allowed"], True)
        key = a.create_access_key("robot", description="py")
        robot = (ENDPOINT, key["access_key_id"], key["secret_key"])
        self.assertEqual(self.read("hello.txt", NoglobeClient(*robot)), b"hello")
        self.assertRefused(403, "AccessDenied", NoglobeClient(*robot).upload, "py-test", "x", "x")
        self.assertRefused(403, "AccessDenied", NoglobeAdmin(*robot).list_users)
        a.set_access_key_status(key["access_key_id"], status="inactive")
        with self.assertRaises(NoglobeError) as caught:
            NoglobeClient(*robot).download("py-test", "hello.txt")
        self.assertEqual(caught.exception.status, 403)
        a.delete_access_key(key["access_key_id"])
        a.remove_group_member("team", "robot")
        a.delete_group("team")
        a.delete_user("robot")
        a.delete_policy("read-py")

    def test_buckets(self):
        a = self.admin
        rule = {"id": "r", "enabled": False, "prefix": "", "expire_days": 1}
        a.set_bucket_lifecycle("py-test", rules=[rule])
        self.assertEqual(a.get_bucket_lifecycle("py-test")["rules"][0]["expire_days"], 1)
        a.set_bucket_tags("py-test", tags={"team": "media"})
        self.assertEqual(a.get_bucket("py-test")["tags"], {"team": "media"})
        a.set_object_tags("py-test", key="hello.txt", tags={"a": "b"})
        self.assertEqual(len(a.list_object_versions("py-test", key="hello.txt")["versions"]), 1)
        self.assertEqual(a.get_cluster()["scrub"]["days"], 30)
        self.assertEqual([b["name"] for b in a.request("GET", "/buckets")["buckets"]], ["py-test"])
        with self.assertRaises(NoglobeError) as caught:
            a.delete_bucket("py-test")
        self.assertEqual(caught.exception.status, 409)
        a.create_bucket(name="py-short")
        a.delete_bucket("py-short")
        with self.assertRaises(NoglobeError) as caught:
            a.get_bucket("py-short")
        self.assertEqual(caught.exception.status, 404)


if __name__ == "__main__":
    unittest.main()
