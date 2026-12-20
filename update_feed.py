#!/usr/bin/env python3
"""Perbarui feed.json untuk aplikasi Flickers dari RSS. Hanya pustaka standar Python."""
import hashlib, html, json, re, sys, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

UA = "Mozilla/5.0 (compatible; FlickersFeedBot/1.0)"
NS = {"media": "http://search.yahoo.com/mrss/", "atom": "http://www.w3.org/2005/Atom",
      "content": "http://purl.org/rss/1.0/modules/content/", "dc": "http://purl.org/dc/elements/1.1/"}

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read()

def strip(text, n=240):
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= n else text[: n - 1].rsplit(" ", 1)[0] + "…"

def iso(s):
    if not s:
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        dt = parsedate_to_datetime(s)
    except Exception:
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except Exception:
            return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def find_image(it):
    for tag in ("media:content", "media:thumbnail"):
        for el in it.findall(tag, NS):
            u = el.get("url")
            if u and u.startswith("http"):
                return u
    for el in it.findall("enclosure"):
        if (el.get("type") or "").startswith("image") and el.get("url"):
            return el.get("url")
    blob = (it.findtext("content:encoded", "", NS) or "") + (it.findtext("description") or "")
    m = re.search(r'<img[^>]+src=["\']([^"\']+)', html.unescape(blob))
    return m.group(1) if m and m.group(1).startswith("http") else None

def parse(xml_bytes):
    root = ET.fromstring(xml_bytes)
    items = root.findall(".//item")
    if items:
        for it in items:
            yield dict(title=it.findtext("title"), link=(it.findtext("link") or "").strip(),
                       desc=it.findtext("description") or it.findtext("content:encoded", "", NS),
                       date=it.findtext("pubDate") or it.findtext("dc:date", None, NS), image=find_image(it))
    else:  # Atom
        for e in root.findall("atom:entry", NS):
            l = e.find("atom:link", NS)
            yield dict(title=e.findtext("atom:title", "", NS), link=(l.get("href") if l is not None else ""),
                       desc=e.findtext("atom:summary", "", NS) or e.findtext("atom:content", "", NS),
                       date=e.findtext("atom:updated", None, NS) or e.findtext("atom:published", None, NS),
                       image=None)

def main():
    cfg = json.load(open("feeds.json", encoding="utf-8"))
    data = json.load(open("feed.json", encoding="utf-8"))
    posts = {p["id"]: p for p in data["posts"]}
    known = {a["username"] for a in data["accounts"]}
    added = 0
    for f in cfg["feeds"]:
        try:
            entries = list(parse(fetch(f["url"])))[: cfg["per_feed"]]
        except Exception as ex:
            print(f"[GAGAL] {f['name']}: {ex}", file=sys.stderr)
            continue
        if f["username"] not in known:
            data["accounts"].append({"name": f["name"], "username": f["username"],
                                     "category": f["category"], "avatarUrl": ""})
            known.add(f["username"])
        for e in entries:
            if not e["title"] or not e["link"]:
                continue
            pid = hashlib.sha1(e["link"].encode()).hexdigest()[:11]
            if pid in posts:
                continue
            posts[pid] = {"id": pid, "sourceName": f["name"], "username": f["username"], "platform": "Web",
                          "publishedAt": iso(e["date"]), "title": strip(e["title"], 160),
                          "summary": strip(e["desc"]) or strip(e["title"]), "url": e["link"],
                          "category": f["category"], "images": [e["image"]] if e["image"] else []}
            added += 1
        print(f"[OK] {f['name']}: {len(entries)} entri")
    data["posts"] = sorted(posts.values(), key=lambda p: p["publishedAt"], reverse=True)[: cfg["max_posts"]]
    data["generatedAt"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    json.dump(data, open("feed.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"Selesai. Post baru: {added}, total: {len(data['posts'])}")

if __name__ == "__main__":
    main()
