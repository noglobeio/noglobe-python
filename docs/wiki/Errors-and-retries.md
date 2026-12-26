# Errors and retries

- [Three kinds of errors](#three-kinds-of-errors)
- [NoglobeError](#noglobeerror)
- [The usual codes](#the-usual-codes)
- [What the library repeats](#what-the-library-repeats)
- [Repeating by yourself](#repeating-by-yourself)
- [Time limits](#time-limits)
- [Finding a request in the log](#finding-a-request-in-the-log)

## Three kinds of errors

| | Means | What to do |
|---|---|---|
| `ValueError`, `TypeError` | An argument is wrong. Nothing was sent | Correct the program |
| `NoglobeError` | The server answered, and refused | Look at `code` |
| `OSError` | There was no answer: no connection, a broken one, a wrong certificate, a time limit | Try again later |

`ConnectionError`, `TimeoutError`, `ssl.SSLError` and `socket.gaierror` (the name of the server is
unknown) are all an `OSError`. Errors of local files, such as `FileNotFoundError`, are one too.

```python
import os

from noglobe import NoglobeClient, NoglobeError

storage = NoglobeClient(
    endpoint="https://files.example.com",
    access_key=os.environ["NOGLOBE_ACCESS_KEY"],
    secret_key=os.environ["NOGLOBE_SECRET_KEY"],
)

try:
    storage.download_file("statements", "2026/12/customer-9999.pdf", "statement.pdf")
except NoglobeError as error:
    if error.code == "NoSuchKey":
        print("There is no such statement")  # There is no such statement
    else:
        print("The storage refused:", error, error.request_id)
except OSError as error:
    print("The storage cannot be reached:", error)
```

## NoglobeError

| | |
|---|---|
| `status` | the HTTP status, such as `404` |
| `code` | a word that stays the same, such as `NoSuchKey`. Decide by this |
| `message` | an explanation in English for people. It may change |
| `request_id` | finds the request in the [log of the server](#finding-a-request-in-the-log) |

Printed, it looks like `The specified key does not exist (NoSuchKey, HTTP 404)`. It never contains the
secret key.

**`get_info` and `exists`** ask in a way that is answered without an explanation. They only know
`NotFound` (404), `AccessDenied` (403) and `PreconditionFailed` (412); every other status has the code
`Unknown`. If you do not understand such an error, try `download` with the same file: it says more.

## The usual codes

With `NoglobeClient`:

| Code | Status | Cause | Remedy |
|---|---|---|---|
| `NoSuchKey` | 404 | There is no such file, or its time is over | Check the key; capital letters matter |
| `NotFound` | 404 | The same from `get_info`; also if there is no such bucket | |
| `NoSuchBucket` | 404 | There is no such bucket | Create it, or correct the name |
| `AccessDenied` | 403 | The access key may not do this, or it is disabled. Also for a missing file if the key may not list the bucket | Look at its policy; ask the **Policy simulator** in the console |
| `InvalidAccessKeyId` | 403 | The server does not know the access key | Is it the right server? Was the key deleted? |
| `SignatureDoesNotMatch` | 403 | The secret key is wrong, or a proxy changed the `Host` header or the path | Copy the key again; let the proxy pass both unchanged |
| `RequestTimeTooSkewed` | 403 | The clock is more than 15 minutes wrong | Set the clock of the computer automatically |
| `ExpiredToken` | 400 | The access key had an end, and it has passed | Make a new key |
| `AuthorizationHeaderMalformed` | 400 | `region` is not the one of the server | See [Configuration](Configuration.md#all-options) |
| `PreconditionFailed` | 412 | `overwrite=False`, and the key exists | [Not overwriting](Files.md#not-overwriting) |
| `KeyTooLongError` | 400 | The key has more than 1024 bytes | Shorten it |
| `MetadataTooLarge` | 400 | More than 2 KiB of metadata | Shorten it, or store it as a file |
| `EntityTooLarge` | 400 | More than 5 GiB in one upload | [Large files](Files.md#large-files-and-old-versions) |
| `SlowDown` | 503 | Too many uploads at the same time | Repeated by the library; otherwise send fewer at once |
| `InsufficientStorage` | 507 | The disks are full | Make room, or add a disk |
| `InternalError` | 500 | Something went wrong in the server | Look into its log with the `request_id` |

With `NoglobeAdmin`:

| Code | Status | Cause |
|---|---|---|
| `AccessDenied` | 403 | The access key has no [policy of its own](Administration.md#the-key) with the needed action. The message names what is missing |
| `BadRequest` | 400 | A name or a value is not valid. The message says which |
| `MalformedPolicy` | 400 | The policy is not valid. The message has the place |
| `WeakPassword` | 400 | The password is too short or too simple |
| `NoSuchEntity` | 404 | There is no such user, group, policy or key |
| `NoSuchBucket` | 404 | There is no such bucket |
| `EntityAlreadyExists` | 409 | A user or group with this name exists |
| `BucketAlreadyOwnedByYou` | 409 | The bucket exists |
| `BucketNotEmpty` | 409 | Delete the files first, with all their versions |
| `Conflict` | 409 | The thing is still in use, such as a policy that is attached |

A redirect is an error too, with its status 3xx and the code `Unknown`: the library does not follow
it. The `endpoint` is then usually `http://` where it must be `https://`.

## What the library repeats

If the connection fails or breaks, and after the status 500, 502, 503 and 504, the library waits about
0.2 seconds and tries again, then about 0.6 seconds, and then gives up with the last error. That is at
most three attempts. It repeats only what does no harm twice:

| Repeated | Not repeated |
|---|---|
| `upload` and `upload_file` | with `overwrite=False` |
| `upload` of a file or another stream that can seek | a stream that cannot seek |
| `download` and `download_file` until the first byte of the answer | a download that breaks in the middle |
| `get_info`, `exists`, `list`, `delete` | |
| calls of `NoglobeAdmin` that only read | calls of `NoglobeAdmin` that change something |

Other errors are not repeated, because the answer would be the same.

## Repeating by yourself

For jobs that nobody watches, three attempts within a second are not enough when a server restarts. Repeat
the whole step after a longer time. Everything in the left column above can simply be called again:

```python
import time

from noglobe import NoglobeError


def patiently(action, waits=(5, 30, 120)):
    """Calls action again while the storage cannot be reached or is busy."""
    for wait in waits:
        try:
            return action()
        except NoglobeError as error:
            if error.status < 500:
                raise  # the answer will not change
        except OSError:
            pass
        time.sleep(wait)
    return action()


patiently(lambda: storage.upload("statements", "2026/12/customer-1842.pdf", b"%PDF-1.7 ..."))
```

A call of `NoglobeAdmin` that broke off may have been carried out. Ask first, for example with
`get_user`, before you repeat it. If you create something twice, `EntityAlreadyExists` or
`BucketAlreadyOwnedByYou` tells you that it was done.

## Time limits

- 10 seconds to connect.
- 60 seconds without any data in either direction. Then there is a `TimeoutError`.

There is no limit for the whole transfer, so a large file may take hours as long as it moves. The two
limits cannot be changed. With three attempts, a call to a server that does not answer can take some
minutes until it fails. Do not make a person wait for it: use a background job.

## Finding a request in the log

Each answer of the server has a number. It is in `error.request_id` and in the lines that the server
writes about this request. Write it into your own log, and give it to whoever runs the server. It is
no secret.
