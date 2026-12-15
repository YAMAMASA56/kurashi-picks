"""Instagram API（統合ログイン／システムユーザートークン）で画像1枚を投稿する。
環境変数: IG_USER_ID, IG_TOKEN
使い方: python post_ig.py <公開画像URL> <caption.txt>
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request

API = "https://graph.facebook.com/v23.0"


def call(method, path, **params):
    params["access_token"] = os.environ["IG_TOKEN"]
    data = urllib.parse.urlencode(params).encode()
    url = f"{API}/{path}"
    if method == "GET":
        req = urllib.request.Request(url + "?" + data.decode())
    else:
        req = urllib.request.Request(url, data=data, method="POST")
    try:
        return json.load(urllib.request.urlopen(req, timeout=60))
    except urllib.error.HTTPError as e:
        raise SystemExit(f"API error {e.code}: {e.read().decode()}")


def post(image_url, caption):
    uid = os.environ["IG_USER_ID"]
    c = call("POST", f"{uid}/media", image_url=image_url, caption=caption)
    cid = c["id"]
    for _ in range(20):  # コンテナの処理完了を待つ
        s = call("GET", cid, fields="status_code")
        if s.get("status_code") == "FINISHED":
            break
        if s.get("status_code") == "ERROR":
            raise SystemExit(f"container error: {s}")
        time.sleep(5)
    r = call("POST", f"{uid}/media_publish", creation_id=cid)
    link = call("GET", r["id"], fields="permalink").get("permalink")
    return r["id"], link


if __name__ == "__main__":
    caption = open(sys.argv[2], encoding="utf-8").read()
    mid, link = post(sys.argv[1], caption)
    print(json.dumps({"media_id": mid, "permalink": link}, ensure_ascii=False))
