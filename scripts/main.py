"""楽天から暮らしの便利グッズを1つ選び、画像と本文を作ってInstagramに投稿する。
GitHub Actions から1日3回実行される。

必要な Secrets:
  RAKUTEN_APP_ID, RAKUTEN_ACCESS_KEY, RAKUTEN_AFFILIATE_ID, IG_USER_ID, IG_TOKEN
引数: --slot morning|noon|night   --dry-run（投稿せず画像と本文だけ作る）
"""
import argparse
import datetime as dt
import html
import json
import os
import random
import subprocess
import sys
import time
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(__file__))
from render import render  # noqa: E402
import post_ig  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONF = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
POSTED = os.path.join(ROOT, "data", "posted.json")
JST = dt.timezone(dt.timedelta(hours=9))
ENDPOINT = "https://openapi.rakuten.co.jp/ichibams/api/IchibaItem/Search/20260701"


# ---------- 楽天 ----------
def rakuten_search(keyword):
    params = {
        "applicationId": os.environ["RAKUTEN_APP_ID"],
        "affiliateId": os.environ.get("RAKUTEN_AFFILIATE_ID", ""),
        "keyword": keyword,
        "hits": 30,
        "sort": "-reviewCount",
        "imageFlag": 1,
        "availability": 1,
        "minPrice": CONF["min_price"],
        "maxPrice": CONF["max_price"],
        "format": "json",
        "formatVersion": 2,
    }
    req = urllib.request.Request(
        ENDPOINT + "?" + urllib.parse.urlencode(params),
        headers={"accessKey": os.environ["RAKUTEN_ACCESS_KEY"],
                 "Referer": CONF["site_url"], "Origin": CONF["site_url"].rstrip("/")},
    )
    data = json.load(urllib.request.urlopen(req, timeout=30))
    items = data.get("Items") or data.get("items") or []
    return [i.get("Item", i) if isinstance(i, dict) else i for i in items]


def big_image(item):
    urls = item.get("mediumImageUrls") or []
    u = urls[0] if urls else ""
    if isinstance(u, dict):
        u = u.get("imageUrl", "")
    # 楽天のサムネイルURLは _ex=128x128 などでサイズ指定されている
    return u.split("?")[0] + "?_ex=600x600" if u else ""


def pick_item(posted_codes, slot_idx):
    kws = CONF["keywords"][:]
    day = dt.datetime.now(JST).timetuple().tm_yday
    start = (day * 3 + slot_idx) % len(kws)
    order = kws[start:] + kws[:start]
    for kw in order:
        try:
            items = rakuten_search(kw["q"])
        except Exception as e:  # 1キーワードの失敗で止めない
            print("search failed", kw["q"], e)
            continue
        cands = [i for i in items
                 if i.get("itemCode") not in posted_codes
                 and float(i.get("reviewAverage") or 0) >= CONF["min_review_avg"]
                 and int(i.get("reviewCount") or 0) >= CONF["min_review_count"]
                 and big_image(i)]
        if cands:
            return kw["label"], random.choice(cands[:10])
        time.sleep(1.2)  # 楽天APIは1秒1回まで
    raise SystemExit("投稿できる商品が見つかりませんでした")


# ---------- 本文 ----------
def short_name(name, n=40):
    for sep in ["【", "［", "["]:
        if name.startswith(sep) and ("】" in name or "］" in name or "]" in name):
            for end in ["】", "］", "]"]:
                if end in name:
                    name = name.split(end, 1)[1]
                    break
    name = name.strip(" 　")
    return name if len(name) <= n else name[:n] + "…"


def build_text(kw, item, slot, no):
    t = CONF["templates"]
    name = short_name(item["itemName"])
    price = int(item.get("itemPrice") or item.get("itemPriceMin3") or 0)
    rev = float(item.get("reviewAverage") or 0)
    cnt = int(item.get("reviewCount") or 0)
    catch = random.choice(t["catch"][slot]).format(kw=kw)
    body = "\n".join([
        catch,
        "",
        f"今回は{kw}から、レビュー評価{rev:.2f}（{cnt:,}件）のこちら。",
        f"▶ {name}",
        f"▶ ¥{price:,}（税込・投稿時点）",
        "",
        random.choice(t["point"]),
        "",
        "🔗 購入はプロフィールのリンクから",
        f"　（商品一覧の No.{no:03d}）",
        "",
        "#PR " + " ".join(CONF["hashtags_fixed"] + random.sample(CONF["hashtags_pool"], 8)),
        "",
        "※楽天アフィリエイトを利用しています。価格・在庫は変わることがあります。",
    ])
    card = {"label": CONF["label"], "no": no, "catch": catch, "name": name, "price": price}
    return body, card


# ---------- 商品一覧ページ ----------
def write_index(posted):
    rows = []
    for p in reversed(posted):
        rows.append(
            f'<a class="item" href="{html.escape(p["affiliate_url"])}" rel="sponsored noopener" target="_blank">'
            f'<img src="img/{p["no"]:03d}.jpg" alt="" loading="lazy">'
            f'<span class="no">No.{p["no"]:03d}</span>'
            f'<span class="name">{html.escape(p["name"])}</span>'
            f'<span class="btn">楽天で見る</span></a>')
    page = open(os.path.join(ROOT, "scripts", "index_template.html"), encoding="utf-8").read()
    page = page.replace("{{ITEMS}}", "\n".join(rows)).replace("{{TITLE}}", CONF["page_title"])
    open(os.path.join(ROOT, "docs", "index.html"), "w", encoding="utf-8").write(page)


def git(*args):
    subprocess.run(["git", *args], cwd=ROOT, check=True)


def wait_public(url, timeout=420):
    end = time.time() + timeout
    while time.time() < end:
        try:
            req = urllib.request.Request(url, headers={"Cache-Control": "no-cache"})
            if urllib.request.urlopen(req, timeout=20).status == 200:
                return
        except Exception:
            pass
        time.sleep(15)
    raise SystemExit(f"画像が公開されませんでした: {url}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slot", default="noon", choices=["morning", "noon", "night"])
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    posted = json.load(open(POSTED, encoding="utf-8")) if os.path.exists(POSTED) else []
    no = (posted[-1]["no"] + 1) if posted else 1
    kw, item = pick_item({p["code"] for p in posted}, ["morning", "noon", "night"].index(a.slot))
    caption, card = build_text(kw, item, a.slot, no)
    card["image"] = big_image(item)

    img_rel = f"docs/img/{no:03d}.jpg"
    os.makedirs(os.path.join(ROOT, "docs", "img"), exist_ok=True)
    render(card, os.path.join(ROOT, img_rel))
    open(os.path.join(ROOT, "data", "last_caption.txt"), "w", encoding="utf-8").write(caption)
    print(caption)
    if a.dry_run:
        return

    rec = {"no": no, "code": item["itemCode"], "name": card["name"], "keyword": kw,
           "affiliate_url": item.get("affiliateUrl") or item.get("itemUrl"),
           "price": card["price"], "posted_at": dt.datetime.now(JST).isoformat(timespec="minutes")}
    posted.append(rec)
    json.dump(posted, open(POSTED, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    write_index(posted)
    git("add", "-A")
    git("commit", "-m", f"No.{no:03d} {card['name'][:30]}")
    git("push")

    img_url = CONF["site_url"].rstrip("/") + f"/img/{no:03d}.jpg"
    wait_public(img_url)
    mid, link = post_ig.post(img_url, caption)
    rec["permalink"] = link
    json.dump(posted, open(POSTED, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    git("add", "-A")
    git("commit", "-m", f"No.{no:03d} posted")
    git("push")
    print("posted", link)


if __name__ == "__main__":
    main()
