# noglobe for Python

[![PyPI](https://img.shields.io/pypi/v/noglobe)](https://pypi.org/project/noglobe/)
[![Licence](https://img.shields.io/pypi/l/noglobe)](https://github.com/noglobeio/noglobe-python/blob/main/LICENSE)

[noglobe](https://noglobe.io) is open-source storage for files on your own servers, with an
S3-compatible API and a web console. With this library a Python program stores files, gives people
links to them that end by themselves, and administers the storage.

```sh
pip install noglobe
```

Python 3.9 or newer, noglobe 0.5 or newer. No other packages, type hints are included.

[Send a file](#send-a-file-to-a-customer) · [The key](#the-key) · [Files](#files) · [Links](#links) ·
[Administration](#administration) · [Errors](#errors) · [Configuration](#configuration) ·
[Documentation](#documentation)

## Send a file to a customer

A company mails its customers a link to a statement. The link works for 30 days, and the server deletes
the file after 90:

```python
import os
from datetime import timedelta

from noglobe import NoglobeClient

storage = NoglobeClient(
    endpoint="https://files.example.com",
    access_key=os.environ["NOGLOBE_ACCESS_KEY"],
    secret_key=os.environ["NOGLOBE_SECRET_KEY"],
)

storage.upload_file("statements", "2026/12/customer-1842.pdf", "statement.pdf", expires_in=timedelta(days=90))

link = storage.create_link(
    "statements",
    "2026/12/customer-1842.pdf",
    timedelta(days=30),
    download_as="Statement December 2026.pdf",
)
print(link)  # put it into the mail
```

The customer needs no account. The bucket stays private: the link opens this one file and nothing else.
Whoever has the link can open it, so send it only to the customer. To end it earlier, delete the file.

The whole case, with the mail, errors and repeated jobs, for Django, FastAPI and a scheduled script:
[Send a file to a customer](https://github.com/noglobeio/noglobe-python/blob/main/docs/wiki/Send-a-file-to-a-customer.md).

## The key

A program does not sign in. It has an access key and signs each request with it. In the console, open the
bucket and choose **Connect an application**: this makes a key for this bucket only. For the program
above, its policy is

```json
{ "Version": "2012-10-17",
  "Statement": [{ "Effect": "Allow", "Action": ["s3:PutObject", "s3:GetObject"], "Resource": "arn:aws:s3:::statements/*" }] }
```

Keep the secret key on the server, never in a web page or in the source code.

## Files

```python
from datetime import timedelta

storage.upload("notes", "todo.txt", "Buy paper")  # text, bytes or a file opened with "rb"
storage.upload("notes", "code.txt", "4711", expires_in=timedelta(minutes=10), metadata={"case": "17"})

with storage.download("notes", "todo.txt") as content:
    print(content.read().decode())  # Buy paper
storage.download_file("notes", "todo.txt", "copy.txt")

info = storage.get_info("notes", "todo.txt")
print(info.size, info.content_type)  # 9 text/plain; charset=utf-8

for file in storage.list("notes"):
    print(file.key, file.size)

if storage.exists("notes", "todo.txt"):
    storage.delete("notes", "todo.txt")
```

To list and to delete, the key also needs `s3:ListBucket` and `s3:DeleteObject`.

| Method | Does |
|---|---|
| `upload(bucket, key, data, *, content_type, metadata, expires_in, overwrite, size)` | stores text, bytes or a binary stream |
| `upload_file(bucket, key, path, *, content_type, metadata, expires_in, overwrite)` | stores a file from the disk |
| `download(bucket, key)` | the content as a stream, for `with` |
| `download_file(bucket, key, path)` | saves into a file, which appears only when it is complete |
| `get_info(bucket, key)` | size, type, dates and metadata |
| `exists(bucket, key)` | `True` or `False` |
| `list(bucket, prefix="")` | every file whose key begins with the prefix |
| `delete(bucket, key)` | deletes; also succeeds if there is nothing |
| `create_link(bucket, key, expires_in, *, download_as)` | a link to open the file, up to 366 days |
| `create_upload_link(bucket, key, expires_in)` | a link to upload a file, up to 7 days |

One upload has at most 5 GiB. More: [Files](https://github.com/noglobeio/noglobe-python/blob/main/docs/wiki/Files.md).

## Links

`create_link` is in the first example. The other direction works too: a link that takes a file, for example
from a browser, without a detour through your application:

```python
from datetime import timedelta

address = storage.create_upload_link("photos", "incoming/cat.jpg", timedelta(minutes=10))
# In the browser: await fetch(address, { method: "PUT", body: file })
```

For browsers the bucket needs a rule that allows your web site. How to set it, how to check what was
uploaded, and how to end a link early:
[Links](https://github.com/noglobeio/noglobe-python/blob/main/docs/wiki/Links.md).

## Administration

`NoglobeAdmin` manages buckets, users, access keys, policies and the server:

```python
import os

from noglobe import NoglobeAdmin

admin = NoglobeAdmin(
    endpoint="https://console.example.com",
    access_key=os.environ["NOGLOBE_ADMIN_ACCESS_KEY"],
    secret_key=os.environ["NOGLOBE_ADMIN_SECRET_KEY"],
)

admin.create_bucket(name="invoices")
admin.create_user(name="billing", policies=["ReadWrite"])
key = admin.create_access_key("billing", description="billing job")
print(key["access_key_id"])  # key["secret_key"] is shown only now
```

Its key needs a policy of its own that allows the `iam:` or `admin:` actions. Give it only to programs that
administer. All calls: [Administration](https://github.com/noglobeio/noglobe-python/blob/main/docs/wiki/Administration.md).

## Errors

```python
from noglobe import NoglobeError

try:
    storage.download_file("statements", "2026/12/customer-9999.pdf", "statement.pdf")
except NoglobeError as error:  # the server refused
    print(error.status, error.code)  # 404 NoSuchKey
except OSError as error:  # no connection
    print("try again later:", error)
```

If the key may not list the bucket, the answer for a missing file is `403 AccessDenied` instead. Broken
connections and overloaded servers are tried again, up to three times, where that does no harm. More:
[Errors and retries](https://github.com/noglobeio/noglobe-python/blob/main/docs/wiki/Errors-and-retries.md).

## Configuration

| Option | |
|---|---|
| `endpoint`, `access_key`, `secret_key` | the address of the server and the key |
| `region` | `us-east-1`, unless the server is configured differently |
| `public_endpoint` | the address in links, if people reach the server under another one (only `NoglobeClient`) |
| `ca_file` | the certificate of your own authority as a PEM file, trusted besides those of the system |

Make one object and use it in the whole program, also from many threads. There is nothing to close. Certificates
cannot be left unchecked. More, also about `asyncio` and tests:
[Configuration](https://github.com/noglobeio/noglobe-python/blob/main/docs/wiki/Configuration.md).

## Versions

Version 0.5 of the library needs noglobe 0.5. It was tested with Python 3.9, 3.12 and 3.15 on macOS; Linux
and Windows have not been tested yet. The API may still change until noglobe 1.0. If you come from version
0.4, which had `login`, read
[Upgrading from 0.4](https://github.com/noglobeio/noglobe-python/blob/main/docs/wiki/Upgrading-from-0.4.md).

## Documentation

- [Home](https://github.com/noglobeio/noglobe-python/blob/main/docs/wiki/Home.md)
- [Getting started](https://github.com/noglobeio/noglobe-python/blob/main/docs/wiki/Getting-started.md): install, bucket, key, first program
- [Send a file to a customer](https://github.com/noglobeio/noglobe-python/blob/main/docs/wiki/Send-a-file-to-a-customer.md): Django, FastAPI, scheduled script
- [Files](https://github.com/noglobeio/noglobe-python/blob/main/docs/wiki/Files.md)
- [Links](https://github.com/noglobeio/noglobe-python/blob/main/docs/wiki/Links.md)
- [Administration](https://github.com/noglobeio/noglobe-python/blob/main/docs/wiki/Administration.md)
- [Errors and retries](https://github.com/noglobeio/noglobe-python/blob/main/docs/wiki/Errors-and-retries.md)
- [Configuration](https://github.com/noglobeio/noglobe-python/blob/main/docs/wiki/Configuration.md)
- [Upgrading from 0.4](https://github.com/noglobeio/noglobe-python/blob/main/docs/wiki/Upgrading-from-0.4.md)
- About the server: [quick start](https://noglobe.io/docs/quick-start.html), [programs and S3 tools](https://noglobe.io/docs/clients.html), [reference of the management API](https://noglobe.io/docs/api-reference.html)

## Contributing

This repository is a copy. The library is written in the
[noglobe repository](https://github.com/noglobeio/noglobe/tree/main/clients), in the folder
`clients/python`; please open issues and pull requests there.

## Licence

[Apache-2.0](https://github.com/noglobeio/noglobe-python/blob/main/LICENSE)
