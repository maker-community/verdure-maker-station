"""Create only local ordinary test accounts via Keycloak. No updates to existing passwords."""
import csv
import json
import os
import secrets
import time
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
from fixtures import ACCOUNTS, ARCHIVE, PERSONAS, OUT, compose, credentials, guard, installed, sql, verified

BASE = "http://127.0.0.1:18180"
REALM = "/admin/realms/verdure-station"
RECOVERY = OUT / "temporary-service.json"
SUBJECTS = OUT / "subjects.json"

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None

http = build_opener(ProxyHandler({}),NoRedirect())

def call(path, data=None, method=None, token=None):
    headers = {"Host":"localhost:18180"}
    if token:
        headers["Authorization"] = "Bearer "+token
    if data is not None and not isinstance(data, bytes):
        headers["Content-Type"] = "application/json"
        data = json.dumps(data).encode()
    with http.open(Request(BASE+path, data, headers, method=method),timeout=15) as response:
        raw = response.read()
        return json.loads(raw) if raw else None

def service():
    if RECOVERY.exists():
        return json.loads(RECOVERY.read_text())
    client = dict(client_id="station-seed-"+secrets.token_hex(8),client_secret=secrets.token_hex(32))
    RECOVERY.write_text(json.dumps(client))
    print("Starting temporary service for local Keycloak provisioning",flush=True)
    try:
        compose("stop","identity")
        compose("run","--rm","--no-deps","-T","-e","KC_SEED_TEMP","identity","bootstrap-admin","service",
                "--client-id",client["client_id"],"--client-secret:env","KC_SEED_TEMP","--no-prompt",
                env={**os.environ,"KC_SEED_TEMP":client["client_secret"]})
    finally:
        compose("up","-d","--no-deps","--no-build","identity")
    return client

def access(client):
    return call("/realms/master/protocol/openid-connect/token",
                urlencode(dict(client,grant_type="client_credentials")).encode())["access_token"]

def provision(client):
    token = access(client)
    def admin(path, data=None):
        nonlocal token
        try:
            return call(REALM+path,data,token=token)
        except HTTPError as err:
            if err.code != 401:
                raise
            token = access(client)
            return call(REALM+path,data,token=token)
    station, = admin("/clients?clientId=station")
    role = admin("/clients/"+station["id"]+"/roles/User")
    passwords = credentials()
    if set(passwords) != set(PERSONAS)-{ARCHIVE}:
        raise ValueError("Wrong local test credentials file")
    ids = json.loads(SUBJECTS.read_text()) if SUBJECTS.exists() else {}
    for user,(_,name,_) in PERSONAS.items():
        path = "/users?username="+user+"&exact=true"
        email = user+"@example.invalid"
        found = admin(path)
        if not found:
            record = dict(username=user,email=email,enabled=user!=ARCHIVE,firstName=name,lastName="模拟",
                          emailVerified=verified(user))
            if user != ARCHIVE:
                record["credentials"] = [dict(type="password",value=passwords[user],temporary=False)]
            admin("/users",record)
            found = admin(path)
            ids[user] = found[0]["id"]
            SUBJECTS.write_text(json.dumps(ids, indent=2))
        row, = found
        if row["id"] != ids.get(user) or row["email"] != email or row["enabled"] != (user != ARCHIVE):
            raise ValueError("Unrelated existing account or changes to "+user)
        mapping = "/users/"+row["id"]+"/role-mappings/clients/"+station["id"]
        roles = {r["name"] for r in admin(mapping)}
        if not roles and user != ARCHIVE:
            admin(mapping,[role])
            roles = {r["name"] for r in admin(mapping)}
        if roles != (set() if user==ARCHIVE else {"User"}):
            raise ValueError("Unexpected role for "+user)
    print(f"Checked {len(ids)-1} users and one disabled history actor",flush=True)

def cleanup(client):
    import re
    name = client["client_id"]
    if not re.fullmatch("station-seed-[a-f0-9]{16}",name):
        raise ValueError("Unexpected service id")
    exists = f"SELECT count(*) FROM client WHERE client_id='{name}'"
    if sql(exists,auth=True) != "0":
        token = access(client)
        path = "/admin/realms/master/clients"
        row, = call(path+"?clientId="+name,token=token)
        if row["clientId"] != name:
            raise ValueError("Unexpected client")
        call(path+"/"+row["id"],method="DELETE",token=token)
    if sql(exists,auth=True) != "0":
        raise RuntimeError("Temporary client cleanup failed")
    RECOVERY.unlink()
    print("Temporary client removed",flush=True)

def main():
    guard()
    OUT.mkdir(parents=True,exist_ok=True)
    if installed() and not RECOVERY.exists():
        print("Batch already installed. Skipped.")
        return
    if not ACCOUNTS.exists():
        with ACCOUNTS.open("x",encoding="utf-8-sig",newline="") as file:
            sheet = csv.writer(file)
            sheet.writerow(["用户名","密码","模拟昵称","测试地区或场景","城市或用途"])
            for user,(region,name,usage) in PERSONAS.items():
                if user!=ARCHIVE:
                    sheet.writerow([user,"Vd"+secrets.token_hex(10),name,region,usage])
    client = service()
    for _ in range(120):
        try:
            call("/realms/master/.well-known/openid-configuration")
            break
        except (URLError, ConnectionError, TimeoutError):
            time.sleep(1)
    try:
        if not installed():
            provision(client)
    finally:
        cleanup(client)

if __name__=="__main__":
    main()
