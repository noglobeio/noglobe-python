"""python test.py http://localhost:9000 PASSWORD TOTP_SECRET; only on a test instance."""
import io
import json
import sys
import time

from noglobe import Noglobe, NoglobeError, totp

address, password, secret = sys.argv[1:]
assert totp("GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ", 59) == "287082"  # RFC 6238


def fails(status, code, f, *a, **k):
    try:
        f(*a, **k)
    except NoglobeError as e:
        assert (e.status, e.code) == (status, code), e
    else:
        raise AssertionError("no error")


c = Noglobe(address)
fails(401, "MfaRequired", c.login, "root", password)
time.sleep(30 - time.time() % 30 + 0.5)  # each code works once, and the enrollment used one
c.login("root", password, totp_secret=secret)
c.create_bucket(name="py-test")
c.put_object("py-test", b"hello", key="a b/ü?.txt")
fails(409, "ObjectExists", c.put_object, "py-test", b"again", key="a b/ü?.txt")
c.put_object("py-test", io.BytesIO(b"again"), key="a b/ü?.txt", overwrite=True)
with c.get_object("py-test", key="a b/ü?.txt") as r:
    assert r.read() == b"again"
document = json.dumps({"Version": "2012-10-17", "Statement": [
    {"Effect": "Allow", "Action": "s3:GetObject", "Resource": "arn:aws:s3:::py-test/*"}]})
c.put_policy(name="read-py", document=document)
c.create_user(name="robot")
c.attach_user_policy("robot", policy="read-py")
assert c.get_user("robot")["policies"] == ["read-py"]
c.detach_user_policy("robot", "read-py")
key = c.create_key("root", description="py-test", expires_in_days=1)
assert c.s3_options(key)["aws_secret_access_key"] == key["secret_key"]
c.delete_key(key["access_key_id"])
c.delete_user("robot")
c.delete_policy("read-py")
c.delete_objects("py-test", keys=["a b/ü?.txt"])
c.delete_bucket("py-test")
c.logout()
fails(401, "Unauthenticated", c.list_buckets)
print("ok")
