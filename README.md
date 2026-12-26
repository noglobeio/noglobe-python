# noglobe client for Python

For the management API of [noglobe](https://noglobe.io): users, policies, keys,
buckets. No dependencies; Python 3.9 or newer.

Applications that store objects should use boto3; `s3_options()` returns the
settings for it.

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

- Every call of the [console API](https://github.com/noglobeio/noglobe/blob/main/docs/wiki/Console-API.md)
  has a method: names in the path come first, everything else by keyword.
- Failures raise a `NoglobeError` with `status` and a stable `code` such as
  `AccessDenied`.
- `get_object` returns a readable response; use it with `with`.

The calls are generated: `node clients/generate.mjs` in the noglobe repository.
