# Upgrading from 0.4

Version 0.4 had one class, `Noglobe`, which signed in like a person: with a name, a password and a
second factor. Version 0.5 has two classes that use an access key. The old class is gone, so programs
must be changed.

- [Why there is no login any more](#why-there-is-no-login-any-more)
- [Step by step](#step-by-step)
- [Before and after](#before-and-after)
- [What behaves differently](#what-behaves-differently)
- [Old and new names](#old-and-new-names)
- [boto3](#boto3)

## Why there is no login any more

- A program had to know the password and the second factor of a person, and could then do everything that
  this person may do. An access key can have only the rights that the program needs.
- A session ended, and the program had to sign in again. A key needs nothing to be renewed.
- Files went through the API of the console. Now they go through the S3 API, which is made for it, and
  the library has links that end by themselves.

## Step by step

1. **Upgrade the server to 0.5 first.** The library of version 0.5 needs it.
2. **Make a key for each program.** If it only works with files, use **Connect an application** on the page
   of the bucket, see [Getting started](Getting-started.md#2-make-a-bucket-and-a-key). If it
   administers something, make a key with a policy of its own, see
   [Administration](Administration.md#the-key).
3. **Give the key to the program** in place of the password and the second factor.
4. **Upgrade the library:** `pip install --upgrade noglobe`.
5. **Change the program:** `Noglobe` becomes `NoglobeClient` for files and `NoglobeAdmin` for everything
   else. Remove `login` and `logout`, and change the names as in [the table](#old-and-new-names).
6. **Read [what behaves differently](#what-behaves-differently)**, above all that an upload now replaces an
   existing file.
7. **Afterwards change the password** that the program knew. If there was a user only for the program, make a
   new one without a password, and delete the old one.

To upgrade later, stay with the old version for now: `pip install "noglobe<0.5"`.

## Before and after

Before:

```python
# version 0.4
import os

from noglobe import Noglobe

c = Noglobe("https://files.example.com")
c.login("admin", os.environ["PASSWORD"], totp_secret=os.environ["TOTP_SECRET"])
c.create_bucket(name="reports")
c.put_object("reports", b"%PDF-1.7 ...", key="2026/12.pdf")
with c.get_object("reports", key="2026/12.pdf") as answer:
    pdf = answer.read()
c.logout()
```

After:

```python
import os

from noglobe import NoglobeAdmin, NoglobeClient

admin = NoglobeAdmin(
    "https://files.example.com",
    os.environ["NOGLOBE_ADMIN_ACCESS_KEY"],
    os.environ["NOGLOBE_ADMIN_SECRET_KEY"],
)
admin.create_bucket(name="reports")

storage = NoglobeClient(
    "https://files.example.com",
    os.environ["NOGLOBE_ACCESS_KEY"],
    os.environ["NOGLOBE_SECRET_KEY"],
)
storage.upload("reports", "2026/12.pdf", b"%PDF-1.7 ...", overwrite=False)
with storage.download("reports", "2026/12.pdf") as content:
    pdf = content.read()
```

## What behaves differently

- **An upload replaces an existing file.** `put_object` refused that unless you wrote `overwrite=True`;
  `upload` does it unless you write `overwrite=False`.
- **The key comes second, the content third:** `upload(bucket, key, data)`.
- **Error codes for files are those of S3.** An existing file is `PreconditionFailed` with status 412
  instead of `ObjectExists` with 409.
- **`list` goes through all files** under a prefix, page by page. `list_objects` gave one level of folders
  and one page.
- **`get_info` returns an object** with `size`, `last_modified` and so on, instead of a dictionary. An
  `etag` now has quotation marks around it.
- **Large files:** `begin_upload`, `upload_part` and `complete_upload` are gone. `upload_file` takes up to
  5 GiB; beyond that use [boto3](#boto3).
- **`timeout` is gone.** The [limits](Errors-and-retries.md#time-limits) are fixed, and only for a
  connection without data. `ca_file` still exists, and now adds to the authorities of the system instead of
  replacing them.
- **One object works with many threads.** The old class did not allow it.

## Old and new names

Names that are not in this table are the same in `NoglobeAdmin`, with the same arguments.

| 0.4: `Noglobe` | 0.5 |
|---|---|
| `Noglobe(address)` | `NoglobeClient(endpoint, access_key, secret_key)` and `NoglobeAdmin(...)` |
| `login`, `logout`, `get_session` | not needed |
| `totp` | not needed |
| `s3_options` | not needed; for boto3 see [below](#boto3) |
| `change_password`, `start_mfa_enrollment`, `finish_mfa_enrollment`, `list_sign_in_providers` | only in the console |
| **Files** | **`NoglobeClient`** |
| `put_object(bucket, data, key=...)` | `upload(bucket, key, data)` |
| `get_object(bucket, key=...)` | `download(bucket, key)` |
| `get_object(..., version=...)` | none: restore the version with `change_object_version`, or use boto3 |
| `get_object_details(bucket, key=...)` | `get_info(bucket, key)` |
| `list_objects(bucket, prefix=...)` | `list(bucket, prefix)` |
| `begin_upload`, `upload_part`, `complete_upload` | `upload_file`, or boto3 above 5 GiB |
| **Administration** | **`NoglobeAdmin`** |
| `put_bucket_policy` | `set_bucket_policy` |
| `put_bucket_lifecycle` | `set_bucket_lifecycle` |
| `put_bucket_tags` | `set_bucket_tags` |
| `put_bucket_cors` | `set_bucket_cors` |
| `put_bucket_notifications` | `set_bucket_notifications` |
| `put_bucket_replication` | `set_bucket_replication` |
| `put_object_tags` | `set_object_tags` |
| `undelete_object` | `restore_deleted_object` |
| `list_uploads` | `list_unfinished_uploads` |
| `set_public` | `set_public_access` |
| `create_link` | `create_share_link`. The new `create_link` of `NoglobeClient` is something else, see [Links](Links.md) |
| `end_link` | `delete_share_link` |
| `put_target` | `update_target` |
| `create_key` | `create_access_key` |
| `set_key_status` | `set_access_key_status` |
| `delete_key` | `delete_access_key` |
| `list_user_keys` | `list_user_access_keys` |
| `list_all_keys` | `list_access_keys` |
| `end_session` | `delete_session` |
| `list_all_sessions` | `list_sessions` |
| `put_policy` | `set_policy` |
| `check_policy` | `validate_policy` |
| `simulate` | `simulate_policy` |
| `put_identity_provider` | `update_identity_provider` |
| `check_disks` | `start_disk_check` |
| `rebalance` | `set_rebalancing` |

## boto3

`s3_options` gave the settings for `boto3`, the S3 library of AWS. It works with the same address and key as
this library, and is needed for files above 5 GiB. These are the settings:

```python
import os

import boto3
from botocore.config import Config

s3 = boto3.client(
    "s3",
    endpoint_url="https://files.example.com",
    region_name="us-east-1",
    aws_access_key_id=os.environ["NOGLOBE_ACCESS_KEY"],
    aws_secret_access_key=os.environ["NOGLOBE_SECRET_KEY"],
    config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
)
s3.upload_file("backup.tar", "reports", "backup.tar")
```

`boto3` sends large files in parts by itself. The key needs `s3:AbortMultipartUpload` too, so that it can
clean up after a broken upload.
