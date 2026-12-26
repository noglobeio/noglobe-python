"""Runs the examples of README.md and docs/wiki against a server and checks the links.

    node ../test-server.mjs -- python docs/check.py            every page
    node ../test-server.mjs -- python docs/check.py Files.md   some of them

Send-a-file-to-a-customer.md needs django, reportlab, fastapi, uvicorn, python-multipart and
aiosmtpd, Links.md needs fastapi and uvicorn, Upgrading-from-0.4.md needs boto3.

A block that begins with the name of a file is written into that file. Every other block runs on its
own, so it must import what it needs; only `storage` and `admin` stay from the blocks before. What
follows a print(...) as a comment must be what it prints, unless it says "for example".
"""
import http.server
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from noglobe import NoglobeAdmin, NoglobeClient, NoglobeError  # noqa: E402

ENDPOINT = os.environ.get("NOGLOBE_ENDPOINT", "")
ROOT = (ENDPOINT, os.environ.get("NOGLOBE_ACCESS_KEY", ""), os.environ.get("NOGLOBE_SECRET_KEY", ""))
PAGES = [HERE.parent / "README.md", *sorted((HERE / "wiki").glob("*.md"))]
WIKI = "https://github.com/noglobeio/noglobe-python/blob/main/docs/wiki/"
PDF = b"%PDF-1.7 a statement"


# ---- the pages as text

def blocks(page, language):
    text = page.read_text(encoding="utf-8")
    return re.findall(rf"^```{language}\n(.*?)^```$", text, re.S | re.M)


def anchors(page):
    """The names that GitHub gives to the headings."""
    text = re.sub(r"^```.*?^```$", "", page.read_text(encoding="utf-8"), flags=re.S | re.M)
    names = set()
    for heading in re.findall(r"^#+ (.+)$", text, re.M):
        name = re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")
        assert name not in names, f"{page.name}: two headings {name}"
        names.add(name)
    return names


def check_links():
    count = 0
    for page in PAGES:
        text = re.sub(r"^```.*?^```$", "", page.read_text(encoding="utf-8"), flags=re.S | re.M)
        for link in re.findall(r"\]\(([^)\s]+)\)", text):
            target, _, anchor = link.partition("#")
            if target.startswith(WIKI):
                target = target[len(WIKI):]
                assert page.name == "README.md", f"{page.name}: {link} must be relative"
            elif target.startswith("https://"):
                continue
            elif page.name == "README.md":
                assert not target, f"README.md: {link} must be absolute"
            file = HERE / "wiki" / target if target else page
            assert file.is_file(), f"{page.name}: {link}: no such page"
            assert not anchor or anchor in anchors(file), f"{page.name}: {link}: no such heading"
            count += 1
        for other in PAGES[1:]:
            if page.name in ("README.md", "Home.md") and other.name != "Home.md":
                assert f"{other.name})" in text, f"{page.name} does not name {other.name}"
    calls = set(re.findall(r"    def ([a-z]\w+)\(", (HERE.parent / "noglobe/calls.py").read_text()))
    table = set(re.findall(r"^\| `(\w+)\(", (HERE / "wiki/Administration.md").read_text(), re.M))
    assert calls == table, f"Administration.md: {calls ^ table}"
    print("links:", count, "calls:", len(calls))


# ---- running

def rewrite(source, **more):
    if "ca_file=" in source:
        return source.replace("/etc/ssl/my-ca.pem", "my-ca.pem")
    for name in ("https://files.example.com", "https://console.example.com", "http://10.0.0.5:9000"):
        source = source.replace(name, ENDPOINT)
    for old, new in more.items():
        source = source.replace({"app": "https://app.example.com", "web": "https://www.example.com"}[old], new)
    return source


def run(page, number, source, names):
    """Runs a block and compares what it prints with the comments."""
    lines = source.splitlines()

    def checked_print(*values, **options):
        line = lines[sys._getframe(1).f_lineno - 1]
        text = options.get("sep", " ").join(map(str, values))
        expected = re.search(r"\)  # (.*)$", line)
        if expected and not re.match(r"for example|put it|key\[", expected[1]):
            shown = repr(values[0]) if isinstance(values[0], bytes) else text
            assert shown == expected[1], f"{page.name} {number}: {line.strip()} printed {shown}"
            checked_print.count += 1

    checked_print.count = 0
    own = {"print": checked_print, "__name__": "example", **names}
    exec(compile(source, f"{page.name}, block {number}", "exec"), own)
    names.update({n: own[n] for n in ("storage", "admin") if n in own})
    return checked_print.count


def run_page(page, **more):
    names, files, ran, compared = {}, [], 0, 0
    for number, source in enumerate(blocks(page, "python"), 1):
        source = rewrite(source, **more)
        first = source.split("\n", 1)[0]
        file = re.match(r"# ([\w/]+\.py)", first)
        if first == "# version 0.4":
            compile(source, page.name, "exec")
        elif file:
            Path(file[1]).parent.mkdir(parents=True, exist_ok=True)
            old = Path(file[1]).read_text() if "at the end" in first else ""
            Path(file[1]).write_text(old + source, encoding="utf-8")
            files.append(file[1])
        else:
            compared += run(page, number, source, dict(names) if "ca_file=" in source else names)
            ran += 1
    print(f"{page.name}: ran {ran} blocks, compared {compared} outputs, wrote {files}")
    return names


def program(*command, expect=0, **environment):
    done = subprocess.run(
        [sys.executable, *command], env={**os.environ, "PYTHONPATH": str(HERE.parent), **environment},
        capture_output=True, text=True, timeout=60)
    assert done.returncode == expect, f"{command}: {done.returncode}\n{done.stdout}{done.stderr}"
    return done.stdout + done.stderr


def web(url, method="GET", data=None, **headers):
    request = urllib.request.Request(url, data, {n.replace("_", "-"): v for n, v in headers.items()}, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as answer:
            return answer.status, answer.read(), answer.headers
    except urllib.error.HTTPError as error:
        with error:
            return error.code, error.read(), error.headers


class Website(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", "3")
        self.end_headers()
        self.wfile.write(b"cat")

    def log_message(self, *_):
        pass


class Service:
    """A FastAPI application of a page, in a process of its own."""

    def __init__(self, module, port, **environment):
        self.address = f"http://127.0.0.1:{port}"
        self.process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "--log-level", "warning", "--port", str(port), f"{module}:app"],
            env={**os.environ, "PYTHONPATH": str(HERE.parent), **environment})

    def __enter__(self):
        for _ in range(100):
            try:
                web(self.address + "/openapi.json")
                return self
            except OSError:
                time.sleep(0.1)
        raise AssertionError("the service does not start")

    def __exit__(self, *_):
        self.process.terminate()
        self.process.wait()


def free_port():
    with socket.create_server(("127.0.0.1", 0)) as s:
        return s.getsockname()[1]


# ---- the keys, made as the pages say

root, files = NoglobeAdmin(*ROOT) if ENDPOINT else None, NoglobeClient(*ROOT) if ENDPOINT else None
FULL = {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": "s3:*", "Resource": "*"}]}


def clean():
    for bucket in root.list_buckets()["buckets"]:
        name = bucket["name"]
        root.set_bucket_versioning(name, enabled=False)
        keys = {entry.key for entry in files.list(name)}
        keys |= {entry["key"] for entry in root.list_deleted_objects(name)["entries"]}
        for key in keys:
            for version in root.list_object_versions(name, key=key)["versions"]:
                root.change_object_version(name, key=key, id_=version["id"], action="delete")
        root.delete_bucket(name)
    for user in root.list_users()["users"]:
        if not user["is_root"]:
            root.delete_user(user["name"])


def make_keys(policy, admin_policy):
    root.create_user(name="application", policies=["ReadWrite"])
    root.create_user(name="provisioning", policies=["IamAdmin", "ReadWrite"])
    for user, given, prefix in (("application", policy, ""), ("provisioning", admin_policy, "ADMIN_")):
        key = root.create_access_key(user, policy=json.dumps(given))
        os.environ[f"NOGLOBE_{prefix}ACCESS_KEY"] = key["access_key_id"]
        os.environ[f"NOGLOBE_{prefix}SECRET_KEY"] = key["secret_key"]


# ---- what the pages describe around their blocks

def check_getting_started():
    output = program("first.py")
    link = output.splitlines()[-1]
    assert "Read again: Hello from Python" in output and web(link)[1] == b"Hello from Python", output
    form = blocks(HERE / "wiki/Getting-started.md", "text")[0].splitlines()
    assert [a[:20] for a in form[:3]] == [b[:20] for b in output.splitlines()[:3]]


def check_links_page():
    port = int(os.environ["APP_PORT"])
    Path("upload.html").write_text(blocks(HERE / "wiki/Links.md", "html")[0], encoding="utf-8")
    origin = f"http://127.0.0.1:{port}"
    root.set_access_key_status(os.environ["NOGLOBE_ACCESS_KEY"], status="active")  # a block disabled it
    with Service("uploads", port) as service:
        begun = json.loads(web(service.address + "/uploads", "POST")[1])
        done = f"{service.address}/uploads/{begun['id']}/done"
        assert web(done, "POST")[0] == 400
        asked = dict(Access_Control_Request_Method="PUT", Access_Control_Request_Headers="content-type")
        allowed = web(begun["address"], "OPTIONS", Origin=origin, **asked)
        assert allowed[0] == 200 and allowed[2]["access-control-allow-origin"] == origin
        assert web(begun["address"], "OPTIONS", Origin="https://other.example.com", **asked)[0] == 403
        assert web(begun["address"], "PUT", b"cat", Content_Type="image/png")[0] == 200
        assert web(done, "POST")[0] == 200
        assert web(begun["address"], "PUT", b"cat", Content_Type="text/html")[0] == 200  # again, as the page warns
        assert web(done, "POST")[0] == 400
        browser = os.environ.get("CHROME")
        if browser:
            check_in_browser(browser, service.address)
        else:
            print("  CHROME is not set: upload.html was not tried in a browser")
    curl = NoglobeClient(*ROOT).create_upload_link("photos", "incoming/cat.jpg", 60)
    subprocess.run(["curl", "-sfT", "in.jpg", "-H", "Content-Type: image/jpeg", curl], check=True)
    assert files.get_info("photos", "incoming/cat.jpg").content_type == "image/jpeg"


def check_in_browser(browser, address):
    """Chooses a file in upload.html, as a person would do."""
    choose = """<script type="module">
      const files = new DataTransfer(), input = document.getElementById("file");
      files.items.add(new File(["a photo"], "cat.png", { type: "image/png" }));
      input.files = files.files;
      input.dispatchEvent(new Event("change"));
    </script>"""
    page = Path("upload.html").read_text(encoding="utf-8")
    for name in ("allowed", "refused"):
        Path("upload.html").write_text(page + choose, encoding="utf-8")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
            process = subprocess.Popen(
                [browser, "--headless", "--disable-gpu", "--no-first-run", "--use-mock-keychain",
                 "--disable-background-networking", f"--user-data-dir={profile}",
                 "--virtual-time-budget=8000", "--dump-dom", address + "/"],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            limit = threading.Timer(40, process.kill)
            limit.start()
            shown = ""
            for line in process.stdout:  # it may not end by itself afterwards
                shown += line
                if "</html>" in line:
                    break
            process.terminate()
            process.wait()
            limit.cancel()
        message = re.search(r'<p id="message">(.*?)</p>', shown)
        expected = {"allowed": "Thank you", "refused": "No connection to the storage"}[name]
        assert message and message[1] == expected, (name, shown[-600:])
        root.set_bucket_cors("photos", rules=[])  # without the rule the browser must refuse
    print("  upload.html works in a browser, and not without the rule")


def mails(folder_of, action):
    """The mails that an action sends to a mail server."""
    from aiosmtpd.controller import Controller
    from email import message_from_bytes, policy

    received = []

    class Handler:
        async def handle_DATA(self, _, __, envelope):
            if Path(folder_of, "refuse").exists():
                return "451 try later"
            received.append(message_from_bytes(envelope.content, policy=policy.default))
            return "250 OK"

    server = Controller(Handler(), hostname="127.0.0.1", port=free_port())
    server.start()
    try:
        action(server.port)
    finally:
        server.stop()
    return received


def link_in(mail):
    return re.search(r"http\S+", mail.get_content())[0]


def check_send_page():
    page = HERE / "wiki/Send-a-file-to-a-customer.md"
    # Django: the page adds to a project that django-admin and startapp made (see prepare)
    for folder in ("billing/management", "billing/management/commands"):
        Path(folder, "__init__.py").touch()
    program("manage.py", "makemigrations", "billing")
    program("manage.py", "migrate")
    test = Path("try_django.py")
    test.write_text(f"""
import os, sys, urllib.request
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
import django; django.setup()
from unittest import mock
from django.conf import settings
from django.contrib.auth.models import User
from django.core import mail
from django.core.management import CommandError, call_command
from django.test import Client
from django.test.utils import setup_test_environment; setup_test_environment()
from billing.models import Statement
from billing.storage import storage
import datetime, re
users = [User.objects.create_user(n, n + "@example.com", "pw") for n in ("anna", "ben")]
for u in users: Statement.objects.create(customer=u, month=datetime.date(2026, 12, 1), total="12.50")
def broken(*a, **k): raise ConnectionError("no storage")
with mock.patch.object(storage, "_connection", mock.Mock(send=broken)):
    try: call_command("send_statements", stderr=open(os.devnull, "w")); sys.exit("no error")
    except CommandError as e: assert str(e).startswith("2 not sent"), e
assert not mail.outbox and not Statement.objects.exclude(sent_at=None)
call_command("send_statements"); call_command("send_statements")
assert [m.to for m in mail.outbox] == [["anna@example.com"], ["ben@example.com"]], mail.outbox
link = re.search(r"http\\S+", mail.outbox[0].body)[0]
with urllib.request.urlopen(link) as r:
    assert r.read(5) == b"%PDF-" and "Statement December 2026.pdf" in r.headers["content-disposition"]
web, one = Client(), Statement.objects.get(customer=users[0])
assert "/login" in web.get(f"/statements/{{one.pk}}")["Location"]
web.force_login(users[1]); assert web.get(f"/statements/{{one.pk}}").status_code == 404
web.force_login(users[0]); r = web.get(f"/statements/{{one.pk}}"); assert r.status_code == 302
with urllib.request.urlopen(r["Location"]) as r: assert r.read(5) == b"%PDF-"
print("django ok")
""", encoding="utf-8")
    assert "django ok" in program("try_django.py")

    with Service("service", free_port(), API_TOKEN="secret") as service:
        def send(file, token="secret"):
            shown = subprocess.run(
                ["curl", "-s", "-w", "\n%{http_code}", "-X", "PUT", "-H", f"X-Api-Token: {token}", "-F", f"pdf=@{file}",
                 service.address + "/statements/2026/12/1842"], capture_output=True, text=True, check=True).stdout
            text, status = shown.rsplit("\n", 1)
            return int(status), json.loads(text)
        status, answer = send("statement.pdf")
        assert status == 200 and web(answer["link"])[1] == PDF, answer
        assert send("statement.pdf", "wrong")[0] == 401 and send("in.jpg")[0] == 415
        root.set_access_key_status(os.environ["NOGLOBE_ACCESS_KEY"], status="inactive")
        assert send("statement.pdf")[0] == 503
        root.set_access_key_status(os.environ["NOGLOBE_ACCESS_KEY"], status="active")

    Path("customers.csv").write_text(blocks(page, "text")[0] + "1843,other@example.com\n", encoding="utf-8")
    Path("outbox/2026-12").mkdir(parents=True)
    for number in (1842, 1843):
        Path(f"outbox/2026-12/{number}.pdf").write_bytes(PDF)

    def script(expect):
        return lambda port: program("send_statements.py", "2026-12", expect=expect, SMTP_HOST="127.0.0.1", SMTP_PORT=str(port))
    Path("refuse").touch()
    assert mails(".", script(1)) == []
    Path("refuse").unlink()
    received = mails(".", script(0))
    assert [m["to"] for m in received] == ["customer@example.com", "other@example.com"]
    assert web(link_in(received[0]))[1] == PDF
    assert mails(".", script(0)) == []
    print("  Django, FastAPI and the script work, also after failures")


def check_configuration():
    assert "OK" in program("-m", "unittest", "test_statements")
    os.environ["HTTP_PROXY"] = os.environ["http_proxy"] = "http://127.0.0.1:1"
    assert files.exists("notes", "todo.txt")
    del os.environ["HTTP_PROXY"], os.environ["http_proxy"]


def check_claims():
    """Sentences of the pages that no example shows."""
    policy = json.loads(blocks(HERE / "wiki/Send-a-file-to-a-customer.md", "json")[0])
    root.create_user(name="narrow", policies=["ReadWrite"])
    key = root.create_access_key("narrow", policy=json.dumps(policy))
    narrow = NoglobeClient(ENDPOINT, key["access_key_id"], key["secret_key"])

    def code(call, *arguments, **options):
        try:
            result = call(*arguments, **options)
            if hasattr(result, "__next__"):
                next(result)
        except NoglobeError as error:
            return error.code
        return "no error"
    narrow.upload("statements", "a.pdf", PDF)
    for call in (narrow.exists, narrow.get_info, narrow.download, narrow.delete):
        assert code(call, "statements", "none.pdf") == "AccessDenied", call
    assert code(narrow.list, "statements") == "AccessDenied"
    assert code(files.get_info, "statements", "none.pdf") == "NotFound"
    assert files.exists("no-such-bucket", "x") is False
    assert code(files.upload, "statements", "k" * 1025, "") == "KeyTooLongError"
    assert code(files.upload, "statements", "k", "", metadata={"a": "x" * 3000}) == "MetadataTooLarge"
    assert code(NoglobeClient(*ROOT, region="eu-1").download, "statements", "a.pdf") == "AuthorizationHeaderMalformed"
    assert code(NoglobeClient(ENDPOINT, "NKNOBODY", "x").download, "statements", "a.pdf") == "InvalidAccessKeyId"
    assert code(NoglobeClient(ENDPOINT, ROOT[1], "x").download, "statements", "a.pdf") == "SignatureDoesNotMatch"
    from unittest import mock
    with mock.patch("noglobe._connection.now", return_value=datetime.now(timezone.utc) - timedelta(minutes=16)):
        assert code(files.download, "statements", "a.pdf") == "RequestTimeTooSkewed"
    for expected, call, arguments, options in (
        ("WeakPassword", root.create_user, (), dict(name="w", password="short")),
        ("EntityAlreadyExists", root.create_user, (), dict(name="narrow")),
        ("NoSuchEntity", root.get_user, ("nobody",), {}),
        ("NoSuchBucket", root.get_bucket, ("nobody",), {}),
        ("BucketAlreadyOwnedByYou", root.create_bucket, (), dict(name="statements")),
        ("BucketNotEmpty", root.delete_bucket, ("statements",), {}),
        ("BadRequest", root.create_bucket, (), dict(name="Not Valid")),
        ("MalformedPolicy", root.set_policy, (), dict(name="p", document="{}")),
        ("AccessDenied", NoglobeAdmin(ENDPOINT, key["access_key_id"], key["secret_key"]).list_users, (), {}),
    ):
        assert code(call, *arguments, **options) == expected, expected

    # when a link ends
    link, short = narrow.create_link("statements", "a.pdf", 3600), narrow.create_link("statements", "a.pdf", 1)
    assert web(link)[0] == 200 and web(link.replace("a.pdf", "b.pdf"))[0] == 403
    narrow.upload("statements", "a.pdf", "new")
    assert web(link)[1] == b"new"
    time.sleep(2.1)
    ended = web(short, Accept="text/html")
    assert ended[0] == 403 and b"does not work any more" in ended[1]
    root.detach_user_policy("narrow", "ReadWrite")
    assert web(link)[0] == 403
    root.attach_user_policy("narrow", policy="ReadWrite")
    root.set_access_key_status(key["access_key_id"], status="inactive")
    assert web(link)[0] == 403
    root.set_access_key_status(key["access_key_id"], status="active")
    root.set_user_status("narrow", status="disabled")
    assert web(link)[0] == 403
    root.set_user_status("narrow", status="active")
    assert web(link)[0] == 200
    files.delete("statements", "a.pdf")
    gone = web(files.create_link("statements", "a.pdf", 60), Accept="text/html")
    assert gone[0] == 404 and b"<html" in gone[1], gone
    assert web(link)[0] in (403, 404)
    print("claims: ok")


def main():
    check_links()
    if not ENDPOINT:
        return print("NOGLOBE_ENDPOINT is not set: no example was run")
    wanted = sys.argv[1:] or [page.name for page in PAGES]
    website = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Website)
    threading.Thread(target=website.serve_forever, daemon=True).start()
    limited = json.loads(blocks(HERE / "wiki/Send-a-file-to-a-customer.md", "json")[0])
    administration = json.loads(blocks(HERE / "wiki/Administration.md", "json")[0])
    after = {"Getting-started.md": check_getting_started, "Links.md": check_links_page,
             "Send-a-file-to-a-customer.md": check_send_page, "Configuration.md": check_configuration}
    for page in PAGES:
        if page.name not in wanted:
            continue
        clean()
        is_limited = page.name in ("Home.md", "Getting-started.md", "Send-a-file-to-a-customer.md")
        make_keys(limited if is_limited else FULL, administration)
        for name in ("statements", "photos", "notes"):
            if page.name != "Administration.md" or name != "statements":
                root.create_bucket(name=name)
        before = os.getcwd()
        with tempfile.TemporaryDirectory() as folder:
            os.chdir(folder)
            Path("statement.pdf").write_bytes(PDF)
            Path("in.jpg").write_bytes(b"cat")
            Path("backup.tar").write_bytes(bytes(9 << 20))  # so that boto3 sends it in parts
            port = free_port()
            os.environ["APP_PORT"] = str(port)
            if page.name == "Configuration.md":
                files.upload("notes", "todo.txt", "")
                subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", "ca.key",
                                "-out", "my-ca.pem", "-subj", "/CN=ca"], check=True, capture_output=True)
            if page.name == "Administration.md":
                for n in range(3):
                    files.upload("notes", f"drafts/{n}", "")
                files.upload("notes", "todo.txt", "")
            if page.name == "Send-a-file-to-a-customer.md":
                program("-m", "django", "startproject", "config", ".")
                program("manage.py", "startapp", "billing")
            try:
                run_page(page, app=f"http://127.0.0.1:{port}", web=f"http://127.0.0.1:{website.server_port}")
                after.get(page.name, lambda: None)()
            finally:
                os.chdir(before)
    if len(wanted) == len(PAGES) or "claims" in wanted:
        clean()
        root.create_bucket(name="statements")
        check_claims()


if __name__ == "__main__":
    main()
