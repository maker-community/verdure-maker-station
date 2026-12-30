"""Multi-account approval and five-year history. Run only from integration.py's temporary stack."""
from pathlib import Path
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode

def exercise(Session, scalar, compose, manager, users, headers, password, web):
    assert web == "http://localhost:15289"
    admin, owner, other, anon = Session(), Session(), Session(), Session()
    # A dedicated realm role is opt-in, the unrelated shared realm's Admin must not be trusted.
    realm_roles = users.removesuffix("/users") + "/roles"
    def grant_realm_role(account, role):
        manager.request(realm_roles,json.dumps({"name":role}).encode(),headers=headers,method="POST",expected=201)
        granted = json.loads(manager.request(realm_roles+"/"+role,headers=headers))
        manager.request(users+"/"+account["id"]+"/role-mappings/realm",json.dumps([granted]).encode(),
                        headers=headers,method="POST",expected=204)
    manager.request(users,json.dumps(dict(username="reviewer",email="reviewer@example.invalid",emailVerified=True,
        firstName="Second",lastName="Reviewer",enabled=True,
        credentials=[dict(type="password",value=password,temporary=False)])).encode(),
        headers=headers,method="POST",expected=201)
    reviewer = json.loads(manager.request(users+"?username=reviewer&exact=true",headers=headers))[0]
    grant_realm_role(reviewer,"station-review-admin")
    grant_realm_role(json.loads(manager.request(users+"?username=member&exact=true",headers=headers))[0],"Admin")
    admin.login("maker")
    owner.login("member")
    other.login("reviewer")
    assert "Admin" in other.me()["roles"] and "Admin" not in owner.me()["roles"]
    print("PASS: scoped Admin policy and explicit realm role mapping, unrelated realm privilege ignored",flush=True)
    sid = int(scalar('SELECT "Id" FROM "Studios" WHERE "Name"=\'Suite Studio\''))
    path = f"/review/{sid}"
    edit = f"/publish?edit={sid}"
    def status():
        return scalar(f"""SELECT "State"||'-'||"Version" FROM "Studios" WHERE "Id"={sid}""")
    def decision(actor, version, action, note="", expected=200):
        return actor.post(path,dict(version=version,action=action,note=note),expected=expected)
    def submit_photo(version):
        csrf = re.search(r'name="__RequestVerificationToken" value="([^"]+)"',owner.request(edit)).group(1)
        fields = {"_handler":"studio","Model.Name":"Suite Studio","Model.City":"成都市","Model.Area":"高新区",
                  "Model.Tools":"焊台 · 打印机","Model.Price":"36","version":version,"__RequestVerificationToken":csrf,
                  "Model.Contact":"desk@example.invalid","Model.ShareContact":"true"}
        boundary = "StationIntegrationBoundary"
        sep = "--"+boundary
        body = b""
        for name,value in fields.items():
            body += f'{sep}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        body += f'{sep}\r\nContent-Disposition: form-data; name="photo"; filename="sample.webp"\r\nContent-Type: image/webp\r\n\r\n'.encode()
        body += (Path(__file__).resolve().parents[1]/"Web/wwwroot/studios/thumb-3.webp").read_bytes()
        body += f"\r\n{sep}--\r\n".encode()
        owner.request(edit,body,headers={"Content-Type":"multipart/form-data; boundary="+boundary})
    def submit(version, city="成都市"):
        return owner.post(edit, {"_handler":"studio","Model.Name":"Suite Studio","Model.City":city,
            "Model.Area":"高新区","Model.Tools":"焊台 · 打印机","Model.Price":"36","version":version},edit)

    assert status()=="pending-1"
    decision(owner,1,"approve",expected=403)
    decision(admin,1,"return","   ")
    assert status()=="pending-1"
    for _ in range(12):
        if scalar(f"""SELECT "MailState" FROM "ReviewEvents" WHERE "StudioId"={sid} AND "Version"=1""")=="preview":
            break
        time.sleep(1)
    else:
        raise AssertionError("Notification not delivered to local pickup")
    from email import policy
    from email.parser import BytesParser
    import base64
    def preview(version):
        filenames = compose("exec","-T","web","ls","/data/mail",capture=True).splitlines()
        diagnostics = []
        for filename in filenames:
            if not filename.endswith(".eml"):
                continue
            raw = compose("exec","-T","web","base64","/data/mail/"+filename,capture=True)
            msg = BytesParser(policy=policy.default).parsebytes(base64.b64decode(raw))
            body = msg.get_body().get_content()
            subject = " ".join(str(msg["subject"]).split())
            diagnostics.append((repr(subject),repr(body[:150])))
            if f"申请版本 {version}" in body and f"#{sid} " in subject:
                assert "desk@example.invalid" not in body
                assert msg["To"].addresses[0].addr_spec=="admin@example.invalid"
                assert web+"/admin?state=pending&q=%23"+str(sid) in body
                return
        raise AssertionError(("No matching pickup mail",diagnostics))
    preview(1)
    admin.request("/admin?q=%23"+str(sid))
    decision(admin,1,"return","Needs a district")
    assert status()=="returned-2" and "Needs a district" in owner.request("/profile")
    other.request(edit,expected=404)
    # Static SSR excludes the edit form for a non-owner, so a POST has no valid form handler.
    other.post(edit,{"_handler":"studio","Model.Name":"Foreign","Model.City":"A","Model.Tools":"Tools","Model.Price":"5","version":2},expected=400)
    assert status()=="returned-2"
    submit(1)
    assert status()=="returned-2"
    submit_photo(2)
    assert status()=="pending-3"
    assert scalar(f"""SELECT "CityKey" FROM "Studios" WHERE "Id"={sid}""")=="chengdu"
    for _ in range(12):
        if scalar(f"""SELECT "MailState" FROM "ReviewEvents" WHERE "StudioId"={sid} AND "Version"=3""")=="preview":
            break
        time.sleep(1)
    preview(3)
    media = f"/media/{sid}/thumb"
    anon.request(media, expected=404)
    owner.request(media)
    assert owner.headers["Content-Type"]=="image/webp"
    admin.request(media)
    assert "Suite Studio" in admin.request("/admin?state=pending&q=%23"+str(sid))
    assert "desk@example.invalid" in admin.request("/admin?state=pending&q=%23"+str(sid))
    assert "desk@example.invalid" in owner.request("/profile")
    assert "Suite Studio" in admin.request("/admin?owner="+owner.me()["id"])
    assert "Suite Studio" not in admin.request("/admin?owner="+other.me()["id"])
    owner.request("/admin/users")
    assert owner.path=="/denied"
    admin.request("/admin/users?q=member")
    assert admin.path=="/admin/users"
    print("PASS: publisher filtering, admin-only directory and private pending cover",flush=True)
    assert "成都" not in anon.request("/")
    print("PASS: pickup email, return reason, owner-only editing, stale revision and resubmission",flush=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda user: decision(user,3,"approve"), (admin,other)))
    assert sum("操作已记录" in r for r in responses)==1
    assert sum("状态已更改" in r for r in responses)==1
    assert status()=="published-4"
    anon.request(media)
    assert anon.headers["Content-Type"]=="image/webp"
    result = json.loads(anon.request("/api/studios"))
    assert result[0]["id"]==sid and result[0]["cityKey"]=="chengdu" and result[0]["city"]=="成都" and result[0]["area"]=="高新区"
    assert all(r["isSample"] for r in result[1:])
    assert all("ownerId" not in r and "note" not in r for r in result)
    assert "成都" in anon.request("/")
    assert "Suite Studio" in anon.request("/?"+urlencode(dict(city="成都市",q="高新区")))
    assert "Needs a district" in admin.request(f"/admin/history/{sid}")
    public = anon.request(f"/studios/{sid}")
    assert "Needs a district" not in public and "desk@example.invalid" not in public
    assert "登录后查看联系方式" in public
    assert "desk@example.invalid" in other.request(f"/studios/{sid}")
    assert "desk@example.invalid" not in other.request("/api/studios")
    assert "no-store" in other.headers["Cache-Control"]
    owner.post("/publish",{"_handler":"studio","Model.Name":" Suite Studio ","Model.City":"成都",
        "Model.Tools":"Tools","Model.Price":"44"},"/publish")
    assert scalar('SELECT count(*) FROM "Studios" WHERE "Name"=\'Suite Studio\'')=="1"
    decision(admin,4,"remove","Contact details changed")
    assert status()=="offline-5" and "Contact details changed" in owner.request("/profile")
    assert "成都" not in anon.request("/") and "Suite Studio" not in anon.request("/api/studios")
    anon.request(f"/studios/{sid}",expected=404)
    anon.request(media, expected=404)
    assert "desk@example.invalid" in owner.request(edit)
    submit(5)
    assert scalar(f"""SELECT "Contact" IS NULL AND NOT "ShareContact" FROM "Studios" WHERE "Id"={sid}""")=="t"
    decision(owner,6,"withdraw")
    assert status()=="offline-7"
    assert scalar(f'SELECT count(*) FROM "ReviewEvents" WHERE "StudioId"={sid}')=="7"
    print("PASS: two reviewers racing, one winner, public ordering, city growth/removal, duplicate and withdrawal",flush=True)

    admin.post("/publish",{"_handler":"studio","Model.Name":"Admin Studio","Model.City":"Hangzhou",
        "Model.Tools":"Tools","Model.Price":"43","Model.Contact":"private@example.invalid"},"/publish")
    own=int(scalar('SELECT "Id" FROM "Studios" WHERE "Name"=\'Admin Studio\''))
    assert scalar(f"""SELECT "CityKey" FROM "Studios" WHERE "Id"={own}""")=="hangzhou"
    admin.post(f"/review/{own}",dict(version=1,action="approve"),expected=403)
    other.post(f"/review/{own}",dict(version=1,action="approve"))
    assert "Admin Studio" in anon.request("/api/studios")
    assert "private@example.invalid" in admin.request("/profile")
    for browser in [anon,owner,other]:
        assert "private@example.invalid" not in browser.request(f"/studios/{own}")
    print("PASS: private by default, signed-in contact opt-in, no contact in public API or mail",flush=True)
    print("PASS: administrators cannot approve own listing",flush=True)

    # Spread synthetic history across five years, including a long queue and many saved spaces.
    member_id=owner.me()["id"]
    scalar(f"""
    INSERT INTO "StationUsers" ("Id","Issuer","Subject","UserName","DisplayName","EmailVerified","Roles")
    SELECT md5('member-'||i)::uuid,'fixture',i::text,'publisher'||i,'Test '||i,false,ARRAY['User']
    FROM generate_series(1,1000) i;
    INSERT INTO "Studios" ("Name","City","Price","Tools","Visible","State","OwnerId","SubmittedAt","UpdatedAt","PublishedAt")
    SELECT 'Archive '||i,'Zone '||(i%120),i%200,'Tools',i>1000,
      CASE WHEN i<=800 THEN 'pending' WHEN i<=900 THEN 'returned' WHEN i<=1000 THEN 'offline' ELSE 'published' END,
      md5('member-'||(i%1000+1))::uuid,
      now() - (50001-i)*interval '53 minutes',now() - (50001-i)*interval '53 minutes',
      CASE WHEN i>1000 THEN now() - (50001-i)*interval '53 minutes' END
    FROM generate_series(1,50000) i;
    INSERT INTO "ReviewEvents" ("StudioId","ActorId","Action","Version","At","MailState","Attempts","NextTry")
    SELECT "Id","OwnerId",'submit',1,"SubmittedAt",'none',0,now() FROM "Studios" WHERE "Name" like 'Archive %';
    INSERT INTO "SavedStudios" ("UserId","StudioId") SELECT '{member_id}',"Id" FROM "Studios"
      WHERE "Name" like 'Archive %' AND "Visible" ORDER BY "Id" LIMIT 101;
    ANALYZE "Studios";""")
    started=time.perf_counter()
    users_page=admin.request("/admin/users?page=51")
    assert "51 / 51" in users_page and "example.invalid" not in users_page
    assert "publisher" in admin.request("/admin/users?page=50")
    assert "publisher1000" in admin.request("/admin/users?q=publisher1000")
    page=admin.request("/admin")
    assert "Archive 1</h2>" in page and "Archive 800</h2>" not in page
    assert "800" in page and "Archive 800</h2>" in admin.request("/admin?page=67")
    assert "Archive 800</h2>" in admin.request("/admin?q=publisher801")
    assert "Archive 1</h2>" not in admin.request("/admin?state=published")
    assert "Archive " in owner.request("/saved?page=6")
    assert "Archive " not in other.request("/saved")
    first=json.loads(anon.request("/api/studios"))
    assert first[0]["name"]=="Admin Studio" and len(first)==18
    assert int(anon.headers["X-Total-Count"])==49007
    second=json.loads(anon.request("/api/studios?page=2"))
    assert not {v["id"] for v in first}.intersection(v["id"] for v in second)
    tail=json.loads(anon.request("/api/studios?page=9999999"))
    assert tail[-1]["isSample"] and anon.headers["X-Page"]=="2723"
    assert len(json.loads(anon.request("/api/studios?city=Zone%203&page=2")))==18
    assert "Zone 119" in anon.request("/")
    print(f"PASS: 5 years, 1000 synthetic accounts, 50000 spaces, 800 pending, 101 saves. Read checks: {time.perf_counter()-started:.2f}s",flush=True)
    compose("restart","web")
    for _ in range(40):
        try:
            anon.request("/health")
            break
        except (AssertionError, OSError):
            time.sleep(1)
    assert "Archive 1</h2>" in admin.request("/admin")
    assert owner.me()["id"]==member_id and "Archive " in owner.request("/saved?page=6")
    assert scalar('SELECT count(*) FROM "Studios"') == "50008"
    print("PASS: restart retains users, sessions, favorites, migrated data and pending order",flush=True)
    # A stale mail after approval must never cause a second outbound notification.
    scalar(f"""UPDATE "ReviewEvents" SET "MailState"='failed' WHERE "StudioId"={sid} AND "Version"=1""")
    admin.post("/review/retry",{})
    for _ in range(10):
        if scalar(f"""SELECT "MailState" FROM "ReviewEvents" WHERE "StudioId"={sid} AND "Version"=1""")=="superseded":
            break
        time.sleep(1)
    else:
        raise AssertionError("Stale message not discarded")
    print("PASS: stale notification skipped after retry",flush=True)
    for s in (other,owner,admin):
        s.logout()
