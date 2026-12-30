"""Bilingual regression checks for the local national demo, with no review decisions or new listings."""
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"tools"/"national"))
from fixtures import REGIONS, credentials, guard, installed
from seed import SPACES, REASONS, REMOVED
from verify import Local

def resources():
    def unique(pairs):
        result = dict(pairs)
        assert len(pairs)==len(result), "Duplicate translation"
        return result
    def load(name):
        return json.loads((ROOT/"Web"/"Locales"/(name+".json")).read_text(encoding="utf-8"),object_pairs_hook=unique)
    en, zh, catalog = map(load,("en-US","zh-CN","catalog.en-US"))
    registry = load("cities")
    assert all(re.fullmatch(r"[a-z][a-z0-9-]*", k) for k in registry)
    catalog["Cities"] = {c["zh"]:c.get("en",c["pinyin"]) for c in registry.values()}
    assert len(catalog["Cities"])==len(registry)
    assert set(en)==set(zh)
    assert all(v and v.strip()==v for labels in (en,zh) for v in labels.values())
    assert not any(re.search("[一-鿿]",v) for v in en.values())
    for page in (ROOT/"Web"/"Components").glob("*.razor"):
        required = set(re.findall(r'T\["([^"]+)"\]',page.read_text(encoding="utf-8")))
        assert not required-en.keys(), (page,required-en.keys())
    assert not {city for _,_,_,*cities in REGIONS for city in cities}-catalog["Cities"].keys()
    assert not {part.strip() for _,tools,_ in SPACES for part in tools.split("·")}-catalog["Tools"].keys()
    assert all(not re.search("[一-鿿]",v) for part in catalog.values() for v in part.values())
    assert not set(REASONS+REMOVED)-catalog["Notes"].keys()
    print(f"PASS: {len(en)} paired labels, {len(catalog['Cities'])} cities, {len(catalog['Tools'])} equipment terms")
    return catalog,registry

def switch(client, code, path="/"):
    page = client.post("/preferences",{"language":code,"theme":"auto","returnTo":path})
    assert f'<html lang="{code}"' in page
    footer = page.split("<footer>")[1]
    assert 'href="https://hub.verdure-hiro.cn/"' in footer and "/verdure-mcp" not in footer
    expected = ("小智 MCP 转接平台","绿荫阿广") if code=="zh-CN" else ("Xiaozhi MCP Gateway","Verdure Hiro")
    assert all(word in footer for word in expected)
    return page

def public(catalog, registry):
    client = Local()
    home = switch(client,"en-US")
    assert "Submit a space" in home and "List a space" not in home
    assert "Find a makerspace" in home and "Popular searches" in home
    cities = re.findall(r'<option [^>]+>([^<]+)</option>',home)
    assert set(catalog["Cities"].values())<=set(cities)
    assert cities[0]=="All cities"
    assert "No saved spaces yet" in client.request("/saved")
    assert "Sign-in incomplete" in client.request("/access")
    assert "Access denied" in client.request("/denied")
    def find(**args):
        first = json.loads(client.request("/api/studios?"+urlencode(args)))
        return int(client.headers["X-Total-Count"]),[item["id"] for item in first]
    for zh,en in [("显微镜","Microscope"),("焊台","Soldering station"),("示波器","Oscilloscope"),
                  ("3D 打印","3D printing"),("浙江","Zhejiang"),("上海","Shanghai"),("乌鲁木齐","Urumqi")]:
        assert find(q=zh)==find(q=en) and find(q=zh)[0]>0,en
    options = dict(re.findall(r'<option value="([^"]+)"[^>]*>([^<]+)</option>',home))
    api = {row["key"]:row for row in json.loads(client.request("/api/cities"))}
    for key,entry in registry.items():
        zh,py = entry["zh"], entry["pinyin"]
        en = entry.get("en",py)
        assert options[key]==en
        assert api[key]==dict(key=key,zh=zh,pinyin=py,en=en)
        baseline = find(city=zh)
        assert baseline[0]>0
        for term in {key,en,py,*entry.get("aliases",[])}:
            assert find(city=term)==baseline,term
    for term in ["杭州","杭州市","Hangzhou","Hángzhōu","hangzhou","HANGZHOU"]:
        assert find(city=term)==find(city="杭州")
    assert find(city="Xi’an")==find(city="西安")
    assert find(q="Xianggang")==find(q="Hong Kong")
    assert all(row["cityKey"]=="hangzhou" for row in json.loads(client.request("/api/studios?city=hangzhou")))
    assert 'value="hangzhou" selected' in client.request("/?city=hangzhou")
    assert "杭州" in switch(client,"zh-CN","/?city=hangzhou")
    switch(client,"en-US")
    print("PASS: language switch, footer links, city filters and keyword searches",flush=True)
    rows = []
    for page in range(1,500):
        rows += json.loads(client.request("/api/studios?page="+str(page)))
        if len(rows)==int(client.headers["X-Total-Count"]):
            break
    total = 0
    for row in rows:
        if not row["isSample"]:
            continue
        detail = client.request("/studios/"+str(row["id"]))
        main = detail.split("<main>")[-1].split("</main>")[0]
        visible = re.sub(r"<[^>]*>","",main)
        assert not re.search("[一-鿿]",visible),row["id"]
        title = re.search(r"<h1>([^<]+)</h1>",main).group(1)
        if total%25==0:
            assert row["id"] in find(q=title)[1],title
        total+=1
    assert total>0
    one = "/?"+urlencode({"q":"Binjiang Circuit Lab"})
    assert "1 space " in client.request(one)
    assert "没有符合条件的空间" in switch(client,"zh-CN","/?q=no-such-space-i18n")
    assert 'lang="en-US"' in Local().request("/",headers={"Accept-Language":"en-GB,en;q=0.8"})
    print(f"PASS: English detail pages for {total} public samples, singular count, Chinese fallback and en-GB",flush=True)

def signed():
    member = Local()
    switch(member,"en-US")
    profile = member.login("demo_zj",password=credentials()["demo_zj"])
    assert "My spaces" in profile and "First sign-in" in profile
    form = member.request("/publish")
    assert "Soldering station · Microscope · Oscilloscope" in form
    assert "Choose a photo" in form and "Undo selection" in form and "or drop it here" in form
    assert "Space contact (optional)" in form and 'name="Model.ShareContact"' in form
    assert "Submit a space" in form and 'id="city-options"' in form and "Xianggang" in form
    assert "Your saved spaces sync" in member.request("/saved")
    def invalid():
        return member.post("/publish",{"_handler":"studio","version":"0","Model.Name":"",
            "Model.City":"","Model.Tools":"","Model.Price":"10001"},"/publish")
    assert "Enter a whole number" in invalid()
    zh_form = switch(member,"zh-CN","/publish")
    assert "选择照片" in zh_form and "撤销选择" in zh_form and "场地联系方式（选填）" in zh_form
    assert "请填写 0 到 9999" in invalid()
    member.logout()
    admin = Local()
    env = dict(row.split("=",1) for row in (ROOT/".env").read_text(encoding="utf-8-sig").splitlines() if "=" in row)
    switch(admin,"en-US")
    board = admin.login("maker",target="/admin",password=env["STATION_PASSWORD"])
    assert "Approve and publish" in board and "Pending for over 48 hours" in board
    board = admin.request("/admin?state=returned&q=demo_zj")
    url = re.search(r'href="(/admin/history/\d+)"',board).group(1)
    audit = admin.request(url)
    assert "Review history" in audit and "Changes requested" in audit and "Submitted for review" in audit
    assert "Accounts and listings" in admin.request("/admin/users")
    assert "审核记录" in switch(admin,"zh-CN",url)
    admin.logout()
    print("PASS: OIDC, account, favorites, invalid submission in both languages, review queue and history")

if __name__=="__main__":
    dictionary = resources()
    if "--resources" not in sys.argv:
        guard()
        assert installed()
        public(*dictionary)
        signed()
