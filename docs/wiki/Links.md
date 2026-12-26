# Links

A link lets somebody without an account do one thing with one file: open it, or upload it. The
library makes the link with your access key.

- [Links to download](#links-to-download)
- [The name of the saved file](#the-name-of-the-saved-file)
- [How long a link lives](#how-long-a-link-lives)
- [Links to upload](#links-to-upload)
- [Upload from a browser](#upload-from-a-browser)
- [Another address in links](#another-address-in-links)
- [Ending a link early](#ending-a-link-early)
- [What to know about links](#what-to-know-about-links)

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

## Links to download

`create_link(bucket, key, expires_in, *, download_as=None) -> str`

```python
from datetime import timedelta

link = storage.create_link("statements", "2026/12/customer-1842.pdf", timedelta(days=30))
```

| Argument | |
|---|---|
| `bucket`, `key` | the file |
| `expires_in` | how long the link works: a `timedelta` or whole seconds, 1 second to 366 days |
| `download_as` | the name under which a browser saves the file |

The link is calculated without asking the server. It costs nothing, so you can make thousands. But
the library does not notice if the file does not exist or if the key may not read it; then the link
answers with an error. The key needs `s3:GetObject` for the file.

A time outside of the limits is a `ValueError`.

## The name of the saved file

Without `download_as` a browser shows a PDF or an image in its window. With it, the browser saves the
file under this name. Every language works:

```python
from datetime import timedelta

link = storage.create_link(
    "statements",
    "2026/12/customer-1842.pdf",
    timedelta(days=30),
    download_as="Çıxarış dekabr 2026.pdf",
)
```

The name is part of the link and can be read in it. Do not put a person's name into it.

## How long a link lives

A link stops working when the first of these happens:

- its own time is over,
- the file is deleted, or its `expires_in` from the upload is over,
- the access key that made it is disabled, deleted or has ended,
- the key loses the right to read the file, or the user who owns the key is disabled.

Nothing can make a link live longer. Make a new one instead; the old one is not touched by that.

## Links to upload

`create_upload_link(bucket, key, expires_in) -> str`

The link takes a `PUT` with the content, from any HTTP client. It lives 1 second to 7 days. The key
that makes it needs `s3:PutObject`.

```python
from datetime import timedelta

address = storage.create_upload_link("photos", "incoming/cat.jpg", timedelta(minutes=10))
```

```sh
curl -T cat.jpg -H "Content-Type: image/jpeg" "$ADDRESS"
```

What the link does **not** limit:

- **How often.** Until it ends it can be used again, and each upload replaces the file. Let it live
  for minutes, and give each upload a key of its own.
- **Size and type.** Whoever has the link decides what they send, up to 5 GiB. Check it afterwards,
  as in the next example.
- **How long the file stays.** A rule of the bucket can delete what nobody took, see
  [Rules that delete by themselves](Administration.md#rules-that-delete-by-themselves).

## Upload from a browser

With such a link a browser sends a file directly to the storage, without a detour through your
application.

**First allow it for your web site.** A browser lets a page send files to another address only if
that server agrees (this is called CORS). It is a setting of the bucket. You find it in the console on
the **Settings** tab of the bucket, or you set it once with a [key for administration](Administration.md#the-key):

```python
import os

from noglobe import NoglobeAdmin

admin = NoglobeAdmin(
    endpoint="https://console.example.com",
    access_key=os.environ["NOGLOBE_ADMIN_ACCESS_KEY"],
    secret_key=os.environ["NOGLOBE_ADMIN_SECRET_KEY"],
)
admin.set_bucket_cors(
    "photos",
    rules=[{"origins": ["https://app.example.com"], "methods": ["PUT"], "headers": ["content-type"]}],
)
```

`origins` are the addresses of your pages, not of the storage. The rule gives nobody access; the
upload still needs the link.

**Then the application makes the links.** Here with FastAPI:

```python
# uploads.py
import os
import uuid
from datetime import timedelta

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from noglobe import NoglobeClient, NoglobeError

storage = NoglobeClient(
    endpoint="https://files.example.com",
    access_key=os.environ["NOGLOBE_ACCESS_KEY"],
    secret_key=os.environ["NOGLOBE_SECRET_KEY"],
)
app = FastAPI()


@app.get("/")
def page() -> FileResponse:
    return FileResponse("upload.html")


@app.post("/uploads")  # in your application: only for people who are signed in
def begin() -> dict[str, str]:
    upload = uuid.uuid4()
    return {
        "id": str(upload),
        "address": storage.create_upload_link("photos", f"incoming/{upload}", timedelta(minutes=10)),
    }


@app.post("/uploads/{upload}/done")
def done(upload: uuid.UUID) -> dict[str, int]:
    try:
        info = storage.get_info("photos", f"incoming/{upload}")
    except NoglobeError as error:
        raise HTTPException(400, "nothing was uploaded") from error
    if info.size > 10_000_000 or info.content_type not in ("image/jpeg", "image/png"):
        raise HTTPException(400, "only JPEG and PNG up to 10 MB")
    return {"size": info.size}
```

```html
<!-- upload.html -->
<!doctype html>
<meta charset="utf-8">
<title>Upload a photo</title>
<input type="file" id="file" accept="image/jpeg,image/png">
<p id="message"></p>
<script type="module">
  const message = document.getElementById("message");
  document.getElementById("file").addEventListener("change", async (event) => {
    const file = event.target.files[0];
    message.textContent = "Sending …";
    try {
      const { id, address } = await (await fetch("/uploads", { method: "POST" })).json();
      const sent = await fetch(address, { method: "PUT", body: file });
      const checked = sent.ok && (await fetch(`/uploads/${id}/done`, { method: "POST" }));
      message.textContent = checked.ok ? "Thank you" : "This did not work";
    } catch {
      message.textContent = "No connection to the storage";
    }
  });
</script>
```

The browser sends the type of the file as `Content-Type`, and the server keeps it. It is what the
sender says, not a proof: if it matters, look into the file.

## Another address in links

Sometimes the application reaches the server under another address than people do, for example inside
of a data centre. Give both:

```python
import os
from datetime import timedelta

from noglobe import NoglobeClient

inside = NoglobeClient(
    endpoint="http://10.0.0.5:9000",
    public_endpoint="https://files.example.com",
    access_key=os.environ["NOGLOBE_ACCESS_KEY"],
    secret_key=os.environ["NOGLOBE_SECRET_KEY"],
)
link = inside.create_link("statements", "2026/12/customer-1842.pdf", timedelta(days=30))
print(link.split("?")[0])  # https://files.example.com/statements/2026/12/customer-1842.pdf
```

`public_endpoint` is used in links and nowhere else. The host name is part of the signature. A link
does not work if you replace the name in it afterwards, or if a proxy before the server changes the
`Host` header.

## Ending a link early

There is no list of the links that a program made, so a single one cannot be taken back. You can

- **delete the file.** All links to it end at once. If the file is still needed, store it under
  another key.
- **disable the access key.** All links that were made with it end at once, for all files. Therefore
  give each application a key of its own.

```python
storage.delete("statements", "2026/12/customer-1842.pdf")
```

```python
import os

from noglobe import NoglobeAdmin

admin = NoglobeAdmin(
    endpoint="https://console.example.com",
    access_key=os.environ["NOGLOBE_ADMIN_ACCESS_KEY"],
    secret_key=os.environ["NOGLOBE_ADMIN_SECRET_KEY"],
)
admin.set_access_key_status(os.environ["NOGLOBE_ACCESS_KEY"], status="inactive")
```

Replacing a file does not end its links: they open the new content.

## What to know about links

- Whoever has the link can use it. Send it only to the person it is for.
- Bucket, key and `download_as` can be read in the link. Keep personal data out of them.
- Do not write links into logs. In particular the part `X-Amz-Signature` must stay secret until the
  link has ended.
- People can make links in the console too, with **Share**. Those are kept in a list and can be ended
  one by one. They have nothing to do with the links of this page.
