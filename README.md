# noglobe for Python

[noglobe](https://noglobe.io) is open-source object storage for your own servers, with an
S3-compatible API and a web console. With this library an application stores files, gives
people links to them that end by themselves, and administers the storage.

Python 3.9 or newer. No dependencies, type hints are included.

```sh
pip install noglobe
```

## Send a file to a customer

Store a statement for 90 days and mail a link that works for 30:

```python
import os
from datetime import timedelta

from noglobe import NoglobeClient

storage = NoglobeClient(
    endpoint="https://files.example.com",
    access_key=os.environ["NOGLOBE_ACCESS_KEY"],
    secret_key=os.environ["NOGLOBE_SECRET_KEY"],
)

storage.upload("statements", "2026/12/customer-1842.pdf", pdf, expires_in=timedelta(days=90))

link = storage.create_link(
    "statements",
    "2026/12/customer-1842.pdf",
    timedelta(days=30),
    download_as="Statement December 2026.pdf",
)
# Put the link into the mail. It opens without an account or a password.
```

Files are private: only this link opens this one file, as often as the customer likes. After
30 days the link ends, after 90 days the server deletes the file. Whoever has the link can open
it, so send it only to the customer; to end it earlier, delete the file or disable the key.

Create the key in the console under **Access keys**, with a policy that allows only what the
application does:

```json
{ "Version": "2012-10-17",
  "Statement": [{ "Effect": "Allow", "Action": ["s3:PutObject", "s3:GetObject"], "Resource": "arn:aws:s3:::statements/*" }] }
```

## Files

```python
storage.upload_file("photos", "cat.jpg", "/tmp/cat.jpg")
storage.download_file("photos", "cat.jpg", "/tmp/copy.jpg")

with storage.download("notes", "todo.txt") as content:
    text = content.read().decode()
info = storage.get_info("notes", "todo.txt")
print(info.size, info.expires_at)
if storage.exists("notes", "old.txt"):
    storage.delete("notes", "old.txt")

for file in storage.list("photos", "2026/"):
    print(file.key, file.size)

# A browser can send a file directly: fetch(address, { method: "PUT", body: file })
address = storage.create_upload_link("photos", "from-browser.jpg", timedelta(minutes=10))
```

`upload` takes text, bytes, or a file opened in binary mode; a stream that cannot seek also
needs its `size`. Options: `content_type`, `metadata`, `expires_in`, `overwrite=False`. Lengths
of time are a `timedelta` or seconds. One upload is at most 5 GiB; for larger files use an S3
SDK with the same address and key.

## Administration

```python
from noglobe import NoglobeAdmin

admin = NoglobeAdmin("https://console.example.com", access_key, secret_key)

admin.create_bucket(name="statements")
admin.create_user(name="billing", policies=["ReadOnly"])
key = admin.create_access_key("billing", description="billing job")
print(key["access_key_id"])
```

Names in the path come first, everything else by keyword; answers are dictionaries. For users,
keys, policies and the cluster the access key needs a policy of its own that allows the `iam:`
or `admin:` actions.

## Good to know

- There is nothing to open or close: each request is signed with the access key. Keep the
  secret key on the server, never in a web page. One object can be used by many threads.
- Failures raise a `NoglobeError` with `status`, a stable `code` such as `NoSuchKey` or
  `AccessDenied`, and a `request_id` to find it in the server's log. Without a connection it is
  an `OSError`, such as `ConnectionError`.
- Broken connections and overloaded servers are tried again, up to three times.
- If people reach the storage under another address than the application, give it as
  `public_endpoint`: it is used in links.
- If the certificate of the server comes from a private authority, give the authority's
  certificate as `ca_file="/etc/ssl/my-ca.pem"`. It is trusted besides those of the system;
  checking certificates cannot be switched off.

## More

- [Using noglobe from applications](https://noglobe.io/docs/clients.html)
- [All calls of the management API](https://noglobe.io/docs/api-reference.html)
- [Start a server](https://noglobe.io/docs/quick-start.html) to try it

Version 0.5 of the library needs noglobe 0.5. The API may still change until noglobe 1.0.

## Licence

[Apache-2.0](https://github.com/noglobeio/noglobe-python/blob/main/LICENSE). The code is written in the
[noglobe repository](https://github.com/noglobeio/noglobe/tree/main/clients); please open
issues and pull requests there.
