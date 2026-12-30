"""Black-box HTTP/OIDC regression suite, using an isolated disposable Docker Compose project."""
import html
import http.cookiejar
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import time
from urllib.parse import urlencode, urlsplit, urljoin
from urllib.request import Request, build_opener, HTTPCookieProcessor, HTTPRedirectHandler, ProxyHandler
from urllib.error import HTTPError, URLError

# Docker publishes on IPv4 loopback. Keep the registered localhost issuer and Host header.
resolve = socket.getaddrinfo
def local_resolver(host, port, *args, **kwargs):
    return resolve("127.0.0.1" if host == "localhost" else host, port, *args, **kwargs)
socket.getaddrinfo = local_resolver

root = Path(__file__).resolve().parents[1]
project = "station-check-" + secrets.token_hex(6)
env = {**os.environ, "WEB_PORT":"15289", "ALT_PORT":"15286", "KC_PORT":"19280"}
for key in ["STATION_SECRET","STATION_PASSWORD","MEMBER_PASSWORD","PG_PASSWORD","KC_DB_PASSWORD","SUITE_PASSWORD"]:
    env[key] = secrets.token_hex(28)
web = "http://localhost:15289"
kc = "http://localhost:19280"
realm = "/realms/verdure-station"
def compose(*args, capture=False):
    return subprocess.run(["docker","compose","-p",project,"-f","compose.yaml","-f","tests/compose.test.yaml",*args],
        cwd=root, env=env, check=True, text=True, stdout=subprocess.PIPE if capture else None).stdout

def scalar(sql):
    return compose("exec","-T","db","psql","-U","station","-d","station","-Atc",sql,capture=True).strip()

class LocalRedirects(HTTPRedirectHandler):
    def __init__(self, origins):
        self.origins = origins

    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if urlsplit(newurl).netloc not in self.origins:
            raise ValueError("Unexpected redirect origin")
        return super().redirect_request(req,fp,code,msg,headers,newurl)

class Session:
    origins = ("localhost:15289","localhost:15286","localhost:19280")
    base, issuer = web, kc

    def __init__(self):
        # Match browsers' localhost treatment of Keycloak Secure cookies.
        # This test client only accepts the three loopback origins above.
        jar = http.cookiejar.CookieJar(policy=http.cookiejar.DefaultCookiePolicy(secure_protocols=("https","http")))
        self.client = build_opener(ProxyHandler({}), LocalRedirects(self.origins), HTTPCookieProcessor(jar))

    def request(self, path, data=None, expected=200, **kwargs):
        url = urljoin(self.base,path)
        if urlsplit(url).netloc not in self.origins:
            raise ValueError("Unexpected request origin")
        if isinstance(data,dict):
            data = urlencode(data).encode()
        req = Request(url,data=data,**kwargs)
        try:
            response = self.client.open(req,timeout=12)
        except HTTPError as exc:
            response = exc
        with response:
            self.status = response.status
            self.path = urlsplit(response.url).path
            self.headers = response.headers
            body = response.read().decode(errors="replace")
        assert self.status == expected, (self.path, self.status)
        return html.unescape(body) if "text/html" in self.headers.get("Content-Type","") else body

    def login(self, user, target="/profile", origin=None, destination=None, *, password=None):
        form = self.request((origin or self.base)+"/login?"+urlencode({"returnUrl":target}))
        match = re.search(r'<form[^>]*\baction="([^"]+login-actions/authenticate[^"]*)"', form)
        assert match, ("Expected Keycloak interactive login",self.path)
        action = html.unescape(match.group(1))
        if not action.startswith(self.issuer+realm+"/login-actions/"):
            raise ValueError("Unexpected login origin")
        password = password or env["MEMBER_PASSWORD" if user == "member" else "STATION_PASSWORD"]
        body = self.request(action,dict(username=user,password=password,credentialId=""))
        assert self.path == (destination or target), ("Unexpected callback destination",self.path)
        return body

    def me(self):
        me = json.loads(self.request("/api/me"))
        assert "no-store" in self.headers["Cache-Control"]
        assert set(me)==set("id userName displayName email emailVerified roles createdAt lastLoginAt".split())
        return me

    def post(self, action, values, source="/",expected=200):
        page = self.request(source)
        csrf = re.search(r'name="__RequestVerificationToken" value="([^"]+)"', page)
        assert csrf, "No CSRF field"
        return self.request(action,dict(values,__RequestVerificationToken=html.unescape(csrf.group(1))),expected=expected)

    def logout(self):
        self.post("/session/logout",{})
        assert self.path == "/", ("Logout failed", self.path)
        self.request("/api/me",expected=401)

def wait_ready():
    for base in (web+"/health",kc+realm+"/.well-known/openid-configuration"):
        for _ in range(90):
            try:
                Session().request(base)
                break
            except (AssertionError, URLError, ConnectionError, TimeoutError):
                if "web" not in compose("ps","--status","running","--services",capture=True).splitlines():
                    raise RuntimeError("Web service failed during startup")
                time.sleep(2)
        else:
            raise RuntimeError("Services did not become ready")

def run():
    wait_ready()
    anon, member, admin = Session(),Session(),Session()
    assert "绿荫创客驿站" in anon.request("/")
    anon.request("/api/me",expected=401)
    anon.request("/session/demo",{},expected=404)
    anon.request("/login?returnUrl=https%3A%2F%2Fexample.invalid")
    assert anon.path.startswith(realm+"/")
    print("PASS: anonymous access, login challenge and disabled demo route",flush=True)
    assert "member@example.invalid" in member.login("member",origin="http://localhost:15286")
    m = member.me()
    assert m["emailVerified"] is False and m["roles"] == ["User"]
    assert scalar('SELECT count(*) FROM "StationUsers"')=="1"
    member.request("/admin")
    assert member.path == "/denied"
    member.request("/session/logout",{},expected=400)
    member.request("/saved/1",{"save":"yes"},expected=400)
    print("PASS: alternate origin, member sync, email verification, admin denial, CSRF",flush=True)
    for _ in range(2):
        member.post("/saved/1",{"save":"yes","returnTo":"/saved"})
    assert scalar('SELECT count(*) FROM "SavedStudios"')=="1"
    assert "滨江电路实验室" in member.request("/saved")
    assert "滨江电路实验室" not in anon.request("/saved")
    member.post("/publish",{"_handler":"studio","Model.Name":"Suite Studio","Model.City":"Shanghai",
        "Model.Tools":"Soldering","Model.Price":"43"},"/publish")
    assert "Suite Studio" in member.request("/profile")
    assert "Suite Studio" not in anon.request("/")
    assert scalar('SELECT "OwnerId" FROM "Studios" WHERE "Name"=\'Suite Studio\'') == m["id"]
    print("PASS: account-scoped saves, ownership, unpublished listing isolation",flush=True)
    admin.login("maker",target="/admin")
    a = admin.me()
    assert "Admin" in a["roles"] and a["emailVerified"] and m["id"]!=a["id"]
    assert "Suite Studio" in admin.request("/admin")
    assert "Suite Studio" not in admin.request("/profile")
    assert "滨江电路实验室" not in admin.request("/saved")
    admin.logout()
    member.logout()
    assert scalar('SELECT count(*) FROM "StationSessions"')=="0"
    print("PASS: admin mapping, user separation and RP-initiated logout",flush=True)

    # Only the disposable test realm has a bootstrap administrator.
    manager = Session()
    token = json.loads(manager.request(kc+"/realms/master/protocol/openid-connect/token",
        dict(grant_type="password",client_id="admin-cli",username="suite",password=env["SUITE_PASSWORD"])))["access_token"]
    headers = {"Authorization":"Bearer "+token,"Content-Type":"application/json"}
    users = kc+"/admin"+realm+"/users"
    account = json.loads(manager.request(users+"?username=member&exact=true",headers=headers))[0]
    account.update(firstName="Changed",email="changed@example.invalid",emailVerified=True)
    manager.request(users+"/"+account["id"],json.dumps(account).encode(),headers=headers,method="PUT",expected=204)
    member.login("member")
    updated = member.me()
    assert updated["id"]==m["id"] and updated["createdAt"]==m["createdAt"] and updated["lastLoginAt"]!=m["lastLoginAt"]
    assert updated["email"]=="changed@example.invalid" and updated["emailVerified"] and "Changed" in updated["displayName"]
    assert scalar('SELECT count(*) FROM "StationUsers"')=="2"
    assert "滨江电路实验室" in member.request("/saved") and "Suite Studio" in member.request("/profile")
    member.post("/saved/1",{"save":"no","returnTo":"/saved"})
    assert scalar('SELECT count(*) FROM "SavedStudios"')=="0"
    member.logout()
    print("PASS: true SSO logout, profile change, stable IDs, timestamps and persistent favorites",flush=True)

    from lifecycle import exercise
    exercise(Session,scalar,compose,manager,users,headers,env["STATION_PASSWORD"],web)
    token = json.loads(manager.request(kc+"/realms/master/protocol/openid-connect/token",
        dict(grant_type="password",client_id="admin-cli",username="suite",password=env["SUITE_PASSWORD"])))["access_token"]
    headers["Authorization"] = "Bearer " + token

    # Change a real client role in Keycloak and verify an older browser loses its local grant.
    prior = Session()
    prior.login("maker")
    assert "Admin" in prior.me()["roles"]
    maker = json.loads(manager.request(users+"?username=maker&exact=true",headers=headers))[0]
    clients = kc+"/admin"+realm+"/clients"
    app = json.loads(manager.request(clients+"?clientId=station",headers=headers))[0]
    mappings = users+"/"+maker["id"]+"/role-mappings/clients/"+app["id"]
    roles = json.loads(manager.request(mappings,headers=headers))
    assert {r["name"] for r in roles} == {"Admin","User"}
    manager.request(mappings,json.dumps(roles).encode(),
                    headers=headers,method="DELETE",expected=204)
    assert not json.loads(manager.request(mappings,headers=headers))
    fresh = Session()
    fresh.login("maker")
    assert fresh.me()["roles"]==["User"]
    prior.request("/api/me",expected=401)
    fresh.request("/admin")
    assert fresh.path=="/denied"
    fresh.post("/publish",{"_handler":"studio","Model.Name":"Default member studio","Model.City":"Shanghai",
        "Model.Tools":"Soldering","Model.Price":"20"},"/publish")
    assert "Default member studio" in fresh.request("/profile")
    assert "Default member studio" not in anon.request("/")
    fresh.logout()
    print("PASS: client role revoked on next sign-in, stale session rejected",flush=True)

    # Force a database write error in this disposable project only.
    scalar('ALTER TABLE "StationUsers" ADD CONSTRAINT suite_fault CHECK (false) NOT VALID')
    count = scalar('SELECT count(*) FROM "StationSessions"')
    failed = Session()
    failed.login("member",destination="/access")
    failed.request("/api/me",expected=401)
    assert scalar('SELECT count(*) FROM "StationSessions"')==count
    print("PASS: failing user sync produces no local login",flush=True)

if __name__ == "__main__":
    try:
        compose("up","-d","--no-build")
        run()
    except Exception:
        lines = compose("logs","--no-color","web",capture=True).splitlines()
        for line in lines:
            if "at Web." in line or "Keycloak sign-in failed" in line:
                print(line[:175])
        raise
    finally:
        # Volumes are unique to the random project, never use the main project here.
        compose("down","-v")
