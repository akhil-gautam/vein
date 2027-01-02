#!/usr/bin/env python3
"""Tests vein_mail against a mail server that shares no code with Vein.

It speaks SMTP with Python's own TLS, refuses what real servers refuse, and reads every mail that arrives with
Python's own parser. It also answers like SES, Resend, SendGrid and Postmark, as strictly as their documentation
says, and checks DKIM signatures with openssl. It needs python3 and openssl.
"""

import base64
import hashlib
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from email import message_from_bytes
from email.policy import default
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_services import KEY_ID, SECRET, mac, sha  # noqa: E402

USER, PASSWORD = "ada@shop.example", "p:w + ü"
mails, problems, connections, broken = [], [], {}, []


class Session:
    """One connection. `kind` says how this server behaves."""

    def __init__(self, sock, kind, context):
        self.sock, self.kind, self.context = sock, kind, context
        self.secure = kind in ("tls", "stranger")
        self.signed_in = False
        self.passed = 0
        self.sender, self.to = None, []
        connections[kind] = connections.get(kind, 0) + 1

    def say(self, text):
        self.sock.sendall(text.encode() + b"\r\n")

    def line(self):
        raw = self.file.readline()
        if raw and not raw.endswith(b"\r\n"):
            problems.append(f"a line without its end: {raw[:60]!r}")
        return raw[:-2].decode()

    def run(self):
        if self.secure:
            self.sock = self.context.wrap_socket(self.sock, server_side=True)
        self.file = self.sock.makefile("rb")
        self.say("220 mail.test ready")
        while True:
            text = self.line()
            word = text.split(" ")[0].upper()
            if not word:
                return
            if word == "QUIT":
                return self.say("221 bye")
            if self.answer(word, text) == "stop":
                return

    def answer(self, word, text):
        if word == "EHLO":
            self.say("250-mail.test\r\n250-SIZE " + ("9000000" if self.kind == "slow" else "200000"))
            if not self.secure and self.kind != "bare":
                self.say("250-STARTTLS")
            if self.secure:
                self.say("250-AUTH LOGIN" if self.kind == "tls" else "250-AUTH LOGIN PLAIN")
            return self.say("250 8BITMIME")
        if word == "STARTTLS":
            if self.kind == "injected":
                self.sock.sendall(b"220 go on\r\n250 AUTH PLAIN\r\n")
            else:
                self.say("220 go on")
            self.sock = self.context.wrap_socket(self.sock, server_side=True)
            self.file = self.sock.makefile("rb")
            self.secure = True
            return None
        if word == "AUTH":
            if not self.secure:
                problems.append("a password without encryption")
            if text.startswith("AUTH PLAIN "):
                given = base64.b64decode(text[11:]).decode().split("\0")[1:]
            else:
                self.say("334 VXNlcm5hbWU6")
                user = base64.b64decode(self.line()).decode()
                self.say("334 UGFzc3dvcmQ6")
                given = [user, base64.b64decode(self.line()).decode()]
            self.signed_in = given == [USER, PASSWORD]
            return self.say("235 welcome" if self.signed_in else "535 5.7.8 wrong user or password")
        if word == "RSET":
            self.sender, self.to = None, []
            return self.say("250 forgotten")
        if word == "MAIL":
            if self.kind in ("starttls", "tls") and not self.signed_in:
                return self.say("530 sign in first")
            # Like many servers, this one ends a connection after a few mails.
            if self.passed == 3:
                self.say("421 enough for today")
                return "stop"
            self.sender = re.fullmatch(r"MAIL FROM:<([^<>\s]+)>", text)[1]
            return self.say("250 ok")
        if word == "RCPT":
            to = re.fullmatch(r"RCPT TO:<([^<>\s]+)>", text)[1]
            if to.startswith("busy"):
                return self.say("450 4.2.1 try again later")
            if to.startswith("unknown"):
                return self.say("550-5.1.1 no such\r\n550 5.1.1 mailbox")
            if len(self.to) == 3:
                return self.say("452 4.5.3 too many recipients")
            self.to.append(to)
            return self.say("250 ok")
        if word == "DATA":
            if not self.to:
                return self.say("503 to whom?")
            self.say("354 go on")
            body, pause = bytearray(), 0
            while True:
                raw = self.file.readline()
                # Three seconds for the large mail, whose sender gives up after one without progress.
                if self.kind == "slow" and len(body) >= pause:
                    time.sleep(0.1)
                    pause += 100_000
                if raw == b".\r\n":
                    break
                if not raw:
                    return "stop"
                if b"\n" in raw[:-2] or not raw.endswith(b"\r\n") or len(raw) > 1000:
                    problems.append(f"a bad line: {raw[:60]!r}")
                body += raw[1:] if raw.startswith(b".") else raw
            if b"hang up" in body:
                return "stop"
            mails.append((self.kind, self.sender, self.to, bytes(body)))
            self.passed += 1
            self.sender, self.to = None, []
            return self.say("250 2.0.0 queued as 4711")
        return self.say("500 what?")


def serve(kind, context):
    listener = socket.create_server(("127.0.0.1", 0))
    if kind == "slow":
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 16384)

    def accept():
        while True:
            sock, _ = listener.accept()

            def one():
                try:
                    Session(sock, kind, context).run()
                except OSError as e:  # Some servers here are refused on purpose.
                    broken.append(f"{kind}: {e!r}")
                except Exception as e:  # noqa: BLE001
                    problems.append(f"{kind}: {e!r}")
                finally:
                    try:
                        sock.close()
                    except OSError:
                        pass

            threading.Thread(target=one, daemon=True).start()

    threading.Thread(target=accept, daemon=True).start()
    return listener.getsockname()[1]


SEND_GRID_RESERVED = "x-sg-id x-sg-eid received dkim-signature content-type content-transfer-encoding to from subject reply-to cc bcc".split()
FULL = ("ada@example.org", "bob@example.org", "boss@shop.example")
services, keys_used = {}, []


def only(name, given, allowed, needed):
    """A service refuses a field that it doesn't know or that is missing."""
    for field in set(given) - set(allowed.split()):
        problems.append(f"{name} knows no {field}")
    for field in set(needed.split()) - set(given):
        problems.append(f"{name} needs {field}")


def same_files(name, files):
    """`files` has a name, a type, the content and the id for each."""
    check(f"{name} files {[f[:2] for f in files]}", [(f[0], f[1]) for f in files] == [("Rechnung für März, 50 %.pdf", "application/pdf"), ("dot.png", "image/png")])
    check(f"{name} content", base64.b64decode(files[0][2], validate=True) == bytes(range(256)) * 20 and base64.b64decode(files[1][2], validate=True) == b"\x89PNG")


def same_text(name, subject, text, page, cid):
    check(f"{name} subject", subject.startswith("All of it: 50 % für Sie, 日本語 und 😀"))
    check(f"{name} text", text.startswith(".A dot first\n.\nGrüße = 1\ttab "))
    check(f"{name} html", "Grüße &amp; 😀" in page and f'src="cid:{cid}"' in page)


class Service(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def answer(self, status, body, headers=()):
        data = json.dumps(body).encode() if body is not None else b""
        self.send_response(status)
        for k, v in (("Content-Type", "application/json"), ("Content-Length", str(len(data))), *headers):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        name, _, path = self.path.lstrip("/").partition("/")
        try:
            check(f"{name} content type", self.headers["Content-Type"] == "application/json")
            getattr(self, name.replace("-", "_"))(path, json.loads(raw), raw)
        except Exception as e:  # noqa: BLE001
            problems.append(f"{name}: {e!r}")
            self.answer(500, {})

    def count(self, name):
        services[name] = services.get(name, 0) + 1

    def resend(self, path, m, raw):
        if self.headers["Authorization"] != "Bearer re_test":
            return self.answer(401, {"statusCode": 401, "name": "validation_error", "message": "API key is invalid"})
        check("resend path", path == "emails")
        only("resend", m, "from to subject cc bcc reply_to html text headers attachments", "from to subject")
        to = m["to"][0]
        if "busy" in to:
            return self.answer(429, {"statusCode": 429, "name": "rate_limit_exceeded", "message": "Too many requests"})
        if "unknown" in to:
            return self.answer(422, {"statusCode": 422, "name": "validation_error", "message": "Invalid `to` field"})
        key = self.headers["Idempotency-Key"]
        check("resend key", 0 < len(key) <= 256)
        if key in keys_used:
            return self.answer(409, {"statusCode": 409, "name": "invalid_idempotent_request", "message": "Same key"})
        keys_used.append(key)
        if "attachments" in m:
            self.count("resend")
            check("resend people", m["from"] == '"Bücher & Söhne, GmbH" <shop@xn--bcher-kva.example>' and m["to"] == ['"Ada \\"Countess\\" Lovelace" <ada@example.org>'] and m["cc"] == ["bob@example.org"] and m["bcc"][0] == "boss@shop.example")
            check("resend headers", m["headers"] == {"X-Campaign": "spring"})
            same_files("resend", [(f["filename"], f["content_type"], f["content"], f.get("content_id")) for f in m["attachments"]])
            same_text("resend", m["subject"], m["text"], m["html"], m["attachments"][1]["content_id"])
        self.answer(200, {"id": "49a3999c"})

    def sendgrid(self, path, m, raw):
        if self.headers["Authorization"] != "Bearer SG.test":
            return self.answer(401, {"errors": [{"message": "authorization required"}]})
        check("sendgrid path", path == "v3/mail/send")
        only("sendgrid", m, "personalizations from reply_to_list subject content attachments headers", "personalizations from subject content")
        [who] = m["personalizations"]
        only("sendgrid people", who, "to cc bcc", "to")
        everyone = [a["email"] for group in who.values() for a in group]
        if len(set(everyone)) != len(everyone):
            return self.answer(400, {"errors": [{"message": "Each email address in the personalization block should be unique"}]})
        if "busy" in everyone[0]:
            return self.answer(503, None)
        if "unknown" in everyone[0]:
            return self.answer(400, {"errors": [{"message": "Does not contain a valid address.", "field": "personalizations.0.to.0.email"}]})
        check("sendgrid order", [c["type"] for c in m["content"]] in (["text/plain"], ["text/plain", "text/html"]) and all(c["value"] for c in m["content"]))
        check("sendgrid headers", not [h for h in m.get("headers", {}) if h.lower() in SEND_GRID_RESERVED])
        if "attachments" in m:
            self.count("sendgrid")
            check(f"sendgrid people {everyone}", tuple(everyone) == FULL and who["to"][0]["name"] == 'Ada "Countess" Lovelace' and m["from"] == {"email": "shop@xn--bcher-kva.example", "name": "Bücher & Söhne, GmbH"})
            check("sendgrid places", [f["disposition"] for f in m["attachments"]] == ["attachment", "inline"])
            same_files("sendgrid", [(f["filename"], f["type"], f["content"], f.get("content_id")) for f in m["attachments"]])
            same_text("sendgrid", m["subject"], m["content"][0]["value"], m["content"][1]["value"], m["attachments"][1]["content_id"])
        self.answer(202, None, [("X-Message-Id", "sg-1")])

    def postmark(self, path, m, raw):
        if self.headers["X-Postmark-Server-Token"] != "pm-test":
            return self.answer(401, {"ErrorCode": 10, "Message": "No Account or Server API tokens were supplied"})
        check("postmark path", path == "email")
        only("postmark", m, "From To Cc Bcc Subject HtmlBody TextBody ReplyTo Headers Attachments MessageStream", "From To Subject")
        if "busy" in m["To"]:
            return self.answer(422, {"ErrorCode": 413, "Message": "This account isn't approved to send."})
        if "unknown" in m["To"]:
            return self.answer(422, {"ErrorCode": 406, "Message": "You tried to send to a recipient that has been marked as inactive."})
        if "Attachments" in m:
            self.count("postmark")
            check("postmark people", m["To"] == '"Ada \\"Countess\\" Lovelace" <ada@example.org>' and m["Cc"] == "bob@example.org" and m["Bcc"] == "boss@shop.example, bob@example.org")
            check("postmark headers", m["Headers"] == [{"Name": "X-Campaign", "Value": "spring"}])
            check("postmark cid", m["Attachments"][1]["ContentID"].startswith("cid:") and "ContentID" not in m["Attachments"][0])
            same_files("postmark", [(f["Name"], f["ContentType"], f["Content"], f.get("ContentID")) for f in m["Attachments"]])
            same_text("postmark", m["Subject"], m["TextBody"], m["HtmlBody"], m["Attachments"][1]["ContentID"][4:])
        self.answer(200, {"To": m["To"], "MessageID": "pm-1", "ErrorCode": 0, "Message": "OK"})

    def ses(self, path, m, raw):
        # The signature, worked out from what arrived.
        found = re.fullmatch(r"AWS4-HMAC-SHA256 Credential=([^/]+)/(\d{8})/eu-west-1/ses/aws4_request, ?SignedHeaders=([^,]+), ?Signature=(\w+)", self.headers["Authorization"])
        who, day, names, given = found.groups()
        lines = "".join(f"{n}:{self.headers[n].strip()}\n" for n in names.split(";"))
        text = "\n".join(["POST", self.path, "", lines, names, sha(raw)])
        key = ("AWS4" + SECRET).encode()
        for part in (day, "eu-west-1", "ses", "aws4_request"):
            key = mac(key, part)
        scope = f"{day}/eu-west-1/ses/aws4_request"
        want = mac(key, f"AWS4-HMAC-SHA256\n{self.headers['x-amz-date']}\n{scope}\n{sha(text.encode())}").hex()
        if who != KEY_ID or given != want or "host" not in names.split(";") or "x-amz-date" not in names.split(";"):
            return self.answer(403, {"message": "The request signature we calculated does not match"})
        check("ses path", path == "v2/email/outbound-emails")
        only("ses", m, "FromEmailAddress Destination Content ConfigurationSetName", "Content Destination")
        to = m["Destination"]
        everyone = [a for kind in ("ToAddresses", "CcAddresses", "BccAddresses") for a in to.get(kind, [])]
        if "busy" in everyone[0]:
            return self.answer(400, {"message": "Email address is not verified."}, [("x-amzn-ErrorType", "MessageRejected")])
        if "unknown" in everyone[0]:
            return self.answer(400, {"message": "Invalid domain name"}, [("x-amzn-ErrorType", "BadRequestException:http://internal.amazon.com/")])
        body = base64.b64decode(m["Content"]["Raw"]["Data"], validate=True)
        if b"X-Campaign" in body:
            self.count("ses")
            check("ses configuration", m["ConfigurationSetName"] == "reports")
            read_full(m["FromEmailAddress"], list(dict.fromkeys(everyone)), body)
        self.answer(200, {"MessageId": "ses-1"})


def relaxed(text):
    return re.sub(rb"[ \t]+", b" ", text)


def dkim_problem(raw, public_key):
    """Checks a signature as RFC 6376 describes."""
    head, _, body = raw.partition(b"\r\n\r\n")
    headers = re.sub(rb"\r\n([ \t])", rb"\1", head).split(b"\r\n")
    found = [h for h in headers if h.lower().startswith(b"dkim-signature:")]
    if len(found) != 1:
        return f"{len(found)} signatures"
    tags = dict(t.strip().split(b"=", 1) for t in found[0].split(b":", 1)[1].split(b";") if t.strip())
    if (tags[b"d"], tags[b"s"], tags[b"a"], tags[b"c"]) != (b"xn--bcher-kva.example", b"mail", b"rsa-sha256", b"relaxed/relaxed"):
        return f"tags {tags}"
    lines = [re.sub(rb"[ \t]+$", b"", relaxed(x)) for x in body.split(b"\r\n")]
    while lines and not lines[-1]:
        lines.pop()
    if base64.b64encode(hashlib.sha256(b"".join(x + b"\r\n" for x in lines)).digest()) != tags[b"bh"]:
        return "the body's hash"
    left, text = list(headers), b""
    for name in tags[b"h"].split(b":"):
        for h in reversed(left):
            if h.split(b":")[0].strip().lower() == name.strip().lower():
                left.remove(h)
                text += name.strip().lower() + b":" + relaxed(h.split(b":", 1)[1]).strip() + b"\r\n"
                break
    if left != [h for h in left if h.split(b":")[0].lower() not in (b"from", b"to", b"cc", b"subject", b"date", b"message-id")]:
        return f"not signed: {left}"
    text += b"dkim-signature:" + relaxed(re.sub(rb"([;\s]b=)[^;]*$", rb"\1", found[0].split(b":", 1)[1])).strip()
    with tempfile.NamedTemporaryFile() as f:
        f.write(base64.b64decode(re.sub(rb"\s", b"", tags[b"b"])))
        f.flush()
        done = subprocess.run(["openssl", "dgst", "-sha256", "-verify", public_key, "-signature", f.name], input=text, capture_output=True)
    return None if done.returncode == 0 else "the signature"


def certificate(folder, name, host, authority=None):
    """A key and a certificate for `host`, from its own authority or from `authority`."""
    key, cert = f"{folder}/{name}.key", f"{folder}/{name}.pem"
    subprocess.run(["openssl", "ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", key], check=True, capture_output=True)
    if not authority:
        # Not with -addext: OpenSSL 1.1 would add to what its own settings say, and have an extension twice.
        Path(f"{folder}/{name}.cnf").write_text(f"[req]\nprompt=no\ndistinguished_name=who\nx509_extensions=ca\n[who]\nCN={host}\n[ca]\nbasicConstraints=critical,CA:TRUE\nkeyUsage=critical,keyCertSign\n")
        subprocess.run(["openssl", "req", "-x509", "-new", "-sha256", "-key", key, "-days", "2", "-config", f"{folder}/{name}.cnf", "-out", cert], check=True, capture_output=True)
        return key, cert
    ca_key, ca_cert = authority
    Path(f"{folder}/{name}.ext").write_text(f"subjectAltName=DNS:{host}\nbasicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth\n")
    subprocess.run(["openssl", "req", "-new", "-key", key, "-subj", f"/CN={host}", "-out", f"{folder}/{name}.csr"], check=True, capture_output=True)
    subprocess.run(["openssl", "x509", "-req", "-sha256", "-in", f"{folder}/{name}.csr", "-CA", ca_cert, "-CAkey", ca_key, "-CAcreateserial", "-days", "2", "-extfile", f"{folder}/{name}.ext", "-out", cert], check=True, capture_output=True)
    return key, cert


def check(what, ok):
    if not ok:
        problems.append(what)


def read_full(sender, to, raw):
    """The mail that `whole` in vein_pg/mail_tests.blood makes."""
    check("sender", sender == "shop@xn--bcher-kva.example")
    check(f"recipients {to}", to == ["ada@example.org", "bob@example.org", "boss@shop.example"])
    m = message_from_bytes(raw, policy=default)
    # Not only the letters "bcc": a random boundary can have those too.
    contents = b"".join(p.get_payload(decode=True) or b"" for p in m.walk())
    check("bcc is secret", b"boss" not in (raw + contents).lower() and not re.search(rb"(?im)^[a-z-]*bcc[ \t]*:", raw))
    check(f"defects {m.defects}", not m.defects and not any(p.defects for p in m.walk()))
    check(f"from {m['From']}", str(m["From"]) == '"Bücher & Söhne, GmbH" <shop@xn--bcher-kva.example>' or m["From"].addresses[0].display_name == "Bücher & Söhne, GmbH")
    check("to", m["To"].addresses[0].display_name == 'Ada "Countess" Lovelace' and m["Cc"].addresses[0].addr_spec == "bob@example.org")
    check(f"subject {m['Subject']}", str(m["Subject"]) == "All of it: 50 % für Sie, 日本語 und 😀, und das in einem Betreff, der länger ist als eine Zeile")
    check("date", m["Date"].datetime.utcoffset().total_seconds() == 0)
    check("id", re.fullmatch(r"<[^<>\s]+@[^<>\s]+>", m["Message-ID"]) is not None)
    check("own header", m["X-Campaign"] == "spring")
    text, page = m.get_body(("plain",)).get_content(), m.get_body(("html",)).get_content()
    check(f"text {text!r}", text.replace("\r\n", "\n") == ".A dot first\n.\nGrüße = 1\ttab \n" + "lang " * 60 + "\n")
    check("html", "<p>Grüße &amp; 😀</p>" in page)
    files = {p.get_filename(): p.get_content() for p in m.walk() if p.get_filename()}
    check(f"files {list(files)}", files.get("Rechnung für März, 50 %.pdf") == bytes(range(256)) * 20 and files.get("dot.png") == b"\x89PNG")
    cid = re.search(r'src="cid:([^"]+)"', page)
    check("inline image", cid and any(p["Content-ID"] == f"<{cid[1]}>" for p in m.walk()))


def read_mails(folder, public_key):
    """What the tests in vein_pg/mail_tests.blood sent has to be what arrived."""
    found = [m for m in mails if b"X-Campaign" in m[3]]
    check(f"three full mails, not {len(found)}", len(found) == 3)
    signed = [m for m in mails if b"DKIM-Signature" in m[3]]
    check("a signed mail", len(signed) == 1)
    for m in signed:
        why = dkim_problem(m[3], public_key)
        check(f"DKIM: {why}", why is None)
        # Otherwise this check may say yes to everything.
        for a, b in ((b"Subject: ", b"Subject: x"), (b"Gr=C3=BC=C3=9Fe", b"Gruesse"), (b"From: ", b"From: x")):
            check(f"DKIM notices {b}", a in m[3] and dkim_problem(m[3].replace(a, b, 1), public_key) is not None)
    check(f"each service got the full mail: {services}", services == {"ses": 1, "resend": 1, "sendgrid": 1, "postmark": 1})
    args, body = Path(f"{folder}/sendmail.args").read_text().split("\n")[:-1], Path(f"{folder}/sendmail.in").read_bytes()
    check(f"sendmail {args}", args == ["-i", "-f", "shop@xn--bcher-kva.example", "--", *FULL[:1], *FULL[1:2], FULL[2]])
    read_full(args[2], args[4:], body)
    for _kind, sender, to, raw in found:
        read_full(sender, to, raw)
    many = [m[2] for m in mails if b"to many" in m[3]]
    check(f"everyone got it once: {many}", many == [[f"r{i}@example.org" for i in n] for n in (range(0, 3), range(3, 6), range(6, 7))])
    check("the large mail", [len(m[3]) > 3_000_000 for m in mails if m[0] == "slow"] == [True])
    small = [message_from_bytes(m[3], policy=default).get_content().strip() for m in mails if b"X-Campaign" not in m[3] and b"to many" not in m[3] and m[0] != "slow"]
    check(f"each small mail once: {small}", sorted(small) == ["a", "a"] + [f"mail {i}" for i in range(8)])
    check("a mail without encryption", not [m for m in mails if m[0] in ("bare", "stranger", "injected")])


def main():
    root = Path(__file__).resolve().parent.parent
    with tempfile.TemporaryDirectory() as folder:
        authority = certificate(folder, "ca", "Vein test authority")
        good, wrong = certificate(folder, "good", "localhost", authority), certificate(folder, "wrong", "mail.other.example", authority)
        ports = {}
        for kind in ("starttls", "tls", "bare", "stranger", "injected", "here", "slow"):
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            key, cert = wrong if kind == "stranger" else good
            context.load_cert_chain(cert, key)
            ports[kind] = serve("bare" if kind == "bare" else kind, context)
        private, public = f"{folder}/dkim.pem", f"{folder}/dkim.public.pem"
        subprocess.run(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048", "-out", private], check=True, capture_output=True)
        subprocess.run(["openssl", "pkey", "-in", private, "-pubout", "-out", public], check=True, capture_output=True)
        web = ThreadingHTTPServer(("127.0.0.1", 0), Service)
        threading.Thread(target=web.serve_forever, daemon=True).start()
        program = Path(f"{folder}/sendmail")
        program.write_text(f"""#!/bin/sh
for a; do case "$a" in unknown*) echo "no such user" >&2; exit 67;; busy*) exit 75;; esac; done
printf '%s\\n' "$@" > {folder}/sendmail.args
cat > {folder}/sendmail.in
""")
        program.chmod(0o755)
        env = dict(os.environ, TEST_MAIL_WEB=f"http://127.0.0.1:{web.server_address[1]}", TEST_MAIL_PROGRAM=str(program), TEST_MAIL_DKIM=Path(private).read_text(), TEST_MAIL_CA=authority[1], **{f"TEST_MAIL_{k.upper()}": str(p) for k, p in ports.items()})
        done = subprocess.run(["blood", "test", "vein_pg", "-k", "mail server"], cwd=root, env=env)
        try:
            read_mails(folder, public)
        except OSError as e:
            problems.append(str(e))
    print(f"mails: {len(mails)}, connections: {connections}, services: {services}")
    for p in problems:
        print("problem:", p)
    if problems or done.returncode:
        print("broken connections:", broken, ssl.OPENSSL_VERSION, sys.version)
    return done.returncode or (1 if problems else 0)


if __name__ == "__main__":
    sys.exit(main())
