#!/usr/bin/env python3
"""B站 CS2 鸣潮/原神/绝区零/战双/二次元 免费鸡蛋 MOD 雷达抓取脚本（自动接入本机达妮娅登录态 + 并发提速）"""
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

if sys.stdout is not None and hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

OUT_DIR = Path(__file__).resolve().parent

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
MIXIN_TAB = [
    46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35,
    27, 43, 5, 49, 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13,
    37, 48, 7, 16, 24, 55, 40, 61, 26, 17, 0, 1, 60, 51, 30, 4,
    22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36, 20, 34, 44, 52,
]

DEFAULT_KEYWORDS = [
    "CS2社区服免费鸡蛋",
    "CS2 鸣潮 免费鸡蛋",
    "CS2 原神 免费鸡蛋",
    "CS2 绝区零 免费鸡蛋",
    "CS2 战双 免费鸡蛋",
    "CS2 星穹铁道 免费鸡蛋",
    "CS2 蔚蓝档案 免费鸡蛋",
    "CS2 明日方舟 免费鸡蛋",
    "CS2 二次元 免费鸡蛋",
    "CS2 鸣潮 mod",
    "CS2 原神 mod",
    "CS2 绝区零 mod",
    "CS2 战双 mod",
    "CS2 免费鸡蛋 限时",
]


def _load_dania_cookie() -> str:
    return ""


def get_json(url, extra=None, timeout=12.0):
    h = {"User-Agent": UA, "Referer": "https://search.bilibili.com/"}
    if extra:
        h.update(extra)
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", errors="replace"))


def get_wbi_key(extra):
    d = get_json("https://api.bilibili.com/x/web-interface/nav", extra)
    wbi = (d.get("data") or {}).get("wbi_img") or {}
    img = wbi.get("img_url", "").rsplit("/", 1)[-1].split(".")[0]
    sub = wbi.get("sub_url", "").rsplit("/", 1)[-1].split(".")[0]
    raw = img + sub
    return "".join(raw[i] for i in MIXIN_TAB if i < len(raw))[:32]


def sign_wbi(params, key):
    p = dict(params)
    p["wts"] = str(int(time.time()))
    p = dict(sorted(p.items()))
    clean = {k: re.sub(r"[!'()*]", "", str(v)) for k, v in p.items()}
    qs = urllib.parse.urlencode(clean)
    w_rid = hashlib.md5((qs + key).encode("utf-8")).hexdigest()
    return qs + "&w_rid=" + w_rid


def clean_html(s):
    return re.sub(r"<[^>]+>", "", str(s or "")).strip()


def extract_clues(text):
    clues = []
    # 1. Capture netdisk URLs (and attach adjacent extraction code if present)
    url_pat = r"https?://[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]+"
    for m in re.finditer(url_pat, text, flags=re.IGNORECASE):
        u = m.group(0).rstrip(".,);】》")
        if any(skip in u.lower() for skip in ("bilibili.com", "b23.tv", "hdslb.com")):
            continue
        # Check for extraction code within 36 chars after URL
        after = text[m.end(): m.end() + 36]
        pm = re.search(r"(?:提取码|口令|密码|码)[：:\s]*([A-Za-z0-9]{4,8})", after, flags=re.IGNORECASE)
        if pm and "pwd=" not in u.lower():
            pwd = pm.group(1)
            if "pan.baidu.com" in u.lower():
                sep = "&" if "?" in u else "?"
                u = f"{u}{sep}pwd={pwd}"
            else:
                u = f"{u} 提取码:{pwd}"
        if u not in clues:
            clues.append(u)
    # 2. Standalone extraction codes / QQ groups
    for pat in [
        r"(?:提取码|口令|码)[：:\s]*[A-Za-z0-9]{4,8}",
        r"(?:群|QQ群|Q群|企鹅群|交流群|频道)[：:\s]*\d{6,11}",
    ]:
        for m in re.findall(pat, text, flags=re.IGNORECASE):
            if m not in clues:
                clues.append(m)
    return clues[:6]


def fetch_detail(bvid, aid, extra):
    desc, pinned = "", ""
    try:
        v = get_json(f"https://api.bilibili.com/x/web-interface/view?bvid={bvid}", extra, timeout=12.0)
        desc = (v.get("data") or {}).get("desc") or ""
        aid = (v.get("data") or {}).get("aid") or aid
    except Exception:
        pass
    try:
        if aid:
            r = get_json(f"https://api.bilibili.com/x/v2/reply?type=1&oid={aid}&sort=2&ps=5", extra, timeout=12.0)
            data = r.get("data") or {}
            top = (data.get("upper") or {}).get("top") or (data.get("top") or {}).get("upper")
            if top:
                pinned = ((top.get("content") or {}).get("message") or "").strip()
            elif data.get("replies"):
                # Also scan top 5 replies for pan links if pinned doesn't have one
                for rep in data["replies"][:5]:
                    msg = ((rep.get("content") or {}).get("message") or "").strip()
                    if any(h in msg.lower() for h in ("pan.baidu.com", "pan.quark.cn", "123pan", "lanzou", "提取码")):
                        pinned = msg
                        break
                if not pinned:
                    pinned = ((data["replies"][0].get("content") or {}).get("message") or "").strip()
    except Exception:
        pass
    return desc, pinned, extract_clues(desc + "\n" + pinned)


def search_mods(keywords=None, per_kw=12, fetch_details=True, max_details=50):
    extra = {}
    dania_ck = _load_dania_cookie()
    if dania_ck:
        extra["Cookie"] = dania_ck
    else:
        try:
            spi = get_json("https://api.bilibili.com/x/frontend/finger/spi", timeout=4.0)
            b3 = (spi.get("data") or {}).get("b_3", "")
            b4 = (spi.get("data") or {}).get("b_4", "")
            if b3:
                extra["Cookie"] = f"buvid3={b3}; buvid4={b4}"
        except Exception:
            pass

    wbi_key = get_wbi_key(extra)
    if not keywords:
        keywords = list(DEFAULT_KEYWORDS)

    seen = {}
    tasks = [(kw, om) for kw in keywords for om in ("totalrank", "pubdate")]

    def _do_search(kw, om):
        qs = sign_wbi({
            "search_type": "video",
            "keyword": kw,
            "order": om,
            "page": 1,
            "page_size": per_kw,
        }, wbi_key)
        d = get_json("https://api.bilibili.com/x/web-interface/wbi/search/type?" + qs, extra, timeout=12.0)
        return kw, (d.get("data") or {}).get("result") or []

    with ThreadPoolExecutor(max_workers=10) as pool:
        futs = [pool.submit(_do_search, kw, om) for kw, om in tasks]
        for fut in as_completed(futs):
            try:
                kw, res = fut.result()
                for item in res:
                    bvid = item.get("bvid")
                    if not bvid or bvid in seen:
                        continue
                    title = clean_html(item.get("title", ""))
                    tl = title.lower()
                    if not any(k in tl for k in ["cs2", "csgo", "exg", "mod", "鸡蛋", "改模", "替换", "皮肤", "自定义动画", "武器展示", "社区服"]):
                        continue
                    pub = item.get("pubdate") or 0
                    pub_str = datetime.fromtimestamp(pub).strftime("%Y-%m-%d") if pub else ""
                    pic = item.get("pic") or ""
                    if pic.startswith("//"):
                        pic = "https:" + pic
                    tags = [tg for tg in [
                        "鸣潮", "战双", "原神", "绝区零", "星铁", "星穹铁道", "蔚蓝档案", "碧蓝档案", "明日方舟",
                        "守岸人", "今汐", "长离", "椿", "菲比", "爱弥斯", "卡提希娅", "弗洛洛", "露西亚", "阿尔法", "比安卡",
                        "免费鸡蛋", "限时",
                    ] if tg in title]
                    seen[bvid] = {
                        "bvid": bvid,
                        "aid": item.get("aid"),
                        "title": title,
                        "author": item.get("author", ""),
                        "pubdate": pub,
                        "pub_str": pub_str,
                        "play": item.get("play", 0),
                        "duration": item.get("duration", ""),
                        "pic": pic,
                        "url": f"https://www.bilibili.com/video/{bvid}/",
                        "tags": tags,
                        "matched_kw": kw,
                        "desc": clean_html(item.get("description", "")),
                        "pinned_comment": "",
                        "clues": [],
                    }
            except Exception as e:
                print(f"[WARN] search: {e}")

    def rank(x):
        score = 0
        t = x["title"]
        if "免费鸡蛋" in t or "鸡蛋" in t:
            score += 50
        if any(w in t for w in ["鸣潮", "战双", "原神", "绝区零", "星铁", "星穹铁道", "蔚蓝档案", "碧蓝档案", "明日方舟", "守岸人", "今汐", "长离", "椿", "爱弥斯", "卡提希娅", "露西亚", "阿尔法", "比安卡"]):
            score += 45
        if "限时" in t:
            score += 15
        return (score, x["pubdate"])

    items = sorted(seen.values(), key=rank, reverse=True)
    if fetch_details and items:
        targets = items[:max_details]
        with ThreadPoolExecutor(max_workers=6) as pool:
            fmap = {pool.submit(fetch_detail, it["bvid"], it["aid"], extra): it for it in targets}
            for fut in as_completed(fmap):
                it = fmap[fut]
                try:
                    desc, pinned, clues = fut.result()
                    if desc:
                        it["desc"] = desc[:300]
                    it["pinned_comment"] = pinned[:300]
                    it["clues"] = clues
                except Exception:
                    pass

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "bili_mods_cache.json").write_text(json.dumps({
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "auth_mode": "dania_cookie" if dania_ck else "anon",
        "count": len(items),
        "items": items,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# B站 CS2 鸣潮 / 原神 / 绝区零 / 战双 / 二次元「免费鸡蛋」MOD 扒取清单",
        f"> 更新时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | 共收录 {len(items)} 条 | 登录态：{'达妮娅已登录' if dania_ck else '匿名'}",
        "",
    ]
    for idx, it in enumerate(items, 1):
        tag_s = " ".join(f"[{t}]" for t in it["tags"]) if it["tags"] else ""
        lines.append(f"## {idx}. {it['title']} {tag_s}")
        lines.append(f"- UP主：{it['author']} | 发布：{it['pub_str']} | 播放：{it['play']} | 链接：{it['url']}")
        if it["clues"]:
            lines.append("- 识别到的下载线索/提取码/群号：" + " | ".join(it["clues"]))
        if it["pinned_comment"]:
            c_clean = it["pinned_comment"].replace("\n", " ")[:180]
            lines.append(f"- 置顶/热评：{c_clean}")
        lines.append("")
    (OUT_DIR / "免费鸡蛋Mod清单.md").write_text("\n".join(lines), encoding="utf-8")
    return items


if __name__ == "__main__":
    items = search_mods()
    with_link = [x for x in items if any(c.startswith("http") for c in x["clues"])]
    pan_links = [x for x in items if any(any(h in c.lower() for h in ("pan.baidu.com", "pan.quark.cn", "123pan", "lanzou")) for c in x["clues"])]
    print(f"TOTAL={len(items)} WITH_LINK={len(with_link)} PAN_LINKS={len(pan_links)}")
    for it in pan_links[:25]:
        p_url = next((c for c in it["clues"] if any(h in c.lower() for h in ("pan.baidu.com", "pan.quark.cn", "123pan", "lanzou"))), it["clues"][0])
        print(f"  {it['pub_str']} | {it['bvid']} | {it['title'][:36]} | {p_url}")
