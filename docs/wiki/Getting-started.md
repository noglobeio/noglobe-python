# Getting started

At the end of this page a small program has stored a file and made a link to it that you can open
in a browser.

- [1. Install the library](#1-install-the-library)
- [2. Make a bucket and a key](#2-make-a-bucket-and-a-key)
- [3. Give the key to the program](#3-give-the-key-to-the-program)
- [4. The first program](#4-the-first-program)
- [5. What happens in it](#5-what-happens-in-it)
- [If it does not work](#if-it-does-not-work)

You need a running noglobe server and an account for its console. The
[quick start](https://noglobe.io/docs/quick-start.html) starts one on your own computer in a few
minutes; its address is then `http://localhost:9000`.

## 1. Install the library

```sh
python3 -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install noglobe
```

## 2. Make a bucket and a key

1. Open the console in a browser and sign in.
2. Open **Buckets** and create a bucket with the name `statements`. It is private: nobody can
   read it without a key or a link.
3. Open the bucket and choose **Connect an application**. Give the application a name, for
   example `statement mailer`. Leave **Store files** and **Read files and create links to them**
   selected, and choose **Create key**.
4. The console shows the **Access key** and the **Secret key**. Copy both now: the secret key is
   shown only once.

This key works for this one bucket only. The button is there if your account may create keys;
otherwise ask an administrator.

## 3. Give the key to the program

Keep keys out of the source code. Here they come from the environment:

```sh
export NOGLOBE_ACCESS_KEY="the access key"
export NOGLOBE_SECRET_KEY="the secret key"
```

## 4. The first program

Save this as `first.py`, with the address of your server as `endpoint`:

```python
# first.py
import os
from datetime import timedelta

from noglobe import NoglobeClient

storage = NoglobeClient(
    endpoint="https://files.example.com",
    access_key=os.environ["NOGLOBE_ACCESS_KEY"],
    secret_key=os.environ["NOGLOBE_SECRET_KEY"],
)

result = storage.upload("statements", "hello.txt", "Hello from Python", expires_in=timedelta(days=1))
print("Stored. The server deletes it at", result.expires_at)

with storage.download("statements", "hello.txt") as content:
    print("Read again:", content.read().decode())

print("Open this in a browser within an hour:")
print(storage.create_link("statements", "hello.txt", timedelta(hours=1)))
```

```sh
python first.py
```

It prints something like this, with another time and a longer link:

```text
Stored. The server deletes it at 2026-12-27 09:30:00+00:00
Read again: Hello from Python
Open this in a browser within an hour:
https://files.example.com/statements/hello.txt?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Credential=…
```

The browser shows `Hello from Python`, without asking for an account.

## 5. What happens in it

- `NoglobeClient(...)` keeps the address and the key. It does not connect yet, so a wrong key is
  noticed at the first request. Make one object and use it everywhere; there is nothing to close.
- `upload` stores the text under the key `hello.txt`. When it returns, the file is safely on the
  disk of the server. With `expires_in` the server deletes it after that time.
- `download` gives a stream, like `open(..., "rb")`. The `with` closes the connection.
- `create_link` calculates the link on your computer, without asking the server. That is why it is
  fast, and why it does not notice if the file does not exist.

Next: [send a file to a customer](Send-a-file-to-a-customer.md), or read about
[files](Files.md) and [links](Links.md) in detail.

## If it does not work

| What you see | What to check |
|---|---|
| `KeyError: 'NOGLOBE_ACCESS_KEY'` | The variables of step 3 are not set in this terminal |
| `ValueError: endpoint must be like https://files.example.com` | The address needs `http://` or `https://` and has no path after the host |
| `ConnectionRefusedError`, `TimeoutError`, `socket.gaierror` | Nothing answers at this address. Is the server running, is the port right, is there a firewall? |
| `SSLError ... WRONG_VERSION_NUMBER` | The address begins with `https://`, but the server speaks `http://` at this port |
| `SSLCertVerificationError` | The certificate comes from an authority that Python does not know. See [own certificates](Configuration.md#certificates-of-your-own-authority) |
| `NoglobeError ... InvalidAccessKeyId` | The access key is wrong, or belongs to another server |
| `NoglobeError ... SignatureDoesNotMatch` | The secret key is wrong. If it is right: a proxy before the server changes the host name or the path |
| `NoglobeError ... AccessDenied` | The key may not do this. This is also the answer for a missing file if the key may not list the bucket |
| `NoglobeError ... NoSuchBucket` | There is no bucket with this name |
| `NoglobeError ... RequestTimeTooSkewed` | The clock of your computer is more than 15 minutes wrong |

All errors are on the page [Errors and retries](Errors-and-retries.md).
