# noglobe for Python

[noglobe](https://noglobe.io) is storage for files on your own servers. It keeps files in
**buckets**: named places, each with its own rules about who may read and write. A file in a
bucket has a **key**, which is its name and may contain slashes, such as
`2026/12/customer-1842.pdf`.

This library is for programs in Python that

- store files and read them again,
- give people links to single files, which end by themselves,
- let the server delete files after a time,
- administer the storage: buckets, users, access keys, policies.

A program does not sign in. It has an **access key**, made of two parts: the access key itself,
which is a kind of name, and the secret key. The library signs each request with them.

## What it needs

- Python 3.9 or newer. No other packages.
- A noglobe server of version 0.5 or newer. To try it on your own computer, follow the
  [quick start](https://noglobe.io/docs/quick-start.html).

```sh
pip install noglobe
```

## The shortest useful program

It stores a PDF for 90 days and prints a link to it that works for 30:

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
print(storage.create_link("statements", "2026/12/customer-1842.pdf", timedelta(days=30)))
```

Whoever has the link can open this one file, without an account. Everything else stays private.

## The pages

| Page | What is in it |
|---|---|
| [Getting started](Getting-started.md) | Install, make a bucket and a key, the first program step by step |
| [Send a file to a customer](Send-a-file-to-a-customer.md) | The whole case with Django, with FastAPI and as a scheduled script |
| [Files](Files.md) | Every method for files, with its options, results and errors |
| [Links](Links.md) | Links to download and to upload, also from a browser, and how to end them |
| [Administration](Administration.md) | Buckets, users, keys and policies; a table of all calls |
| [Errors and retries](Errors-and-retries.md) | What can go wrong, what the library repeats by itself |
| [Configuration](Configuration.md) | All options, own certificates, threads and async, testing your application |
| [Upgrading from 0.4](Upgrading-from-0.4.md) | For programs that use `Noglobe(...)` with `login` |

The API may still change until noglobe 1.0. The library is written in the
[noglobe repository](https://github.com/noglobeio/noglobe/tree/main/clients); please open issues
and pull requests there.
