"""Append a single transactional batch. Never truncate, upsert, or reset edited rows."""
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from random import Random
from uuid import UUID
from fixtures import ARCHIVE, BATCH, FAN, ISSUER, NEW, OUT, PERSONAS, REGIONS, ROOT, guard, installed, local_id, sql, verified

# A larger set in a few cities exercises both city and account pagination.
HOT = {"杭州":26,"上海":28,"深圳":25,"北京":21,"广州":12,"成都":12,"武汉":9,"南京":10,
       "西安":9,"重庆":10,"天津":7,"香港":8,"澳门":5,"台北":8,"苏州":8}
AREAS = {
    "杭州":"滨江 西湖 余杭 拱墅 上城 钱塘 萧山",
    "上海":"张江 杨浦 静安 闵行 徐汇 长宁 松江 嘉定 宝山",
    "深圳":"南山 福田 龙岗 宝安 龙华 光明",
    "北京":"海淀 朝阳 大兴 昌平 东城 通州 丰台",
    "广州":"天河 海珠 黄埔 番禺 越秀",
    "成都":"武侯 锦江 青羊 成华 金牛",
    "武汉":"洪山 武昌 江汉 汉阳",
    "南京":"鼓楼 浦口 雨花台 江宁",
    "重庆":"渝北 沙坪坝 江北 渝中 南岸",
    "天津":"南开 和平 滨海新区 河西",
    "香港":"九龙湾 观塘 沙田 荃湾",
    "澳门":"氹仔 望德堂 花地玛堂",
    "台北":"大安 内湖 松山 中山",
}
LOCALS = "南岸 老城 北站 新城 西街 学府路 东湖 文创街 开发区 中心区".split()
PREFIX = "白桦 纸鸢 方寸 弦月 飞线 木棉 南窗 墨斗 远帆 折纸 焦点 稻穗 海星 暖灯 轻舟 积木 时针 小满 零点 星屿 长风 螺帽 万花筒 山雀 初光 山谷 月台 鹰眼 水杉 余温 山海 霁蓝 织云 薄荷 方糖 晴空".split()
SPACES = [
    ("微焊工作室","双目显微镜 · 恒温焊台 · 热风枪 · 吸烟仪",26),
    ("电路实验室","示波器 · 逻辑分析仪 · 直流电源 · 万用表",35),
    ("快速成型工坊","FDM 3D 打印 · 烘料箱 · 游标卡尺",23),
    ("模型制作社","模型打磨 · 手钻 · 喷涂台 · 装配台",18),
    ("贴片打样间","回流焊 · 预热台 · 显微镜 · 钢网夹具",45),
    ("开源硬件社","焊台 · 万用表 · ESP32 开发板 · 杜邦线",12),
    ("光固化工坊","光固化 3D 打印 · 清洗机 · 固化箱",38),
    ("无线电实验室","频谱分析仪 · 示波器 · 信号源 · 射频屏蔽箱",85),
    ("机器人工作室","3D 打印 · 电机测试台 · 焊台 · 逻辑分析仪",32),
    ("社区维修角","恒温焊台 · 显微镜 · 万用表 · 精密螺丝刀",8),
    ("木作工坊","模型切割 · 台钳 · 线锯 · 打磨台",28),
    ("掌机维修站","热风枪 · 显微镜 · 可调电源 · USB 测试仪",19),
    ("工业设计室","模型打磨 · 3D 打印 · 扫描仪 · 装配台",42),
    ("音频调试室","示波器 · 音频分析仪 · 电子负载 · 静音箱",50),
    ("机械键盘社","拔轴器 · 焊台 · 万用表 · 超声波清洗机",10),
    ("数字制造中心","激光切割 · 3D 打印 · 模型拼装 · 卡尺",39),
]
REASONS = ["请补充设备开放时段及耗材收费说明。","请说明培训要求，补充可用工位数。","请核对每小时价格，注明是否包含材料。","请补全园区楼栋与到访方式。"]
REMOVED = ["设备检修中，恢复开放后请重新提交。","场地正在搬迁，请更新所在区域并重新提交。"]
ADMIN_ACTIONS = {"approve","return","remove"}

def make_data(now):
    rng = Random(20261229)
    hours = lambda n: timedelta(hours=n)
    sites, events, saves = [], [], []
    for group,(code,area,nick,*cities) in enumerate(REGIONS):
        owner = "demo_"+code
        plan = []
        for i,city in enumerate(cities):
            n = HOT.get(city, rng.randint(3,5) if i==0 else rng.randint(1,3))
            plan.extend([(city,"published")]*n)
        plan.append((cities[0],"pending"))
        if group%2 == 0 or code in {"sh","gd","zj"}:
            plan.append((cities[-1],"returned"))
        if group%3 != 1 or code in {"sh","gd","zj"}:
            plan.append((cities[0],"offline"))
        counts = Counter()
        for city,state in plan:
            idx = len(sites)+1
            j = counts[city]
            counts[city] += 1
            neighborhood = AREAS[city].split() if city in AREAS else LOCALS
            block = neighborhood[j%len(neighborhood)]
            suffix,tools,base = SPACES[(group+j*5+cities.index(city)*3)%len(SPACES)]
            alias = PREFIX[(group*3+j*7+cities.index(city))%len(PREFIX)]
            name = (block if city in AREAS and j%3==0 else city) + alias + suffix
            address = f"{area} · {block} · {nick}创意园 {chr(65+j%6)} 座 {rng.randint(1,5)} 层（模拟）"
            price = 0 if idx%14==0 else base+rng.choice([-3,0,0,2,5,10])
            actions = ["submit"]
            if idx%5 == 0 or (state=="pending" and group%4==0):
                actions += ["return","resubmit"]
            if idx%23 == 0 and state=="published":
                actions += ["approve","withdraw","resubmit"]
            if state=="published":
                actions += ["approve"]
                age = rng.randint(2,300) if j==0 and city in HOT else rng.randint(6,24*805)
            elif state=="pending":
                age = rng.randint(55,180) if group%3==0 else rng.randint(1,44)
            elif state=="returned":
                actions += ["return"]
                age = rng.randint(2,24*18)
            else:
                actions += ["approve","remove" if group%2 else "withdraw"]
                age = rng.randint(20,24*40)
            t = now-hours(age)-timedelta(minutes=rng.randrange(60))
            timeline = [t]
            for action in reversed(actions[1:]):
                t -= hours(rng.randint(48,720) if action in {"withdraw","remove"} else rng.randint(1,35))
                timeline.append(t)
            pub = None
            for version,(action,t) in enumerate(zip(actions,reversed(timeline)),1):
                actor = ARCHIVE if action in ADMIN_ACTIONS else owner
                note = rng.choice(REASONS) if action=="return" else rng.choice(REMOVED) if action=="remove" else None
                if action in ("submit","resubmit"):
                    submitted = t
                if action=="approve":
                    pub = t
                events.append([idx,local_id(actor),action,version,note,t,"none",0,t])
            sites.append([idx,local_id(owner),name,city,address,tools,price,state,state=="published",True,
                          version,note,submitted,pub,t])
    for user in PERSONAS:
        if user in (ARCHIVE,NEW):
            continue
        available = [s for s in sites if s[8] and s[1]!=local_id(user)]
        for s in rng.sample(available,121 if user==FAN else rng.randint(1,22)):
            saved = s[13] + (now-s[13])*rng.uniform(0.02,0.96)
            saves.append([local_id(user),s[0],saved])
    assert len(set((s[1],s[2],s[3]) for s in sites)) == len(sites)
    assert len({s[3] for s in sites if s[8]}) == 127
    assert all(e[5]<now and e[5]>now-timedelta(days=900) for e in events)
    return sites,events,saves

def value(x):
    if x is None:
        return "NULL"
    if isinstance(x,(int,bool)):
        return str(x)
    if isinstance(x,list):
        return "ARRAY["+",".join(value(item) for item in x)+"]::text[]"
    return "'"+str(x).replace("'","''")+"'"

def values(rows):
    return ",\n".join("("+",".join(map(value,row))+")" for row in rows)

def insert(table,columns,rows):
    names = ",".join('"'+col+'"' for col in columns.split())
    return f'INSERT INTO "{table}" ({names}) VALUES {values(rows)};'

def main():
    guard()
    if installed():
        print("national-v1 already present, leaving all records untouched.")
        return
    subjects = json.loads((OUT/"subjects.json").read_text())
    if set(subjects) != set(PERSONAS):
        raise RuntimeError("Complete provision.py first")
    actual = json.loads(sql("""SELECT json_object_agg(u.username, u.id)
        FROM user_entity u JOIN realm r ON u.realm_id=r.id
        WHERE r.name='verdure-station' AND left(u.username,5)='demo_'""",auth=True))
    if any(actual.get(user)!=str(UUID(sub)) for user,sub in subjects.items()):
        raise RuntimeError("Wrong Keycloak database")
    now = datetime.now(timezone.utc).replace(microsecond=0)
    sites,events,saves = make_data(now)
    users = []
    for i,(user,(_,nick,_)) in enumerate(PERSONAS.items()):
        uid = local_id(user)
        activity = [e[5] for e in events if e[1]==uid] + [r[2] for r in saves if r[0]==uid]
        created = min(activity,default=now)-timedelta(days=(i*9)%58+1)
        users.append([uid,ISSUER,subjects[user],user,nick+" 模拟",user+"@example.invalid",verified(user),
                      [] if user==ARCHIVE else ["User"],created,max(activity,default=now)])
    # Keep the mapping for independent checks even after users edit their own content.
    statements = [f"""
    BEGIN;
    SELECT pg_advisory_xact_lock(74796214);
    CREATE TABLE IF NOT EXISTS national_demos(batch text PRIMARY KEY, added timestamptz NOT NULL DEFAULT now(), ids integer[] NOT NULL);
    INSERT INTO national_demos (batch,ids) VALUES ('{BATCH}','{{}}');
    CREATE TEMP TABLE ids (idx integer PRIMARY KEY, studio integer UNIQUE NOT NULL) ON COMMIT DROP;
    """,insert("StationUsers","Id Issuer Subject UserName DisplayName Email EmailVerified Roles CreatedAt LastLoginAt",users)]
    registry = json.loads((ROOT/"Web/Locales/cities.json").read_text(encoding="utf-8"))
    keys = {city["zh"]:key for key,city in registry.items()}
    for idx,*row in sites:
        stmt = insert("Studios","OwnerId Name City Area Tools Price State Visible IsSample Version Note SubmittedAt PublishedAt UpdatedAt CityKey",[[*row,keys[row[2]]]])
        statements.append(f'WITH s AS ({stmt[:-1]} RETURNING "Id") INSERT INTO ids SELECT {idx},"Id" FROM s;')
    statements += [
        f"""INSERT INTO "ReviewEvents" ("StudioId","ActorId","Action","Version","Note","At","MailState","Attempts","NextTry")
        SELECT studio,actor::uuid,action,version,note,atime::timestamptz,mail,attempts,nexttry::timestamptz
        FROM (VALUES {values(events)}) AS e(idx,actor,action,version,note,atime,mail,attempts,nexttry)
        JOIN ids USING (idx) ORDER BY idx,version;""",
        f"""INSERT INTO "SavedStudios" ("UserId","StudioId","SavedAt")
        SELECT uid::uuid,studio,atime::timestamptz FROM (VALUES {values(saves)}) AS f(uid,idx,atime) JOIN ids USING (idx);
        UPDATE national_demos SET ids=(SELECT array_agg(studio ORDER BY idx) FROM ids) WHERE batch='{BATCH}';
        DO $$
        BEGIN
            IF (SELECT count(*) FROM ids)<>{len(sites)}
            OR (SELECT count(*) FROM "ReviewEvents" JOIN ids ON "StudioId"=studio)<>{len(events)}
            OR (SELECT count(*) FROM "SavedStudios" JOIN ids ON "StudioId"=studio)<>{len(saves)}
            THEN RAISE EXCEPTION 'Incomplete demo'; END IF;
        END $$;
        COMMIT;"""]
    sql("\n".join(statements))
    print(len(users)-1,"active users,",len(sites),"sites,",len(events),"events,",len(saves),"saves",Counter(s[7] for s in sites))

if __name__=="__main__":
    main()
