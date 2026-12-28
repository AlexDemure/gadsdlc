"""Portal endpoint inside one employee's OpenConnect container."""
import base64
import hashlib
import hmac
import json
import os
import re
import subprocess
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

os.umask(0o077)
config = json.loads(Path("/config/profile.json").read_text())
access = Path("/config/control").read_text().strip()
proxy = Path("/config/proxy").read_text().strip()
identity = [config[k] for k in ("gateway", "authGroup", "domain", "exchangeUrl")]
saved = Path("/state/account")
fingerprint = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
ready = Path("/tmp/connected")
tunnel = socks = None


def check_exchange(address, proxy, email, password):
    # Request only the folder ID. Do not fetch any messages.
    xml = b"""<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"
        xmlns:m="http://schemas.microsoft.com/exchange/services/2006/messages"
        xmlns:t="http://schemas.microsoft.com/exchange/services/2006/types">
        <s:Header><t:RequestServerVersion Version="Exchange2013"/></s:Header>
        <s:Body><m:GetFolder><m:FolderShape><t:BaseShape>IdOnly</t:BaseShape></m:FolderShape>
        <m:FolderIds><t:DistinguishedFolderId Id="inbox"/></m:FolderIds>
        </m:GetFolder></s:Body></s:Envelope>"""
    auth = base64.b64encode(f"{email}:{password}".encode()).decode()
    options = (f'proxy = "socks5h://{address}:1080"\nproxy-user = "tunnel:{proxy}"\n'
              f'header = "Authorization: Basic {auth}"\n')
    response = subprocess.run(
        ["curl", "-q", "--config", "-", "--noproxy", "", "--max-time", "8",
         "--silent", "--header", "Content-Type: text/xml; charset=utf-8",
         "--data-binary", xml.decode(), "--write-out", "\\n%{http_code}",
         config["exchangeUrl"]],
        input=options, capture_output=True, text=True, timeout=10,
    )
    body, _, code = response.stdout.rpartition("\n")
    if code in ("401", "403"):
        return "exchange"
    if response.returncode or code != "200" or ">NoError<" not in body:
        return "exchange_unavailable"
    return None


def stop():
    for process in (socks, tunnel):
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=4)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
    ready.unlink(missing_ok=True)


def connected():
    return ready.exists() and all(p and p.poll() is None for p in (tunnel, socks))


def connect(login, password):
    global tunnel, socks
    stop()
    group = config["authGroup"]
    args = ["openconnect", "--protocol=anyconnect", "--no-dtls", "--non-inter",
            "--passwd-on-stdin", "--script=/vpn/routes.sh", "--interface=corporate0",
            "--user=" + login.split("@")[0], "--reconnect-timeout=60"]
    if group:
        args.append("--authgroup=" + group)
    quiet = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    tunnel = subprocess.Popen(args + [config["gateway"]], stdin=subprocess.PIPE, **quiet)
    try:
        tunnel.stdin.write((password + "\n").encode())
        tunnel.stdin.close()
        for _ in range(120):
            if tunnel.poll() is not None:
                return "vpn"
            if ready.exists():
                socks = subprocess.Popen(["danted", "-f", "/vpn/sockd.conf"], **quiet)
                time.sleep(0.6)
                return check_exchange("127.0.0.1", proxy, login, password)
            time.sleep(0.2)
    except (OSError, subprocess.TimeoutExpired):
        pass
    return "vpn"


class Portal(BaseHTTPRequestHandler):
    timeout = 10

    def log_message(self, *args):
        pass

    def reply(self, status, error=None):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        public = {key: config[key] for key in ("name", "mailUrl", "calendarUrl")}
        self.wfile.write(json.dumps(dict(public, saved=saved.exists(), connected=bool(connected()), error=error)).encode())

    def do_GET(self):
        token = self.headers.get("X-Portal", "")
        if self.path != "/api/corporate" or not hmac.compare_digest(token.encode(), access.encode()):
            return self.send_error(403)
        if self.command == "GET":
            return self.reply(200)
        if self.headers.get("Origin") != "http://workspace.gad.localhost:59089":
            return self.send_error(403)
        if self.command == "DELETE":
            stop()
            saved.unlink(missing_ok=True)
            return self.reply(200)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 4096 or self.headers.get_content_type() != "application/json":
                raise ValueError
            body = json.loads(self.rfile.read(size))
            login, password = body["login"].strip(), body["password"]
            if "@" not in login:
                login += "@" + config["domain"]
            if not re.fullmatch(r"[a-zA-Z0-9._+-]+@" + re.escape(config["domain"]), login, re.I):
                raise ValueError
            if not re.fullmatch(r"[^\r\n\x00]{1,512}", password):
                raise ValueError
        except (ValueError, KeyError, TypeError, AttributeError):
            return self.reply(400, "input")
        error = connect(login, password)
        if error:
            stop()
            return self.reply(422, error)
        tmp = saved.with_suffix(".tmp")
        tmp.write_text(json.dumps([fingerprint, login, password]))
        tmp.replace(saved)
        self.reply(200)

    do_PUT = do_DELETE = do_GET


subprocess.run(["chpasswd"], input=f"tunnel:{proxy}\n", text=True, check=True)
if saved.exists():
    previous, login, password = json.loads(saved.read_text())
    if previous != fingerprint:
        saved.unlink()
    elif connect(login, password):
        stop()
    del login, password
HTTPServer(("0.0.0.0", 8088), Portal).serve_forever()
