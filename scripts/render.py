"""投稿画像（1080x1350）を作る。
使い方: python render.py post.json out.jpg
post.json: {"label","catch","name","price","points"(任意),"image"(商品画像のパスかURL),"no"}
"""
import io
import json
import sys
import urllib.request

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1350
BG = (246, 241, 232)        # 生成り
INK = (51, 47, 42)          # 墨
ACCENT = (196, 106, 63)     # テラコッタ
SUB = (126, 117, 105)
FONT_DIR = "/usr/share/fonts/opentype/noto/"


def font(weight, size):
    return ImageFont.truetype(FONT_DIR + f"NotoSansCJK-{weight}.ttc", size, index=0)  # index0=JP


def wrap(draw, text, fnt, max_w, max_lines):
    lines, cur = [], ""
    for ch in text:
        if ch == "\n":
            lines.append(cur); cur = ""; continue
        if draw.textlength(cur + ch, font=fnt) > max_w:
            lines.append(cur); cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1][:-1] + "…"
    return lines


def load_image(src):
    if src.startswith("http"):
        req = urllib.request.Request(src, headers={"User-Agent": "Mozilla/5.0"})
        data = urllib.request.urlopen(req, timeout=30).read()
        return Image.open(io.BytesIO(data)).convert("RGB")
    return Image.open(src).convert("RGB")


def render(post, out):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)

    # 上部ラベル
    f_label = font("Medium", 30)
    label = post.get("label", "暮らしの便利グッズ")
    no = post.get("no")
    d.text((80, 70), label, font=f_label, fill=ACCENT)
    if no:
        t = f"No.{no:03d}"
        d.text((W - 80 - d.textlength(t, font=f_label), 70), t, font=f_label, fill=SUB)
    d.line((80, 122, W - 80, 122), fill=(220, 210, 195), width=2)

    # キャッチコピー（最大2行）
    # 1行に収まるなら最大64pxまで、収まらなければ「\n」か自動折り返しで2行
    catch = post["catch"]
    size = 64
    if "\n" not in catch:
        while size > 50 and d.textlength(catch, font=font("Bold", size)) > W - 160:
            size -= 2
    f_catch = font("Bold", size)
    lines = wrap(d, catch, f_catch, W - 160, 2)
    y = 160 if len(lines) == 2 else 200
    for ln in lines:
        d.text((80, y), ln, font=f_catch, fill=INK)
        y += 88

    # 商品画像カード
    card_top = 360
    card = (80, card_top, W - 80, card_top + 660)
    d.rounded_rectangle(card, 36, fill=(255, 255, 255))
    pimg = load_image(post["image"])
    pimg.thumbnail((620, 600), Image.LANCZOS)
    px = (W - pimg.width) // 2
    py = card_top + (660 - pimg.height) // 2
    im.paste(pimg, (px, py))

    # 商品名（最大2行）
    f_name = font("Medium", 36)
    y = card_top + 660 + 40
    for ln in wrap(d, post["name"], f_name, W - 160, 2):
        d.text((80, y), ln, font=f_name, fill=INK)
        y += 52

    # 価格
    f_price = font("Bold", 56)
    f_small = font("Regular", 28)
    price = f"¥{int(post['price']):,}"
    d.text((80, 1185), price, font=f_price, fill=ACCENT)
    pw = d.textlength(price, font=f_price)
    d.text((80 + pw + 14, 1212), "税込・投稿時点", font=f_small, fill=SUB)

    # フッター
    f_foot = font("Medium", 28)
    d.rounded_rectangle((80, 1272, 160, 1312), 8, fill=INK)
    d.text((96, 1275), "PR", font=f_foot, fill=(255, 255, 255))
    d.text((180, 1276), "購入はプロフィールのリンクから", font=f_foot, fill=SUB)

    im.save(out, quality=92)


if __name__ == "__main__":
    post = json.load(open(sys.argv[1], encoding="utf-8"))
    render(post, sys.argv[2])
    print("saved", sys.argv[2])
