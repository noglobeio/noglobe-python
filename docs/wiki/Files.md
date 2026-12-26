# Files

Every method of `NoglobeClient` for files, except those for [links](Links.md).

- [Upload](#upload): [from memory](#from-memory), [a file](#a-file), [a stream](#a-stream),
  [type](#type), [metadata](#metadata), [files that end by themselves](#files-that-end-by-themselves),
  [not overwriting](#not-overwriting)
- [Download](#download): [as a stream](#as-a-stream), [into a file](#into-a-file)
- [Information about a file](#information-about-a-file)
- [Does a file exist?](#does-a-file-exist)
- [List](#list)
- [Delete](#delete)
- [Large files and old versions](#large-files-and-old-versions)

The examples use this object:

```python
import os

from noglobe import NoglobeClient

storage = NoglobeClient(
    endpoint="https://files.example.com",
    access_key=os.environ["NOGLOBE_ACCESS_KEY"],
    secret_key=os.environ["NOGLOBE_SECRET_KEY"],
)
```

What the access key must be allowed to do:

| Method | Action in the policy | Resource |
|---|---|---|
| `upload`, `upload_file` | `s3:PutObject` | `arn:aws:s3:::BUCKET/*` |
| `download`, `download_file`, `get_info`, `exists` | `s3:GetObject` | `arn:aws:s3:::BUCKET/*` |
| `list` | `s3:ListBucket` | `arn:aws:s3:::BUCKET` |
| `delete` | `s3:DeleteObject` | `arn:aws:s3:::BUCKET/*` |

**A key that may not list** gets `AccessDenied` for a file that does not exist, instead of "not
found". Otherwise somebody could find out which names exist.

**Names.** A bucket has 3 to 63 lower-case letters, digits, `.` and `-`. The key of a file is any
text of 1 to 1024 bytes in UTF-8, with spaces and letters of every language. `/` divides it into
folders in the console; for the storage it is a character like others. Parts that are only `.` or `..`
are refused with a `ValueError`.

Every method raises a `NoglobeError` if the server refuses and an `OSError` if there is no connection.
The errors named below are the ones to expect; [Errors and retries](Errors-and-retries.md) has them all.

## Upload

```text
upload(bucket, key, data, *, content_type=None, metadata=None, expires_in=None,
       overwrite=True, size=None) -> UploadResult
upload_file(bucket, key, path, *, content_type=None, metadata=None, expires_in=None,
            overwrite=True) -> UploadResult
```

| Option | Without it | |
|---|---|---|
| `content_type` | from the ending of the key | [Type](#type) |
| `metadata` | none | [Metadata](#metadata) |
| `expires_in` | the file stays | [Files that end by themselves](#files-that-end-by-themselves) |
| `overwrite` | `True`: an existing file is replaced | [Not overwriting](#not-overwriting) |
| `size` | measured | only for [streams](#a-stream) that cannot seek |

The `UploadResult` has

| | |
|---|---|
| `etag` | a text that changes with the content, with quotation marks around it |
| `version_id` | the number of the version, or `None` if the bucket keeps no versions |
| `expires_at` | when the server deletes the file (`datetime` in UTC), or `None` |

When the method returns, the file is on stable storage and everybody who may read it sees it. An
upload that failed is never visible, and a file that was there before stays as it was.

Errors: `NoSuchBucket`, `AccessDenied`, `KeyTooLongError`, `InsufficientStorage`. Wrong arguments
raise a `ValueError` or `TypeError` before anything is sent.

### From memory

Text is stored as UTF-8. `bytes`, `bytearray` and `memoryview` are stored as they are:

```python
storage.upload("notes", "todo.txt", "Buy paper\n")
result = storage.upload("notes", "numbers.bin", bytes([1, 2, 3]))
print(result.version_id, result.expires_at)  # None None
```

### A file

The file is read in pieces, so it may be larger than the memory. It is read twice: once for its
checksum, once to send it.

```python
storage.upload_file("statements", "2026/12/customer-1842.pdf", "statement.pdf")
```

`path` is a `str` or a `Path`. If the file does not exist, Python's usual `FileNotFoundError` comes.

### A stream

`upload` also takes a file that you opened in binary mode, or anything with a method `read` that
returns bytes. It begins where the stream stands:

```python
import io

report = io.BytesIO()
report.write(b"name,total\nAnna,12\n")
report.seek(0)
storage.upload("notes", "report.csv", report)
```

A stream that cannot go back, such as a pipe or an answer from the web, needs its exact length as
`size`:

```python
import urllib.request

with urllib.request.urlopen("https://www.example.com/cat.jpg") as answer:
    storage.upload("photos", "cat.jpg", answer, size=int(answer.headers["Content-Length"]))
```

If the stream has another length than `size`, there is a `ValueError` and nothing is stored. Such an
upload is not repeated if the connection breaks, because the stream can be read only once.

A file opened in text mode is a `TypeError`: open it with `"rb"`.

### Type

The type tells a browser what a file is, so that it shows a PDF instead of saving it. Without
`content_type` the ending of the key decides:

`pdf`, `txt`, `csv`, `html`, `json`, `xml`, `zip`, `png`, `jpg`, `jpeg`, `gif`, `webp`, `svg`, `mp4`,
`mp3`, `docx`, `xlsx`. Anything else is `application/octet-stream`, which browsers save. Text, CSV and
HTML are marked as UTF-8.

```python
storage.upload("photos", "cat.avif", b"...", content_type="image/avif")
```

### Metadata

Small notes that are stored with a file and come back with [`get_info`](#information-about-a-file):

```python
storage.upload("notes", "contract.txt", "...", metadata={"Department": "sales", "Case": "4711"})
print(storage.get_info("notes", "contract.txt").metadata)  # {'case': '4711', 'department': 'sales'}
```

- Names have letters, digits and `-`, and come back in lower case.
- Values are plain ASCII without spaces at the ends. Anything else is a `ValueError`. For other text use
  `urllib.parse.quote`.
- All of it together has at most 2 KiB, otherwise the error is `MetadataTooLarge`.
- It cannot be changed alone: upload the file again.

### Files that end by themselves

With `expires_in` the server deletes the file after that time. No clean-up job is needed. The time is a
`timedelta` or whole seconds, from 60 seconds to 3650 days:

```python
from datetime import timedelta

result = storage.upload_file(
    "statements", "2026/12/customer-1842.pdf", "statement.pdf", expires_in=timedelta(days=90)
)
print(result.expires_at)  # for example 2027-03-26 09:30:00+00:00
```

An upload under the same key replaces the time too: with a new one, or with none. The time of a file
cannot be changed without uploading it again. If the bucket keeps versions, only this version is
deleted, and older ones stay.

### Not overwriting

With `overwrite=False` the upload fails if the key exists already. If many programs do this at the same
time, exactly one succeeds:

```python
from noglobe import NoglobeError

storage.upload("notes", "invoice-17.txt", "first", overwrite=False)
try:
    storage.upload("notes", "invoice-17.txt", "second", overwrite=False)
except NoglobeError as error:
    if error.code != "PreconditionFailed":
        raise
    print("exists already")  # exists already
```

The library does not repeat such an upload when the connection breaks, because it cannot know whether
the first attempt arrived. If you repeat it yourself, `PreconditionFailed` can also mean that your own
first attempt was successful.

## Download

### As a stream

`download(bucket, key) -> BinaryIO` returns an open stream, like `open(path, "rb")`. Use it with
`with`, so that the connection is closed:

```python
with storage.download("notes", "todo.txt") as content:
    print(content.read())  # b'Buy paper\n'
```

It can be read piece by piece, or given to anything that reads a file:

```python
import csv
import io

with io.TextIOWrapper(storage.download("notes", "report.csv"), encoding="utf-8", newline="") as text:
    for row in csv.DictReader(text):
        print(row["name"], row["total"])  # Anna 12
```

The stream only goes forward; `seek` does not work. If the connection ends before the end of the file,
`read` raises a `ConnectionError`. You never get a part of the file that looks like all of it.

Errors: `NoSuchKey`, `NoSuchBucket`, `AccessDenied`.

### Into a file

`download_file(bucket, key, path) -> None`

```python
storage.download_file("statements", "2026/12/customer-1842.pdf", "copy.pdf")
```

The content first goes into a file with the ending `.part` beside it. It gets its name when it is
complete, and only then replaces an older file. If something fails, the older file is still there and
the `.part` is removed.

## Information about a file

`get_info(bucket, key) -> ObjectInfo` asks for everything but the content:

```python
info = storage.get_info("notes", "todo.txt")
print(info.size, info.content_type)  # 10 text/plain; charset=utf-8
```

| | |
|---|---|
| `size` | bytes |
| `content_type` | the [type](#type) |
| `etag` | the same as from the upload |
| `last_modified` | `datetime` in UTC |
| `version_id` | or `None` |
| `expires_at` | when the server deletes it, or `None` |
| `metadata` | a `dict`, names in lower case |

If there is no such file, the error has the status 404 and the code `NotFound`.

## Does a file exist?

`exists(bucket, key) -> bool`

```python
print(storage.exists("notes", "todo.txt"))  # True
print(storage.exists("notes", "nothing.txt"))  # False
```

It is `False` if the server says that there is no such file, or no such bucket. Everything else is an
error and never `False`: no connection, a wrong key, or an access key that may not know. For a missing
file the key also needs `s3:ListBucket`.

Do not use it to protect a file from being replaced: between the question and the upload somebody else
may be faster. That is what [`overwrite=False`](#not-overwriting) is for.

## List

`list(bucket, prefix="") -> Iterator[ObjectEntry]` goes through every file whose key begins with the
prefix, in the order of the keys:

```python
for file in storage.list("statements", "2026/12/"):
    print(file.key, file.size, file.last_modified)
```

An `ObjectEntry` has `key`, `size`, `etag` and `last_modified`. The server gives 1000 files at a time;
the library asks for the next ones while you go through the list. A million files therefore need
little memory, but a thousand requests. Errors come when the loop begins or goes on, not at the call.

A prefix is the beginning of a text, not a folder: `2026/1` also finds `2026/12/…`. End it with `/` if
you mean a folder. `metadata`, type and `expires_at` are not in the list; ask with `get_info`.

## Delete

`delete(bucket, key) -> None` deletes one file. It also succeeds if there is none, so it can be
repeated:

```python
storage.delete("notes", "todo.txt")
storage.delete("notes", "todo.txt")
```

If the bucket keeps versions, the file is only hidden and can be brought back. A file with a lock can
be hidden but not destroyed. To delete many files or a whole folder with few requests, use
`delete_objects` of [NoglobeAdmin](Administration.md#delete-many-files).

## Large files and old versions

- One upload has at most 5 GiB. For larger files use an S3 SDK, such as `boto3`, with the same address
  and key. It sends them in parts; [its settings](Upgrading-from-0.4.md#boto3) are on another page.
- The library reads whole files, not parts of them.
- There is no method to copy or to rename. Download the file and upload it under the new key.
- Older versions are listed and restored with [NoglobeAdmin](Administration.md#all-calls):
  `list_object_versions`, `change_object_version`, `list_deleted_objects`, `restore_deleted_object`.
