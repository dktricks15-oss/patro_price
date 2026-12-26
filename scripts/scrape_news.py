#!/usr/bin/env python3
"""Fetch Nepali news RSS feeds and emit compact news.json for NepaliPatro."""

from __future__ import annotations

import argparse
import concurrent.futures
import email.utils
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

MAX_FEED_BYTES = 2 * 1024 * 1024
ALLOWED_OG_DOMAINS = (
    "onlinekhabar.com",
    "ratopati.com",
    "setopati.com",
    "nepalkhabar.com",
    "bbc.co.uk",
    "bbc.com",
    "technologykhabar.com",
)

FEEDS = [
    ("अनलाइन खबर", "https://www.onlinekhabar.com/feed", ""),
    ("रातोपाटी", "https://www.ratopati.com/feed", ""),
    ("सेतोपाटी", "https://www.setopati.com/feed", ""),
    ("नेपालखबर", "https://nepalkhabar.com/feed", ""),
    ("बीबीसी नेपाली", "https://feeds.bbci.co.uk/nepali/rss.xml", "world"),
    ("टेक्नोलोजी खबर", "https://technologykhabar.com/feed/", "tech"),
]

# Ordered most-specific first; fallback is default_cat or "politics".
CAT_RULES = [
    ("sports", ("खेलकुद", "खेलकूद", "क्रिकेट", "फुटबल", "भलिबल", "ओडीआई", "लिग", "म्याच", "sports", "cricket", "football")),
    ("tech", ("प्रविधि", "टेक्नोलोजी", "साइबर", "एआई", "सफ्टवेयर", "इन्टरनेट", "मोबाइल", "खगोल", "अन्तरिक्ष", "tech", "cyber")),
    ("health", ("स्वास्थ्य", "अस्पताल", "चिकित्सा", "रोग", "औषधि", "खोप", "प्रदूषण", "आयुर्वेद", "health", "medical")),
    ("economy", ("अर्थ", "बजार", "बैंक", "सेयर", "नेप्से", "सुन", "चाँदी", "मुद्रा", "रेमिट्यान्स", "इन्धन", "तेल", "बजेट", "कर", "व्यापार", "कर्पोरेट", "अटो", "economy", "business")),
    ("entertainment", ("मनोरञ्जन", "चलचित्र", "फिल्म", "संगीत", "गीत", "कलाकार", "कन्सर्ट", "कथायेँ", "महोत्सव", "entertainment", "cinema", "music")),
    ("literature", ("साहित्य", "कविता", "कवि", "उपन्यास", "कथा", "पुस्तक", "विमोचन", "literature")),
    ("world", ("विश्व", "अन्तर्राष्ट्रिय", "अमेरिका", "चीन", "भारत", "युरोप", "रूस", "युक्रेन", "इजरायल", "गाजा", "world", "international")),
    ("politics", ("राजनीति", "सरकार", "संसद", "मन्त्री", "प्रधानमन्त्री", "राष्ट्रपति", "दल", "निर्वाचन", "चुनाव", "प्रदेश", "अध्यादेश", "politics")),
]

CAT_IMG = {
    "politics": "news-politics",
    "sports": "news-sports",
    "tech": "news-tech",
    "health": "news-air-health",
    "economy": "news-gold-silver",
    "entertainment": "news-music-festival",
    "world": "news-world",
    "literature": "news-literature",
}

NP_DIGITS = str.maketrans("0123456789", "०१२३४५६७८९")
IMG_URL_RE = re.compile(r"https?://[^\s\"'<>]+\.(?:jpg|jpeg|png|webp)(?:\?[^\s\"'<>]*)?", re.I)
OG_IMG_RE = re.compile(
    r"""<meta[^>]+(?:property|name)=["'](?:og:image|twitter:image)["'][^>]+content=["'](https?://[^"']+)["']"""
    r"""|<meta[^>]+content=["'](https?://[^"']+)["'][^>]+(?:property|name)=["'](?:og:image|twitter:image)["']""",
    re.I,
)
UA = "Mozilla/5.0 (NepaliPatro-NewsBot)"


def to_np(n: int) -> str:
    return str(max(0, int(n))).translate(NP_DIGITS)


def nepali_ago(ts: float, now: float) -> str:
    mins = max(1, int((now - ts) // 60))
    if mins < 60:
        return f"{to_np(mins)} मिनेट अघि"
    hours = mins // 60
    if hours < 24:
        return f"{to_np(hours)} घण्टा अघि"
    return f"{to_np(hours // 24)} दिन अघि"


def classify(cats: list[str], title: str, default_cat: str) -> str:
    haystack = (" ".join(cats) + " " + title).lower()
    for cat, keywords in CAT_RULES:
        if any(k in haystack for k in keywords):
            return cat
    return default_cat or "politics"


def extract_img(el: ET.Element) -> str:
    raw = html.unescape(ET.tostring(el, encoding="unicode"))
    m = IMG_URL_RE.search(raw)
    if m:
        url = m.group(0).strip()
        if url.startswith("http://"):
            url = "https://" + url[7:]
        return url
    return ""


def is_allowed_og_url(page_url: str) -> bool:
    parsed = urllib.parse.urlparse(page_url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("https", "http") or not host:
        return False
    return any(host == d or host.endswith("." + d) for d in ALLOWED_OG_DOMAINS)


def fetch_og_image(page_url: str) -> str:
    if not is_allowed_og_url(page_url):
        return ""
    try:
        req = urllib.request.Request(page_url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=8) as resp:
            if not is_allowed_og_url(resp.geturl()):
                return ""
            chunk = resp.read(32768).decode("utf-8", "ignore")
        m = OG_IMG_RE.search(chunk)
        if m:
            url = html.unescape((m.group(1) or m.group(2) or "").strip())
            if url.startswith("http://"):
                url = "https://" + url[7:]
            return url
    except Exception:
        return ""
    return ""


def parse_ts(pub_date: str, fallback: float) -> float:
    if not pub_date:
        return fallback
    try:
        dt = email.utils.parsedate_to_datetime(pub_date.strip())
        return dt.timestamp()
    except (TypeError, ValueError):
        return fallback


def parse_feed(xml_bytes: bytes, source: str, default_cat: str, now: float) -> list[dict]:
    if len(xml_bytes) > MAX_FEED_BYTES:
        raise ValueError("feed exceeds max size")
    head = xml_bytes[:4096].upper()
    if b"<!DOCTYPE" in head or b"<!ENTITY" in head:
        raise ValueError("disallowed XML declaration")
    root = ET.fromstring(xml_bytes)
    items = []
    for idx, el in enumerate(root.findall(".//item")):
        title = html.unescape(re.sub(r"\s+", " ", el.findtext("title") or "")).strip()
        link = (el.findtext("link") or "").strip()
        if not title:
            continue
        cats = [c.text.strip() for c in el.findall("category") if c.text and c.text.strip()]
        cat = classify(cats, title, default_cat)
        # Preserve feed order when pubDate is missing by stepping back 60s per item.
        ts = parse_ts(el.findtext("pubDate") or "", now - idx * 60)
        ts = min(ts, now)
        items.append({
            "t": title,
            "s": source,
            "ago": nepali_ago(ts, now),
            "img": CAT_IMG[cat],
            "imgUrl": extract_img(el),
            "cat": cat,
            "ts": int(ts),
            "url": link,
        })
    return items


def fill_missing_images(items: list[dict]) -> None:
    missing = [it for it in items if not it.get("imgUrl") and it.get("url")]
    if not missing:
        return
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda it: fetch_og_image(it["url"]), missing))
    for it, img_url in zip(missing, results):
        if img_url:
            it["imgUrl"] = img_url


def fetch_all(now: float | None = None, limit: int = 60, with_og: bool = True) -> list[dict]:
    now = now or time.time()
    collected: list[dict] = []
    for source, url, default_cat in FEEDS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=12) as resp:
                collected.extend(parse_feed(resp.read(MAX_FEED_BYTES + 1), source, default_cat, now))
        except Exception as exc:
            print(f"warn: failed {source} ({url}): {exc}", file=sys.stderr)

    collected.sort(key=lambda x: x["ts"], reverse=True)
    seen: set[str] = set()
    out: list[dict] = []
    for item in collected:
        key = re.sub(r"\s+", " ", item["t"]).strip()
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
        if len(out) >= limit:
            break
    if with_og:
        fill_missing_images(out)
    for item in out:
        if not item.get("imgUrl"):
            item.pop("imgUrl", None)
    return out


def self_test() -> None:
    now = 1_700_000_000.0
    assert nepali_ago(now - 540, now) == "९ मिनेट अघि"
    assert nepali_ago(now - 7200, now) == "२ घण्टा अघि"
    assert nepali_ago(now - 86400, now) == "१ दिन अघि"
    assert classify(["खेलकुद"], "क्रिकेट जित", "") == "sports"
    assert classify([], "नयाँ चलचित्र", "") == "entertainment"
    assert classify([], "अन्य समाचार", "world") == "world"

    sample_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <rss><channel>
      <item>
        <title>  A &amp; B क्रिकेट  </title>
        <link>https://example.com/1</link>
        <category>खेलकुद</category>
        <description>&lt;img src="https://cdn.example.com/pic.jpg"&gt;</description>
      </item>
      <item><title>B</title><link>https://example.com/2</link></item>
    </channel></rss>""".encode("utf-8")
    parsed = parse_feed(sample_xml, "टेस्ट", "politics", now)
    assert len(parsed) == 2
    assert parsed[0]["t"] == "A & B क्रिकेट"
    assert parsed[0]["cat"] == "sports" and parsed[0]["img"] == "news-sports"
    assert parsed[0]["imgUrl"] == "https://cdn.example.com/pic.jpg"
    assert parsed[1]["cat"] == "politics" and parsed[1]["imgUrl"] == ""
    assert is_allowed_og_url("https://www.onlinekhabar.com/2026/12/test")
    assert not is_allowed_og_url("http://169.254.169.254/latest/meta-data/")
    assert not is_allowed_og_url("https://evil.example.com/a")
    try:
        parse_feed(b"<!DOCTYPE x [<!ENTITY e 'a'>]><rss/>", "test", "", now)
        raise AssertionError("doctype should be rejected")
    except ValueError:
        pass
    print("self-test passed")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="output/news.json")
    parser.add_argument("--limit", type=int, default=60)
    parser.add_argument("--test", action="store_true")
    args = parser.parse_args()

    if args.test:
        self_test()
        return 0

    items = fetch_all(limit=args.limit)
    if not items:
        print("error: no news items fetched from any feed", file=sys.stderr)
        return 1

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, separators=(",", ":"))
    with_img = sum(1 for x in items if x.get("imgUrl"))
    print(f"wrote {len(items)} items ({with_img} with imgUrl) to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
