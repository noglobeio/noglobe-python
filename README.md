# noglobe client for Python

[noglobe](https://noglobe.io) is open-source object storage for your own servers, with an
S3-compatible API and a web console. This library is for its management API: buckets,
users, access keys, policies, replication, the cluster. It covers everything the console
can do.

## Install

Python 3.9 or newer. No dependencies.

```sh
pip install noglobe
```

## Example

```python
import os
import boto3
from noglobe import Noglobe

c = Noglobe("https://storage.example.com")
c.login("admin", os.environ["PASSWORD"], totp_secret=os.environ["TOTP_SECRET"])

c.create_bucket(name="photos")
c.create_user(name="website", policies=["ReadOnly"])
key = c.create_key("website", description="web server")
s3 = boto3.client("s3", **c.s3_options(key))

c.logout()
```

Applications that store objects should use boto3; `s3_options()` returns the settings
for it.

## Good to know

- Every call of the [console API](https://github.com/noglobeio/noglobe/blob/main/docs/wiki/Console-API.md)
  has a method: names in the path come first, everything else by keyword.
- Failures raise a `NoglobeError` with `status` and a stable `code` such as
  `AccessDenied`.
- `get_object` returns a readable response; use it with `with`.

The calls are generated: `node clients/generate.mjs` in the noglobe repository.

## More

- [Using noglobe from applications](https://noglobe.io/docs/clients.html)
- [The management API](https://noglobe.io/docs/console-api.html) and
  [all of its calls](https://noglobe.io/docs/api-reference.html)
- [Start a server](https://noglobe.io/docs/quick-start.html) to try it

The version of the library follows its own count; it works with noglobe 0.4. The API may
still change until noglobe 1.0.

## Licence

[Apache-2.0](https://github.com/noglobeio/noglobe-python/blob/main/LICENSE). The code is written in the
[noglobe repository](https://github.com/noglobeio/noglobe/tree/main/clients); please open
issues and pull requests there.
