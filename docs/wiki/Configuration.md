# Configuration

- [All options](#all-options)
- [Where the keys come from](#where-the-keys-come-from)
- [Certificates of your own authority](#certificates-of-your-own-authority)
- [Proxies](#proxies)
- [One object for the whole program](#one-object-for-the-whole-program)
- [Threads and async](#threads-and-async)
- [Several processes](#several-processes)
- [Testing your application](#testing-your-application)

## All options

```text
NoglobeClient(endpoint, access_key, secret_key, *, region="us-east-1", public_endpoint=None, ca_file=None)
NoglobeAdmin(endpoint, access_key, secret_key, *, region="us-east-1", ca_file=None)
```

| Option | |
|---|---|
| `endpoint` | The address of the server: `http://` or `https://`, a host, and a port if it is not the usual one. No path. `NoglobeClient` needs the address of the S3 API and `NoglobeAdmin` that of the console. On most servers both are the same |
| `access_key`, `secret_key` | The two parts of the access key |
| `region` | A name that is part of the signature. It must be the same as in the [configuration of the server](https://noglobe.io/docs/configuration.html#s3), which is `us-east-1` unless somebody changed it |
| `public_endpoint` | The address in links, if people reach the server under another one. See [Links](Links.md#another-address-in-links) |
| `ca_file` | A PEM file with the certificate of [your own authority](#certificates-of-your-own-authority) |

A wrong address or an empty key is a `ValueError` when the object is made. Whether the key is right is
only seen at the first request. The library reads no configuration file and no environment variables by
itself.

## Where the keys come from

Keep them out of the source code. The examples read environment variables:

```python
import os

from noglobe import NoglobeClient

storage = NoglobeClient(
    endpoint="https://files.example.com",
    access_key=os.environ["NOGLOBE_ACCESS_KEY"],
    secret_key=os.environ["NOGLOBE_SECRET_KEY"],
)
print(storage)  # NoglobeClient(endpoint='https://files.example.com', region='us-east-1')
```

As you see, the keys are not shown when the object is printed or logged.

Give each application a key of its own, with a policy for only what it does. Then you can disable one
without stopping the others. To change a key, make a second one, give it to the application, wait until
the links made with the old one have ended, and then delete the old one.

## Certificates of your own authority

If the certificate of your server comes from an authority of your company, Python does not know it, and
every request ends with an `SSLCertVerificationError`. Give the certificate of the authority as a PEM
file:

```python
import os

from noglobe import NoglobeClient

storage = NoglobeClient(
    endpoint="https://files.example.com",
    access_key=os.environ["NOGLOBE_ACCESS_KEY"],
    secret_key=os.environ["NOGLOBE_SECRET_KEY"],
    ca_file="/etc/ssl/my-ca.pem",
)
```

It is trusted besides those that the system knows. Checking certificates cannot be switched off. If
the file is missing, there is a `FileNotFoundError` when the object is made.

Python 3.13 and newer check more strictly. They refuse certificates that lack usual fields, with a
message such as `Missing Authority Key Identifier`. The remedy is a new certificate for the server.

## Proxies

The library connects directly. It does not use a proxy for outgoing connections, and ignores the
variables `HTTP_PROXY` and `HTTPS_PROXY`. If the storage can only be reached through such a proxy, this
library does not work there.

A proxy **before the server** is common and works, if it passes the `Host` header and the path
unchanged: both are signed. The
[configuration of the server](https://noglobe.io/docs/configuration.html#behind-a-reverse-proxy) shows
how.

## One object for the whole program

Make one `NoglobeClient` when the program starts, and use it everywhere. It has no open connection and
nothing to close. Each request opens a connection and closes it again.

For `https://`, making an object reads the certificates of the system, which takes some milliseconds.
So do not make a new one for each request.

## Threads and async

Many threads can use one object at the same time:

```python
from concurrent.futures import ThreadPoolExecutor

names = [f"photo-{n}.jpg" for n in range(20)]
with ThreadPoolExecutor(max_workers=8) as threads:
    results = list(threads.map(lambda name: storage.upload("photos", name, b"..."), names))
print(len(results))  # 20
```

Only a stream that you give to `upload` belongs to one call at a time.

The methods wait until they are done; there are no `async` ones. In a program with `asyncio`, let them
run in a thread, so that they do not stop everything else:

```python
import asyncio


async def store() -> None:
    result = await asyncio.to_thread(storage.upload, "notes", "async.txt", "hello")
    print(result.expires_at)  # None


asyncio.run(store())
```

`create_link` and `create_upload_link` only calculate and can be called directly. A stream from `download`
must be read in the thread too.

## Several processes

Make the object in each process, instead of sending it from one to another: with `https://` it cannot be
sent, and it would contain the secret key. A server that starts several workers, such as `gunicorn` or
`uvicorn --workers`, needs nothing special.

## Testing your application

Your own tests do not need a server. Give the storage to your functions as an argument, and a stand-in in
the test. This function is to be tested:

```python
# statements.py
from datetime import timedelta

from noglobe import NoglobeClient


def publish(storage: NoglobeClient, customer: int, pdf: bytes) -> str:
    key = f"2026/12/customer-{customer}.pdf"
    storage.upload("statements", key, pdf, expires_in=timedelta(days=90))
    return storage.create_link("statements", key, timedelta(days=30))
```

`create_autospec` makes a stand-in that has the same methods and refuses wrong arguments:

```python
# test_statements.py
import unittest
from datetime import timedelta
from unittest.mock import create_autospec

from noglobe import NoglobeClient, NoglobeError
from statements import publish


class PublishTest(unittest.TestCase):
    def setUp(self):
        self.storage = create_autospec(NoglobeClient, instance=True)

    def test_stores_the_file_and_returns_the_link(self):
        self.storage.create_link.return_value = "https://files.example.com/link"
        self.assertEqual(publish(self.storage, 1842, b"%PDF"), "https://files.example.com/link")
        self.storage.upload.assert_called_once_with(
            "statements", "2026/12/customer-1842.pdf", b"%PDF", expires_in=timedelta(days=90)
        )

    def test_makes_no_link_if_the_upload_fails(self):
        self.storage.upload.side_effect = NoglobeError(503, "SlowDown", "busy")
        with self.assertRaises(NoglobeError):
            publish(self.storage, 1842, b"%PDF")
        self.storage.create_link.assert_not_called()


if __name__ == "__main__":
    unittest.main()
```

To test links without a server, a real `NoglobeClient` with invented keys is enough: `create_link` asks
nobody.

A few tests should run against a real server, because a stand-in does not know whether the policy of your
key is right. Start one for the tests as in the [quick start](https://noglobe.io/docs/quick-start.html),
with a bucket and a key of its own, and never use the one with your real files.
