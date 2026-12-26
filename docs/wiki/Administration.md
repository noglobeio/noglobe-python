# Administration

`NoglobeAdmin` does what an administrator does in the console: buckets, users, groups, access keys,
policies, settings. Use it for scripts that set up a server, or for an application that makes a bucket
for each of its own customers. An application that only stores files does not need it.

- [The key](#the-key)
- [How the calls work](#how-the-calls-work)
- [Make a bucket](#make-a-bucket)
- [Give an application its key](#give-an-application-its-key)
- [Users, groups and policies](#users-groups-and-policies)
- [Rules that delete by themselves](#rules-that-delete-by-themselves)
- [Keep old versions](#keep-old-versions)
- [Delete many files](#delete-many-files)
- [Change or disable a key](#change-or-disable-a-key)
- [All calls](#all-calls)
- [Calls without a method](#calls-without-a-method)

## The key

For buckets, a key may do here what its policy allows for files too, such as `s3:CreateBucket`. For
everything that concerns people, keys or the server, it needs a **policy of its own** that names
actions beginning with `iam:` or `admin:`. A personal key never has these rights, not even that of
root.

1. In the console, make a user for the job under **Users**, for example `provisioning`. Attach the
   policies that the job needs, such as `IamAdmin` and `ReadWrite`. A key can never do more than the user
   it belongs to.
2. Open the user and choose **Create access key**.
3. As **Type** choose **Service account — restricted by its own policy**, and enter the policy. This one
   is enough for all examples on this page:

```json
{ "Version": "2012-10-17",
  "Statement": [{ "Effect": "Allow", "Action": ["s3:*", "iam:*"], "Resource": "*" }] }
```

Take only the actions that you need. Whoever has this key can open every file and make new users, so
store it like the password of an administrator, and let it end after some time. It cannot change the user it
belongs to, and it cannot give others more than it may do itself.

[Users and policies](https://noglobe.io/docs/users-and-policies.html) explains how policies are written.

## How the calls work

```python
import os

from noglobe import NoglobeAdmin

admin = NoglobeAdmin(
    endpoint="https://console.example.com",
    access_key=os.environ["NOGLOBE_ADMIN_ACCESS_KEY"],
    secret_key=os.environ["NOGLOBE_ADMIN_SECRET_KEY"],
)

for bucket in admin.list_buckets()["buckets"]:
    print(bucket["name"], bucket["objects"], bucket["bytes"])
```

- `endpoint` is the address of the console. On most servers it is the same as for files.
- The thing that a call is about comes first: `admin.get_user("anna")`. Everything else is given by name:
  `admin.create_user(name="anna")`.
- Answers are dictionaries, as the server sends them. Times are seconds since 1970; make a `datetime` of
  them with `datetime.fromtimestamp(seconds, timezone.utc)`.
- If the server refuses, there is a `NoglobeError`; see [the codes](Errors-and-retries.md#the-usual-codes).
- Policies are JSON as text, therefore the `json.dumps` in the examples.

`admin` in the next examples is this object.

## Make a bucket

```python
from noglobe import NoglobeError

try:
    admin.create_bucket(name="statements")
except NoglobeError as error:
    if error.code != "BucketAlreadyOwnedByYou":  # so the script can run again
        raise
```

Optional: `versioning=True` keeps old versions, `encryption=True` encrypts new files on the disk, and
`object_lock=True` allows files that nobody can delete before a date. Object lock cannot be switched off
again.

`admin.delete_bucket("statements")` deletes a bucket that is empty.

## Give an application its key

The application gets a user without a password and a key that can only store and read in one bucket:

```python
import json

policy = {
    "Version": "2012-10-17",
    "Statement": [
        {
            "Effect": "Allow",
            "Action": ["s3:PutObject", "s3:GetObject"],
            "Resource": "arn:aws:s3:::statements/*",
        }
    ],
}

admin.create_user(name="statement-mailer", policies=["ReadWrite"])
key = admin.create_access_key(
    "statement-mailer",
    description="statement mailer",
    policy=json.dumps(policy),
    expires_in_days=365,
)
print(key["access_key_id"])
# key["secret_key"] is shown only now. Write it to where the application reads it.
```

The key may do what the user may do **and** the policy of the key allows, so here: store and read in
`statements`. If the application must also list or delete, add `s3:DeleteObject`, and a second statement
with `s3:ListBucket` for `arn:aws:s3:::statements`; see [the table](Files.md#files).

Without `policy` you make a personal key, which may do everything that its user may do with files. Without
`expires_in_days` it works until you disable it. When a key ends, all links that were made with it end too.

## Users, groups and policies

A policy is a list of what is allowed. It is attached to users, or to a group and so to all of its
members:

```python
import json

document = json.dumps(
    {
        "Version": "2012-10-17",
        "Statement": [
            {"Effect": "Allow", "Action": "s3:ListBucket", "Resource": "arn:aws:s3:::statements"},
            {"Effect": "Allow", "Action": "s3:GetObject", "Resource": "arn:aws:s3:::statements/*"},
        ],
    }
)
print(admin.validate_policy(document=document)["valid"])  # True

admin.set_policy(name="read-statements", document=document)
admin.create_group(name="support")
admin.attach_group_policy("support", policy="read-statements")
admin.create_user(name="anna", password="seven green boats at sea")
admin.add_group_member("support", user="anna")

answer = admin.simulate_policy(
    user="anna", action="s3:DeleteObject", resource="arn:aws:s3:::statements/2026/12/customer-1842.pdf"
)
print(answer["allowed"])  # False
```

`set_policy` makes a policy or replaces it. `simulate_policy` asks whether a user may do something, without
trying it. To sign in to the console, a user also needs a policy with `console:Login`, such as the built-in
`ReadOnly`.

Remove things in the opposite order. A policy that is still attached cannot be deleted:

```python
admin.delete_user("anna")
admin.detach_group_policy("support", "read-statements")
admin.delete_group("support")
admin.delete_policy("read-statements")
```

## Rules that delete by themselves

If a program knows at the upload how long it needs a file, use
[`expires_in`](Files.md#files-that-end-by-themselves). For everything under a prefix there are lifecycle
rules, which the server applies once a day:

```python
admin.set_bucket_lifecycle(
    "photos",
    rules=[
        {"id": "nobody took it", "enabled": True, "prefix": "incoming/", "expire_days": 1},
        {"id": "unfinished uploads", "enabled": True, "prefix": "", "abort_days": 7},
    ],
)
```

**`set_…` replaces everything.** To add a rule, read the old ones first with `get_bucket_lifecycle`. An empty
list removes all. The same is true for `set_bucket_tags`, `set_bucket_cors`, `set_bucket_notifications` and
`set_bucket_replication`.

## Keep old versions

With versioning, replacing or deleting a file keeps the old content:

```python
admin.set_bucket_versioning("notes", enabled=True)
# … after the file was replaced:
versions = admin.list_object_versions("notes", key="todo.txt")["versions"]
print(versions[0]["latest"])  # True
if len(versions) > 1:
    admin.change_object_version("notes", key="todo.txt", id_=versions[1]["id"], action="restore")
```

The newest version is first. `action="delete"` deletes a version for good. Old versions take up space; the
lifecycle field `noncurrent_days` removes them after some time.

Some arguments are called `id_` with a line at the end, because `id` already has a meaning in Python.

## Delete many files

Up to 1000 keys in one call, or a whole folder. The prefix must end with `/`:

```python
admin.delete_objects("notes", keys=["old-1.txt", "old-2.txt"])

more = True
while more:
    more = admin.delete_objects("notes", prefix="drafts/")["more"]
```

## Change or disable a key

```python
for key in admin.list_user_access_keys("statement-mailer")["access_keys"]:
    print(key["access_key_id"], key["status"], key["description"])
    admin.set_access_key_status(key["access_key_id"], status="inactive")
```

A disabled key can be enabled again with `status="active"`; `delete_access_key` is final. Both end all
links that were made with it. To replace a key without an interruption, make the new one first, give it to
the application, and disable the old one when its links have ended.

## All calls

In the table, `*` separates what is given by position from what is given by name. Arguments with `?` are
optional. The fields of the answers are in the
[reference of the management API](https://noglobe.io/docs/api-reference.html), and your editor shows the
types of the arguments.

### Buckets

| Call | Does |
|---|---|
| `list_buckets()` | List buckets. |
| `create_bucket(*, name, versioning?, object_lock?, encryption?)` | Create a bucket. |
| `get_bucket(bucket)` | Details of a bucket. |
| `delete_bucket(bucket)` | Delete an empty bucket. |
| `get_bucket_policy(bucket)` | Read the bucket policy. |
| `set_bucket_policy(bucket, *, document)` | Replace the bucket policy. |
| `delete_bucket_policy(bucket)` | Remove the bucket policy. |
| `set_bucket_versioning(bucket, *, enabled)` | Turn versioning on or suspend it. |
| `set_bucket_encryption(bucket, *, enabled)` | Encrypt new objects on disk. |
| `set_bucket_object_lock(bucket, *, default)` | Turn object lock on, or change the default retention. |
| `get_bucket_lifecycle(bucket)` | Read the lifecycle rules. |
| `set_bucket_lifecycle(bucket, *, rules)` | Replace the lifecycle rules; an empty list removes them. |
| `set_bucket_tags(bucket, *, tags)` | Replace the tags of a bucket. |
| `set_bucket_cors(bucket, *, rules)` | Replace the rules for web pages of other origins; an empty list removes them. |

### Files and versions

| Call | Does |
|---|---|
| `set_object_tags(bucket, *, key, tags)` | Replace the tags of an object. |
| `list_object_versions(bucket, *, key)` | Versions of one object, newest first. |
| `change_object_version(bucket, *, key, id_, action)` | Make a version the current one, or delete it for good. |
| `list_deleted_objects(bucket, *, prefix?, after?)` | Objects hidden by a delete marker. |
| `restore_deleted_object(bucket, *, key, id_)` | Bring a deleted object back. |
| `delete_objects(bucket, *, keys?, prefix?)` | Delete up to 1000 keys, or a folder: repeat it while more is true. |
| `list_unfinished_uploads(bucket)` | Unfinished multipart uploads. |
| `abort_upload(bucket, *, key, id_)` | Abort a multipart upload. |

### Sharing in the console

| Call | Does |
|---|---|
| `get_sharing(bucket, *, key?)` | What people without an account can read. |
| `set_public_access(bucket, *, path, public)` | Make an object, a folder or the bucket public or private. |
| `create_share_link(bucket, *, key, seconds, download)` | Create a link to an object. |
| `delete_share_link(bucket, *, id_)` | End a link. |

### Notifications and replication

| Call | Does |
|---|---|
| `get_bucket_notifications(bucket)` | Read the notification rules and what waits to be sent. |
| `set_bucket_notifications(bucket, *, rules)` | Replace the notification rules; the field queue is ignored. |
| `get_bucket_replication(bucket)` | Read the replication rules and what waits to be sent. |
| `set_bucket_replication(bucket, *, rules)` | Replace the replication rules; the field queue is ignored. |
| `sync_bucket_replication(bucket, *, id_)` | Copy all objects again that the other side does not have. |
| `list_targets()` | List web hooks and S3 servers. |
| `create_target(*, name, kind, url, region?, access_key?, secret?, ca?)` | Add a web hook or an S3 server. |
| `update_target(target, *, kind, url, region?, access_key?, secret?, ca?)` | Change a target. |
| `delete_target(target)` | Remove a target that no bucket uses. |
| `test_target(target)` | Try to reach a target with its credentials. |

### Users and groups

| Call | Does |
|---|---|
| `list_users()` | List users. |
| `create_user(*, name, password?, policies?, groups?)` | Create a user. |
| `get_user(user)` | Details of a user. |
| `delete_user(user)` | Delete a user. |
| `set_user_status(user, *, status)` | Enable or disable a user. |
| `set_user_password(user, *, password)` | Set a user's password. |
| `reset_user_mfa(user)` | Remove a user's second factor. |
| `attach_user_policy(user, *, policy)` | Attach a policy. |
| `detach_user_policy(user, policy)` | Detach a policy. |
| `list_groups()` | List groups. |
| `create_group(*, name)` | Create a group. |
| `get_group(group)` | Details of a group. |
| `delete_group(group)` | Delete a group. |
| `add_group_member(group, *, user)` | Add a member. |
| `remove_group_member(group, user)` | Remove a member. |
| `attach_group_policy(group, *, policy)` | Attach a policy. |
| `detach_group_policy(group, policy)` | Detach a policy. |

### Access keys

| Call | Does |
|---|---|
| `list_user_access_keys(user)` | List a user's access keys. |
| `create_access_key(user, *, description?, expires_in_days?, policy?)` | Create an access key or service account. |
| `set_access_key_status(key_id, *, status)` | Enable or disable a key. |
| `delete_access_key(key_id)` | Delete a key. |
| `list_access_keys()` | Every access key. |

### Policies

| Call | Does |
|---|---|
| `list_policies()` | List policies. |
| `set_policy(*, name, document)` | Create or change a policy. |
| `get_policy(policy)` | A policy with its versions. |
| `delete_policy(policy)` | Delete a policy. |
| `validate_policy(*, document)` | Check a document without saving. |
| `get_policy_catalogue()` | Known actions, conditions and operators. |
| `simulate_policy(*, user, action, resource, context?)` | Would this request be allowed? |

### Sessions and single sign-on

| Call | Does |
|---|---|
| `list_user_sessions(user)` | Open sessions of a user. |
| `delete_session(session_id)` | End a session. |
| `list_identity_providers()` | List providers. |
| `create_identity_provider(*, display_name, enabled, issuer, client_id, scopes, username_claim, create_users, id_?, client_secret?, groups_claim?, group_mappings?, default_groups?, remove_client_secret?)` | Add a provider. |
| `get_identity_provider(provider)` | A provider. |
| `update_identity_provider(provider, *, display_name, enabled, issuer, client_id, scopes, username_claim, create_users, id_?, client_secret?, groups_claim?, group_mappings?, default_groups?, remove_client_secret?)` | Change a provider. |
| `delete_identity_provider(provider)` | Remove a provider. |
| `test_identity_provider(*, issuer)` | Read a provider's configuration. |
| `list_sessions()` | Every open session. |

### Server and cluster

| Call | Does |
|---|---|
| `get_security_overview()` | Findings for the security center. |
| `get_system_info()` | Version and disks of this node. |
| `get_cluster()` | Nodes, disks and repairs. |
| `declare_disk_lost(*, disk_id)` | Declare a missing disk lost. |
| `remove_node(node)` | Remove a stopped node. |
| `start_disk_check()` | Check all stored data now. |
| `set_rebalancing(*, running)` | Start or stop moving data to disks and nodes that were added. |

Calls that change something are not repeated by the library if the connection breaks; see
[What the library repeats](Errors-and-retries.md#what-the-library-repeats).

## Calls without a method

A newer server may have calls that this version of the library does not know. `request` sends any of them:

```python
answer = admin.request("GET", "/buckets/notes/versions", query={"key": "todo.txt"})
print(len(answer["versions"]) > 0)  # True
```

`request(method, path, *, query=None, body=None)`: the path is what comes after `/_noglobe/v1` in the
[reference](https://noglobe.io/docs/api-reference.html). Percent-encode names in it with
`urllib.parse.quote(name, safe="")`. `body` is anything that `json.dumps` accepts. The answer is the JSON of
the server, or `None` if it is empty.
