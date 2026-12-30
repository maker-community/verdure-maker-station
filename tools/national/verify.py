"""Cross-check the persistent local batch using the site's real OIDC flow and public pages.
Does not change any listings or favorites. Login refreshes last-login time.
"""
from collections import Counter
import json
import re
import sys
from urllib.parse import urlencode
from fixtures import ARCHIVE, BATCH, FAN, NEW, PERSONAS, REGIONS, ROOT, OUT, credentials, guard, installed, local_id, sql

sys.path.insert(0,str(ROOT/"tests"))
from integration import Session

class Local(Session):
    origins = ("localhost:5186","localhost:5189","localhost:18180")
    base = "http://localhost:5186"
    issuer = "http://localhost:18180"

def snapshot():
    query = f"""
    WITH batch AS (SELECT unnest(ids) AS id FROM national_demos WHERE batch='{BATCH}'),
    sites AS (SELECT s."Id" id, s."State" state, s."City" city, s."Name" name, s."Price" price,
                    s."OwnerId" owner, s."IsSample" sample, s."Visible" visible, s."Tools" tools,
                    b.id IS NOT NULL AS demo, s."Version" version,
                    now()-s."SubmittedAt">interval '48 hours' AS overdue
              FROM "Studios" s LEFT JOIN batch b ON b.id=s."Id"
              ORDER BY s."IsSample",COALESCE(s."PublishedAt",TIMESTAMPTZ '1970-01-01') DESC,s."Id" DESC),
    history AS (SELECT s."Id", s."Version", s."UpdatedAt", s."SubmittedAt", s."State", s."OwnerId",
                    e."Version" v, e."At", e."Action", e."MailState", e."ActorId", u."CreatedAt",
                    lag(e."At") OVER (PARTITION BY s."Id" ORDER BY e."Version") prev
                FROM "Studios" s JOIN batch b ON b.id=s."Id" JOIN "ReviewEvents" e ON e."StudioId"=b.id
                    JOIN "StationUsers" u ON e."ActorId"=u."Id")
    SELECT json_build_object(
        'sites',(SELECT json_agg(sites) FROM sites),
        'users',(SELECT json_object_agg("UserName","Id") FROM "StationUsers" WHERE left("UserName",5)='demo_'),
        'saves',(SELECT json_agg(json_build_array(f."UserId",f."StudioId")) FROM "SavedStudios" f),
        'events',(SELECT count(*) FROM history),
        'resubmitted',(SELECT count(*) FROM history WHERE "Action"='resubmit'),
        'bad',(SELECT count(*) FROM history WHERE
            "At"<"CreatedAt" OR "At"<prev OR "At">now() OR v>"Version"
            OR ("Action" IN ('resubmit','submit','withdraw')) IS DISTINCT FROM ("ActorId"="OwnerId")
            OR (v=1 AND "Action"<>'submit')
            OR (v="Version" AND ("At"<>"UpdatedAt" OR "State"<>CASE "Action"
                WHEN 'submit' THEN 'pending' WHEN 'resubmit' THEN 'pending'
                WHEN 'approve' THEN 'published' WHEN 'return' THEN 'returned' ELSE 'offline' END))),
        'created',(SELECT added FROM national_demos WHERE batch='{BATCH}'));
    """
    data = json.loads(sql(query))
    assert data["bad"]==0
    batch = [s for s in data["sites"] if s["demo"]]
    assert len(batch)==539 and sum(s["version"] for s in batch)==data["events"]
    assert all(s["sample"] and s["owner"] and (s["state"]=="published")==s["visible"] for s in batch)
    assert all(data["users"][user]==local_id(user) for user in PERSONAS)
    assert sql("SELECT count(*) FROM client WHERE left(client_id,13)='station-seed-'",auth=True) == "0"
    print("PASS: account mapping, sample flags, event versions, chronology and final decisions",flush=True)
    return data

def public(data):
    anon = Local()
    def fetch(**params):
        result = []
        for page in range(1,500):
            items = json.loads(anon.request("/api/studios?"+urlencode(dict(params,page=page))))
            assert int(anon.headers["X-Page"])==page
            result.extend(row["id"] for row in items)
            if len(result)==int(anon.headers["X-Total-Count"]):
                return result
        raise AssertionError("Pagination did not end")
    live = [s for s in data["sites"] if s["visible"]]
    ids = lambda rows:[s["id"] for s in rows]
    assert fetch()==ids(live)
    cities = {s["city"] for s in live}
    for city in cities:
        assert fetch(city=city)==ids(s for s in live if s["city"]==city),city
    assert fetch(city="杭州市")==fetch(city="杭州")
    for sort,multiplier in [("low",1),("high",-1)]:
        assert fetch(sort=sort)==ids(sorted(live,key=lambda s:(s["price"]*multiplier,s["id"])))
    for tag,words in {"solder":["焊","热风","solder"],"test":["分析仪","示波","万用表","oscilloscope"],
                      "print":["打印","print"],"model":["模型","打磨","model"]}.items():
        assert fetch(type=tag)==ids(s for s in live if any(w in s["tools"].lower() for w in words))
    for site in data["sites"]:
        if site["demo"] and not site["visible"]:
            anon.request("/studios/"+str(site["id"]),expected=404)
    first = next(s for s in live if s["demo"])
    detail = anon.request("/studios/"+str(first["id"]))
    assert first["name"] in detail and "演示场地" in detail and "studios/space-" in detail
    filters = {q:len(fetch(q=q)) for q in ["显微镜","热风枪","3D打印","示波器","浙江","广东"]}
    print("PASS: public visibility, sorting, categories, city pagination and hidden details",len(live),len(cities),filters,flush=True)
    return filters

def accounts(data):
    creds = credentials()
    assert set(creds)==set(PERSONAS)-{ARCHIVE}
    for i,(user,password) in enumerate(creds.items(),1):
        session = Local()
        page = session.login(user,password=password)
        me = session.me()
        uid = local_id(user)
        assert me["id"]==uid and me["userName"]==user and me["roles"]==["User"],user
        owned = {s["id"] for s in data["sites"] if s["owner"]==uid}
        expected = {sid for owner,sid in data["saves"] if owner==uid}
        saved = [s["id"] for s in data["sites"] if s["visible"] and s["id"] in expected]
        def pages(url,pattern,total,size,first=None):
            for n in range(1,max(2,(total+size-1)//size+1)):
                body = first if n==1 and first else session.request(url+"?page="+str(n))
                yield from map(int,re.findall(pattern,body))
        mine = list(pages("/profile",r"<p>#(\d+) ·",len(owned),12,page))
        assert set(mine)==owned and len(mine)==len(owned),user
        assert list(pages("/saved",r'id="item-(\d+)"',len(saved),18))==saved,user
        session.request("/admin")
        assert session.path=="/denied",user
        session.logout()
        if i%6==0:
            print(f"PASS: {i}/{len(creds)} OIDC, profile, saved items, admin denial, logout",flush=True)

def moderation(data):
    env = dict(row.split("=",1) for row in (ROOT/".env").read_text(encoding="utf-8-sig").splitlines() if "=" in row)
    admin = Local()
    admin.login("maker",target="/admin",password=env["STATION_PASSWORD"])
    assert "Admin" in admin.me()["roles"]
    for state,n in Counter(s["state"] for s in data["sites"]).items():
        expected = {s["id"] for s in data["sites"] if s["state"]==state}
        found = []
        for p in range(1,(n+11)//12+1):
            body = admin.request(f"/admin?state={state}&page={p}")
            found.extend(map(int,re.findall(r'href="/admin/history/(\d+)"',body)))
        assert set(found)==expected and len(found)==n,state
    selected = max((s for s in data["sites"] if s["demo"]),key=lambda s:s["version"])
    log = admin.request("/admin/history/"+str(selected["id"]))
    assert "demo_archive" in log and "重新提交" in log
    assert "demo_zj" in admin.request("/admin/users?q=demo_zj")
    admin.logout()
    print("PASS: admin queues, account search and resubmission history",flush=True)

def overview(report):
    lines = ["# 绿荫创客驿站 · 全国模拟数据核对表", "",
        "本机批次 `national-v1`，导入时间 "+report["created"][:10]+"（UTC）。下表只统计这批模拟场地，账号列链接到管理员查询，城市列链接到公开目录。目录会同时显示原有和后续新增的公开场地。", "",
        f"**已通过**　{report['logins']} 个普通账号的登录与退出、个人中心、收藏分页、权限隔离。已核对管理端四种状态的队列、重提历史、公开目录分页、价格排序、设备分类与隐藏场地详情。核对前后场地和收藏一致。", "",
        f"全站共 {sum(report['totalStates'].values())} 条场地，其中 {report['totalStates']['published']} 条公开。本批记录覆盖 {report['regions']} 个地区、{report['cities']} 个城市，有 {report['events']} 条审核记录及 {report['resubmitted']} 次重提。", "",
        "[账号与密码（本机文件）](accounts.csv) · [测试步骤](../../docs/National.md) · [打开个人中心](http://localhost:5186/profile) · [审核后台](http://localhost:5186/admin)", "",
        "| 地区或场景 | 账号 | 上线 | 待审 | 需修改 | 下线 | 收藏 | 公开目录 |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |"]
    def counts(states):
        return " | ".join(str(states.get(key,0)) for key in ("published","pending","returned","offline"))
    for user,owner in report["owners"].items():
        region,_,cities = PERSONAS[user]
        links = "、".join(f"[{city}](http://localhost:5186/?{urlencode({'city':city})})"
            for city in cities.split("、")) if user not in (FAN,NEW) else "—"
        lines.append(f"| {region} | [{user}](http://localhost:5186/admin/users?q={user}) | {counts(owner['states'])} | {owner['saved']} | {links} |")
    lines += [f"| **合计** | {report['logins']} | {counts(report['states'])} | {report['saved']} | [全国](http://localhost:5186/) |", "",
        "模拟场地不接受真实预约。收藏列统计账号保存的关联，已下线场地会从公开收藏页隐藏。此表是校验时的快照，手动投稿或审核后数量会变化。"]
    (OUT/"Overview.md").write_text("\n".join(lines)+"\n",encoding="utf-8")

def main():
    guard()
    assert installed()
    data = snapshot()
    filters = public(data)
    accounts(data)
    moderation(data)
    after = snapshot()
    assert data["sites"]==after["sites"] and set(map(tuple,data["saves"]))==set(map(tuple,after["saves"]))
    batch = [s for s in data["sites"] if s["demo"]]
    report = dict(batch=BATCH,created=data["created"],regions=len(REGIONS),cities=len({s["city"] for s in batch}),
        logins=len(PERSONAS)-1,events=data["events"],resubmitted=data["resubmitted"],filters=filters,
        states=Counter(s["state"] for s in batch),totalStates=Counter(s["state"] for s in data["sites"]),
        overdue=sum(s["overdue"] and s["state"]=="pending" for s in batch),
        saved=sum(u in data["users"].values() for u,_ in data["saves"]),
        owners={user:dict(states=Counter(s["state"] for s in batch if s["owner"]==local_id(user)),
            saved=sum(u==local_id(user) for u,_ in data["saves"])) for user in PERSONAS if user!=ARCHIVE})
    (OUT/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    overview(report)
    print("PASS: no changes to listings or favorites; reports saved")

if __name__=="__main__":
    main()
