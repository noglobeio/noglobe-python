# Send a file to a customer

A company sends its customers a statement as a PDF every month. The mail holds a link instead of
the file. The customer opens the link without an account. The link ends after 30 days, and after
90 days the server deletes the file.

- [Before you begin](#before-you-begin)
- [With Django](#with-django)
- [With FastAPI](#with-fastapi)
- [With a script and a scheduler](#with-a-script-and-a-scheduler)
- [When something fails](#when-something-fails)
- [Running it twice](#running-it-twice)
- [What a link protects and what not](#what-a-link-protects-and-what-not)

## Before you begin

Make the bucket `statements` and a key for the application, as in
[Getting started](Getting-started.md#2-make-a-bucket-and-a-key). The key needs only the right to
store and to read. This is its policy:

```json
{ "Version": "2012-10-17",
  "Statement": [{ "Effect": "Allow", "Action": ["s3:PutObject", "s3:GetObject"], "Resource": "arn:aws:s3:::statements/*" }] }
```

**Choose the key of the file** so that the same statement always gets the same one:
`2026/12/customer-1842.pdf`. Then a repeated job replaces the file instead of making a second one.
The key is visible in the link, and links end up in the history of browsers and in the logs of
proxies. Use a number, never a name, an address or an account number.

## With Django

This example makes the PDF in the application, with `reportlab`. A command sends all statements
that were not sent yet.

```sh
pip install noglobe django reportlab
```

The project is called `config` and the app `billing`. Add to the settings:

```python
# config/settings.py, at the end
import os

INSTALLED_APPS += ["billing"]
DEFAULT_FROM_EMAIL = "billing@example.com"

NOGLOBE_ENDPOINT = "https://files.example.com"
NOGLOBE_ACCESS_KEY = os.environ["NOGLOBE_ACCESS_KEY"]
NOGLOBE_SECRET_KEY = os.environ["NOGLOBE_SECRET_KEY"]
```

One object serves the whole program, also with many threads:

```python
# billing/storage.py
from datetime import timedelta

from django.conf import settings

from noglobe import NoglobeClient

BUCKET = "statements"
KEEP_FILE = timedelta(days=90)
KEEP_LINK = timedelta(days=30)

storage = NoglobeClient(
    endpoint=settings.NOGLOBE_ENDPOINT,
    access_key=settings.NOGLOBE_ACCESS_KEY,
    secret_key=settings.NOGLOBE_SECRET_KEY,
)
```

The model remembers what was sent. The rule at the end allows one statement for each customer and
month:

```python
# billing/models.py
from django.conf import settings
from django.db import models


class Statement(models.Model):
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    month = models.DateField(help_text="The first day of the month")
    total = models.DecimalField(max_digits=12, decimal_places=2)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["customer", "month"], name="one_statement_a_month")]

    @property
    def key(self) -> str:
        return f"{self.month:%Y/%m}/customer-{self.customer_id}.pdf"
```

The PDF is made in memory:

```python
# billing/pdf.py
import io

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas


def make_pdf(statement) -> bytes:
    buffer = io.BytesIO()
    page = Canvas(buffer, pagesize=A4)
    page.drawString(72, 770, f"Statement for {statement.month:%B %Y}")
    page.drawString(72, 740, f"Total: {statement.total}")
    page.save()
    return buffer.getvalue()
```

The command stores each file, makes the link and sends the mail:

```python
# billing/management/commands/send_statements.py
from django.core.mail import EmailMessage
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from billing.models import Statement
from billing.pdf import make_pdf
from billing.storage import BUCKET, KEEP_FILE, KEEP_LINK, storage
from noglobe import NoglobeError


class Command(BaseCommand):
    help = "Sends every statement that was not sent yet"

    def handle(self, *args, **options):
        failed = 0
        for statement in Statement.objects.filter(sent_at=None).select_related("customer"):
            try:
                self.send(statement)
            except (NoglobeError, OSError) as error:  # OSError: no connection, or the mail server refused
                failed += 1
                self.stderr.write(f"statement {statement.pk}: {error}")
        if failed:
            raise CommandError(f"{failed} not sent. Run the command again.")

    def send(self, statement):
        storage.upload(BUCKET, statement.key, make_pdf(statement), expires_in=KEEP_FILE)
        link = storage.create_link(
            BUCKET, statement.key, KEEP_LINK, download_as=f"Statement {statement.month:%B %Y}.pdf"
        )
        EmailMessage(
            subject=f"Your statement for {statement.month:%B %Y}",
            body=f"Your statement is ready:\n\n{link}\n\nThe link works for 30 days.",
            to=[statement.customer.email],
        ).send()
        statement.sent_at = timezone.now()
        statement.save(update_fields=["sent_at"])
```

```sh
python manage.py makemigrations billing
python manage.py migrate
python manage.py send_statements
```

Python needs an empty file `__init__.py` in `billing/management` and in
`billing/management/commands`. How Django reaches your mail server is in its
[settings for mail](https://docs.djangoproject.com/en/stable/topics/email/).

### For customers with an account

If customers can sign in to your application, they do not need a link that lives for 30 days. This
view checks who asks and then makes a link for five minutes:

```python
# billing/views.py
from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404

from billing.models import Statement
from billing.storage import BUCKET, storage


@login_required
def open_statement(request, pk):
    statement = get_object_or_404(Statement, pk=pk, customer=request.user)
    return HttpResponseRedirect(storage.create_link(BUCKET, statement.key, timedelta(minutes=5)))
```

```python
# config/urls.py
from django.urls import path

from billing.views import open_statement

urlpatterns = [path("statements/<int:pk>", open_statement)]
```

## With FastAPI

Here another system has made the PDF and sends it to a small service. The service stores it and
answers with the link.

```sh
pip install noglobe fastapi uvicorn python-multipart
```

```python
# service.py
import logging
import os
import secrets
from datetime import timedelta
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Path, UploadFile

from noglobe import NoglobeClient, NoglobeError

storage = NoglobeClient(
    endpoint="https://files.example.com",
    access_key=os.environ["NOGLOBE_ACCESS_KEY"],
    secret_key=os.environ["NOGLOBE_SECRET_KEY"],
)
app = FastAPI()


def check_token(x_api_token: Annotated[str, Header()]) -> None:
    if not secrets.compare_digest(x_api_token.encode(), os.environ["API_TOKEN"].encode()):
        raise HTTPException(401, "wrong token")


@app.put("/statements/{year}/{month}/{customer}", dependencies=[Depends(check_token)])
def receive_statement(
    year: Annotated[int, Path(ge=2000, le=2100)],
    month: Annotated[int, Path(ge=1, le=12)],
    customer: Annotated[int, Path(ge=1)],
    pdf: UploadFile,
) -> dict[str, str]:
    if pdf.file.read(5) != b"%PDF-":
        raise HTTPException(415, "this is not a PDF")
    pdf.file.seek(0)
    key = f"{year}/{month:02}/customer-{customer}.pdf"
    try:
        storage.upload("statements", key, pdf.file, expires_in=timedelta(days=90))
    except (NoglobeError, OSError):
        logging.exception("cannot store %s", key)
        raise HTTPException(503, "the storage is not available, try again later") from None
    link = storage.create_link(
        "statements", key, timedelta(days=30), download_as=f"Statement {year}-{month:02}.pdf"
    )
    return {"link": link}
```

```sh
export API_TOKEN="a long random text"
uvicorn service:app
curl -X PUT -H "X-Api-Token: $API_TOKEN" -F pdf=@statement.pdf http://localhost:8000/statements/2026/12/1842
```

- The function is a plain `def`, not `async def`. FastAPI then runs it in a thread, and a large
  upload does not hold up other requests. For `async def` see
  [Threads and async](Configuration.md#threads-and-async).
- `upload` begins to read where the file stands, therefore the `seek(0)` after the check.
- Whoever calls the service puts the link into the mail, for example with `mail_link` from the next
  section.

## With a script and a scheduler

Here a folder is filled with PDF files, `outbox/2026-12/1842.pdf` for the customer 1842. The file
`customers.csv` has the addresses:

```text
number,email
1842,customer@example.com
```

The script needs nothing but `noglobe`:

```python
# mail.py
import os
import smtplib
from email.message import EmailMessage


def mail_link(to: str, month: str, link: str) -> None:
    mail = EmailMessage()
    mail["From"] = "billing@example.com"
    mail["To"] = to
    mail["Subject"] = f"Your statement for {month}"
    mail.set_content(f"Your statement is ready:\n\n{link}\n\nThe link works for 30 days.\n")
    host, port = os.environ.get("SMTP_HOST", "localhost"), int(os.environ.get("SMTP_PORT", "25"))
    with smtplib.SMTP(host, port, timeout=30) as server:
        server.send_message(mail)
```

```python
# send_statements.py
"""python send_statements.py 2026-12: sends each file in outbox/2026-12 once."""
import csv
import os
import sqlite3
import sys
from datetime import timedelta
from pathlib import Path

from mail import mail_link
from noglobe import NoglobeClient, NoglobeError


def main(month: str) -> int:
    storage = NoglobeClient(
        endpoint="https://files.example.com",
        access_key=os.environ["NOGLOBE_ACCESS_KEY"],
        secret_key=os.environ["NOGLOBE_SECRET_KEY"],
    )
    with open("customers.csv", newline="", encoding="utf-8") as file:
        emails = {row["number"]: row["email"] for row in csv.DictReader(file)}
    sent = sqlite3.connect("sent.db")
    sent.execute("CREATE TABLE IF NOT EXISTS sent (key TEXT PRIMARY KEY)")

    failed = 0
    for pdf in sorted(Path("outbox", month).glob("*.pdf")):
        key = f"{month.replace('-', '/')}/customer-{pdf.stem}.pdf"
        if sent.execute("SELECT 1 FROM sent WHERE key = ?", (key,)).fetchone():
            continue
        if pdf.stem not in emails:
            failed += 1
            print(f"{key}: no address", file=sys.stderr)
            continue
        try:
            storage.upload_file("statements", key, pdf, expires_in=timedelta(days=90))
            link = storage.create_link(
                "statements", key, timedelta(days=30), download_as=f"Statement {month}.pdf"
            )
            mail_link(emails[pdf.stem], month, link)
        except (NoglobeError, OSError) as error:  # OSError: no connection, or the mail server refused
            failed += 1
            print(f"{key}: {error}", file=sys.stderr)
            continue
        with sent:
            sent.execute("INSERT INTO sent VALUES (?)", (key,))
    sent.close()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
```

The scheduler starts it every hour on the first three days of the month. What was sent already is
skipped, so the later runs only repeat what failed. With `cron` on Linux:

```text
0 * 1-3 * *  cd /srv/statements && flock -n job.lock .venv/bin/python send_statements.py "$(date -d 'last month' +\%Y-\%m)"
```

`flock` keeps a second run from starting while the first one is still busy. Give the variables with
the keys to `cron` in a file that only this user can read.

## When something fails

| What happens | What the examples do |
|---|---|
| The connection breaks, or the server is busy for a moment | The library repeats the upload up to three times by itself |
| The storage cannot be reached for longer, or refuses | `NoglobeError` or `OSError`: the statement stays unsent, and the next run takes it again |
| The mail server refuses | `smtplib.SMTPException`, which is an `OSError`: the same |
| One statement fails | The others are still sent, and the job ends with an error, so that somebody notices |

Which errors are worth repeating is on the page [Errors and retries](Errors-and-retries.md).

## Running it twice

A job may stop at any moment, and then it runs again. This is safe because

- **the key is always the same.** The second upload replaces the first; the 90 days begin again.
- **a new link does no harm.** An older link to the same key keeps working until its own end.
- **"sent" is written down only after the mail was accepted.** If the job stops exactly between the
  two, the customer gets the mail twice, but never not at all.

If a file must never be replaced, use `overwrite=False`, see
[Not overwriting](Files.md#not-overwriting).

## What a link protects and what not

- The link opens this one file and nothing else. The bucket stays private, and changing anything in
  the link makes it invalid.
- **Whoever has the link can open the file**, as often as they like, also when the mail was
  forwarded. The server cannot tell who it is.
- The link ends at its time. After that, and also if the file is gone, a browser shows a page saying
  that it does not work any more. Nobody can open it then, but a customer keeps what they have
  downloaded.
- To end a link early, delete the file; see [Ending a link early](Links.md#ending-a-link-early).
- For very sensitive files, let customers sign in and make a link for a few minutes, as in
  [For customers with an account](#for-customers-with-an-account).
- Use an address with `https://`. Over `http://` everybody on the way can read the link and the file.
