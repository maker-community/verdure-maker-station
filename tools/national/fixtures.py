"""Fictional local-only data for the Verdure Station development stack."""
import csv
from pathlib import Path
import subprocess
import uuid

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts" / "national"
ACCOUNTS = OUT / "accounts.csv"
ISSUER = "http://localhost:18180/realms/verdure-station"
BATCH = "national-v1"
ARCHIVE = "demo_archive"
FAN = "demo_fan"
NEW = "demo_new"

# City names match NormalizeCity. Sites and addresses are imaginary.
REGIONS = [row.split() for row in """
bj 北京 星桥 北京
tj 天津 海河 天津
he 河北 石榴 石家庄 唐山 秦皇岛 保定 廊坊
sx 山西 云杉 太原 大同 晋中 运城
nm 内蒙古 牧风 呼和浩特 包头 鄂尔多斯 呼伦贝尔
ln 辽宁 海岬 沈阳 大连 鞍山 丹东
jl 吉林 雾松 长春 吉林 延吉
hl 黑龙江 冰凌 哈尔滨 齐齐哈尔 牡丹江 大庆
sh 上海 浦帆 上海
js 江苏 苏木 南京 苏州 无锡 常州 南通 扬州 徐州
zj 浙江 青禾 杭州 宁波 温州 嘉兴 金华 绍兴 台州
ah 安徽 松果 合肥 芜湖 蚌埠 黄山
fj 福建 鹭羽 福州 厦门 泉州 漳州
jx 江西 瓷音 南昌 赣州 九江 景德镇
sd 山东 海盐 济南 青岛 烟台 潍坊 威海 临沂
ha 河南 星野 郑州 洛阳 开封 新乡 南阳
hb 湖北 江豚 武汉 宜昌 襄阳 荆州
hn 湖南 湘竹 长沙 株洲 湘潭 衡阳
gd 广东 南风 广州 深圳 佛山 东莞 珠海 中山 惠州 汕头
gx 广西 桂子 南宁 桂林 柳州 北海
hi 海南 椰影 海口 三亚 儋州
cq 重庆 山岚 重庆
sc 四川 锦墨 成都 绵阳 德阳 宜宾 乐山
gz 贵州 云石 贵阳 遵义 安顺
yn 云南 暖阳 昆明 大理 丽江 曲靖
xz 西藏 雪松 拉萨 林芝 日喀则
sn 陕西 唐豆 西安 宝鸡 咸阳 延安
gs 甘肃 飞沙 兰州 天水 酒泉 敦煌
qh 青海 湟水 西宁 海东 格尔木
nx 宁夏 沙枣 银川 吴忠 中卫
xj 新疆 胡杨 乌鲁木齐 喀什 伊宁 克拉玛依
tw 台湾 海棠 台北 台中 高雄 新竹
hk 香港 渔灯 香港
mo 澳门 浪花 澳门
""".strip().splitlines()]
PERSONAS = {"demo_"+k:(area, nickname, "、".join(cities)) for k,area,nickname,*cities in REGIONS}
PERSONAS.update({FAN:("跨城收藏","巡游","收藏分页"), NEW:("新用户","初芽","空白账号"),
                 ARCHIVE:("历史审核","历史审核员","已停用")})

def local_id(user):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, ISSUER+"/"+BATCH+"/"+user))

def verified(user):
    return user not in {NEW, "demo_xj", "demo_gx", "demo_jl", ARCHIVE}

def credentials():
    with ACCOUNTS.open(encoding="utf-8-sig") as f:
        return {r["用户名"]: r["密码"] for r in csv.DictReader(f)}

def compose(*args, stdin="", env=None):
    proc = subprocess.run(["docker","compose","-f","compose.yaml",*args], cwd=ROOT,
                          input=stdin.encode(), capture_output=True, env=env)
    if proc.returncode:
        raise RuntimeError(f"compose {args[0]} failed: {proc.stderr.decode(errors='replace')[-700:]}")
    return proc.stdout.decode("utf-8").strip()

def sql(query, auth=False):
    service, user = ("authdb","keycloak") if auth else ("db","station")
    return compose("exec","-T",service,"psql","-X","-qAt","-v","ON_ERROR_STOP=1","-U",user,"-d",user,stdin=query)

def guard():
    import json
    rows = compose("ps","--format","json").splitlines()
    if not rows or any(json.loads(row)["Project"] != "verdure-station" for row in rows):
        raise RuntimeError("Only the local verdure-station compose project is supported")
    if compose("port","identity","8080") != "127.0.0.1:18180":
        raise RuntimeError("Expected local development Keycloak")
    if compose("exec","-T","web","printenv","Oidc__Authority","ReviewMail__Mode","Database__SeedSamples").splitlines() != [ISSUER,"Pickup","true"]:
        raise RuntimeError("Require the local sample stack with pickup mail")
    if sql("SELECT current_database()") != "station":
        raise RuntimeError("Expected station database")

def installed():
    return sql("""SELECT to_regclass('public.national_demos') IS NOT NULL""") == "t" and (
        sql(f"SELECT count(*) FROM national_demos WHERE batch='{BATCH}'") == "1")
