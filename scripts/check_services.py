#!/usr/bin/env python3
"""Tests vein_storage's S3 and Google services against a small server that checks every signature.

The server works out each signature from the request it received, as the documentation of Amazon and
Google describes, and shares no code with Vein. It needs python3 and openssl.
"""

import base64
import hashlib
import hmac
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, quote, unquote, urlsplit

KEY_ID, SECRET, REGION, BUCKET = "AKIDVEINTEST", "secret/with+signs", "eu-west-1", "vein-test"
store, problems, signed = {}, [], {"s3 header": 0, "s3 link": 0, "google link": 0}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def mac(key, text):
    return hmac.new(key, text.encode(), hashlib.sha256).digest()


def canonical(handler, skip, names, payload):
    url = urlsplit(handler.path)
    pairs = [(k, v) for k, v in parse_qsl(url.query, keep_blank_values=True) if k != skip]
    query = "&".join(sorted(f"{quote(k, safe='-_.~')}={quote(v, safe='-_.~')}" for k, v in pairs))
    lines = "".join(f"{n}:{' '.join((handler.headers.get(n) or '').split())}\n" for n in names)
    path = quote(unquote(url.path), safe="/-_.~")
    return "\n".join([handler.command, path, query, lines, ";".join(names), payload])


def s3_signature(text, when, scope):
    key = ("AWS4" + SECRET).encode()
    for part in scope.split("/"):
        key = mac(key, part)
    return hmac.new(key, f"AWS4-HMAC-SHA256\n{when}\n{scope}\n{sha(text.encode())}".encode(), hashlib.sha256).hexdigest()


def age(when):
    return time.time() - time.mktime(time.strptime(when, "%Y%m%dT%H%M%SZ")) + time.timezone


def refusal(handler, body, public_key):
    """Why the request isn't properly signed, or None."""
    query = dict(parse_qsl(urlsplit(handler.path).query, keep_blank_values=True))
    day = time.strftime("%Y%m%d", time.gmtime())
    if "X-Goog-Signature" in query:
        scope = query["X-Goog-Credential"].split("/", 1)[1]
        if scope != f"{day}/auto/storage/goog4_request" or not 0 <= age(query["X-Goog-Date"]) + 2 <= int(query["X-Goog-Expires"]) + 2:
            return "scope or time"
        names = query["X-Goog-SignedHeaders"].split(";")
        text = canonical(handler, "X-Goog-Signature", names, "UNSIGNED-PAYLOAD")
        message = f"GOOG4-RSA-SHA256\n{query['X-Goog-Date']}\n{scope}\n{sha(text.encode())}"
        with tempfile.NamedTemporaryFile() as f:
            f.write(bytes.fromhex(query["X-Goog-Signature"]))
            f.flush()
            done = subprocess.run(["openssl", "dgst", "-sha256", "-verify", public_key, "-signature", f.name], input=message.encode(), capture_output=True)
        signed["google link"] += 1
        limit = handler.headers.get("x-goog-content-length-range")
        if limit and not int(limit.split(",")[0]) <= len(body) <= int(limit.split(",")[1]):
            return "length"
        return None if done.returncode == 0 else "signature"
    if "X-Amz-Signature" in query:
        scope = query["X-Amz-Credential"].split("/", 1)[1]
        names = query["X-Amz-SignedHeaders"].split(";")
        want = s3_signature(canonical(handler, "X-Amz-Signature", names, "UNSIGNED-PAYLOAD"), query["X-Amz-Date"], scope)
        signed["s3 link"] += 1
        if not 0 <= age(query["X-Amz-Date"]) + 2 <= int(query["X-Amz-Expires"]) + 2:
            return "time"
        return None if hmac.compare_digest(want, query["X-Amz-Signature"]) else "signature"
    found = re.fullmatch(r"AWS4-HMAC-SHA256 Credential=([^/]+)/([^,]+), ?SignedHeaders=([^,]+), ?Signature=(\w+)", handler.headers.get("Authorization") or "")
    if not found:
        return "nothing signed"
    who, scope, names, given = found.groups()
    when = handler.headers["x-amz-date"]
    if who != KEY_ID or scope != f"{day}/{REGION}/s3/aws4_request" or abs(age(when)) > 60:
        return "credential, scope or time"
    if handler.headers["x-amz-content-sha256"] != sha(body):
        return "payload"
    signed["s3 header"] += 1
    want = s3_signature(canonical(handler, None, names.split(";"), sha(body)), when, scope)
    return None if hmac.compare_digest(want, given) else "signature"


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    public_key = ""

    def log_message(self, *_):
        pass

    def answer(self, status, body=b"", headers=()):
        self.send_response(status)
        for name, value in headers:
            # http.server writes Latin-1; header values here are ASCII.
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def handle_all(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        why = refusal(self, body, self.public_key)
        if why:
            return self.answer(403, f"<Error>{why}</Error>".encode())
        url = urlsplit(self.path)
        bucket, _, key = unquote(url.path).lstrip("/").partition("/")
        if bucket != BUCKET:
            return self.answer(404, b"<Error>NoSuchBucket</Error>")
        if self.command == "PUT":
            if self.headers.get("Content-MD5") != base64.b64encode(hashlib.md5(body).digest()).decode():
                return self.answer(400, b"<Error>BadDigest</Error>")
            store[key] = (body, self.headers.get("Content-Type"))
            return self.answer(200)
        if self.command == "DELETE":
            store.pop(key, None)
            return self.answer(204)
        if key not in store:
            return self.answer(404, b"<Error>NoSuchKey</Error>")
        data, kind = store[key]
        query = dict(parse_qsl(url.query))
        headers = [("Content-Type", query.get("response-content-type", kind))]
        if "response-content-disposition" in query:
            headers.append(("Content-Disposition", query["response-content-disposition"]))
        part = re.fullmatch(r"bytes=(\d+)-(\d+)", self.headers.get("Range") or "")
        if part:
            start, end = int(part[1]), int(part[2])
            if start >= len(data):
                return self.answer(416)
            return self.answer(206, data[start : end + 1], headers)
        self.answer(200, data, headers)

    do_GET = do_PUT = do_DELETE = do_HEAD = handle_all


def main():
    root = Path(__file__).resolve().parent.parent
    with tempfile.TemporaryDirectory() as folder:
        private, public = f"{folder}/key.pem", f"{folder}/public.pem"
        subprocess.run(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048", "-out", private], check=True, capture_output=True)
        subprocess.run(["openssl", "pkey", "-in", private, "-pubout", "-out", public], check=True, capture_output=True)
        Handler.public_key = public
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        here = f"http://127.0.0.1:{server.server_address[1]}"
        account = {"client_email": "vein@test.iam.gserviceaccount.com", "private_key": Path(private).read_text()}
        env = dict(
            os.environ, TEST_S3_ENDPOINT=here, TEST_S3_BUCKET=BUCKET, TEST_GCS_ENDPOINT=here, TEST_GCS_BUCKET=BUCKET,
            TEST_GCS_CREDENTIALS=json.dumps(account), AWS_ACCESS_KEY_ID=KEY_ID, AWS_SECRET_ACCESS_KEY=SECRET, AWS_REGION=REGION,
        )
        env.pop("AWS_SESSION_TOKEN", None)
        done = subprocess.run(["blood", "test", "vein_pg", "-k", "file service"], cwd=root, env=env)
        server.shutdown()
    print("signatures checked:", ", ".join(f"{n} {k}" for k, n in signed.items()))
    return done.returncode or (1 if 0 in signed.values() else 0)


if __name__ == "__main__":
    sys.exit(main())
