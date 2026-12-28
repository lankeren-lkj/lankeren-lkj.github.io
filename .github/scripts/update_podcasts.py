"""把 YouTube 频道的新长视频加到 _data/podcasts.json（由 GitHub Actions 每天运行）。

中文和英文播客页都从这个文件生成。

- 只读取频道的长视频列表，不含 Shorts。
- 只添加比最新一期更新、且文件里还没有的视频；已有内容不改动。
- 简介里带 #nopodcast 的视频会跳过。
- 简介里的中文段落放到中文页，其他段落放到英文页；
  "中文标题：……" 这一行作为中文页的标题。没有中文时，中文页显示英文。
- 读取失败时直接报错退出，不改文件。
"""
import json
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

# 频道 ID UCGVAFyZgiFMJSEjpsQuRcbQ 的 "UC" 换成 "UULF"，就是只含长视频的列表
FEED = "https://www.youtube.com/feeds/videos.xml?playlist_id=UULFGVAFyZgiFMJSEjpsQuRcbQ"
DATA = Path(__file__).resolve().parents[2] / "_data" / "podcasts.json"
SKIP_TAG = "#nopodcast"
NS = {
    "a": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}


def fetch(url):
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                return r.read()
        except OSError as e:
            print(f"第 {attempt + 1} 次读取失败：{e}")
            if attempt == 3:
                sys.exit("无法读取 YouTube 列表，网站没有改动。")
            time.sleep(20 * (attempt + 1))


def parse(xml):
    videos = []
    for e in ET.fromstring(xml).findall("a:entry", NS):
        published = datetime.fromisoformat(e.findtext("a:published", "", NS))
        videos.append({
            "id": e.findtext("yt:videoId", "", NS),
            "title": e.findtext("a:title", "", NS),
            "description": e.findtext("media:group/media:description", "", NS) or "",
            "date": published.astimezone(ZoneInfo("Europe/Rome")).date().isoformat(),
            "published": published,
        })
    if not videos:
        sys.exit("YouTube 列表是空的，网站没有改动。")
    return sorted(videos, key=lambda v: v["published"])


def clean_title(text):
    return re.sub(r"(\s+#\w+)+\s*$", "", text).strip()


def clean_description(text):
    """去掉章节时间、话题标签和网址，每个非空行作为一段。"""
    out = []
    for line in text.splitlines():
        line = line.strip()
        if re.match(r"^[(\[]?\d{1,2}:\d{2}", line):
            continue
        if re.fullmatch(r"(chapters|timestamps|章节)\s*[:：]?", line, re.I):
            continue
        had_url = re.search(r"https?://\S+|www\.\S+", line)
        line = re.sub(r"https?://\S+|www\.\S+", "", line)
        line = re.sub(r"(?:(?<=\s)|^)#\w+", "", line)
        line = re.sub(r"\s{2,}", " ", line).strip()
        # "Website: https://..." 去掉网址后只剩标签，整行不要
        if not line or (had_url and (line.endswith((":", "：")) or len(line.split()) <= 3)):
            continue
        out.append(line)
    return out


def is_chinese(line):
    return len(re.findall(r"[\u4e00-\u9fff]", line)) > len(line) * 0.3


def make_episode(no, video):
    title = {"en": clean_title(video["title"])}
    text = {"en": []}
    for line in clean_description(video["description"]):
        m = re.match(r"中文标题\s*[:：]\s*(.+)", line)
        if m:
            title["zh"] = m[1]
        elif is_chinese(line):
            text.setdefault("zh", []).append(line)
        else:
            text["en"].append(line)
    return {"no": no, "id": video["id"], "date": video["date"], "title": title, "text": text}


def main():
    episodes = json.loads(DATA.read_text(encoding="utf-8"))
    known = {e["id"] for e in episodes}
    since = max(e["date"] for e in episodes)

    added = []
    for v in parse(fetch(FEED)):
        if not re.fullmatch(r"[\w-]{11}", v["id"]):
            sys.exit(f"视频 ID 不正常：{v['id']!r}，网站没有改动。")
        if v["id"] in known or v["date"] < since:
            continue
        if SKIP_TAG in v["description"].lower():
            print(f"跳过（{SKIP_TAG}）：{v['title']}")
            continue
        episodes.insert(0, make_episode(max(e["no"] for e in episodes) + 1, v))
        added.append(v["title"])

    if added:
        DATA.write_bytes((json.dumps(episodes, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        print("已添加：" + "；".join(added))
    else:
        print("没有新视频。")


if __name__ == "__main__":
    main()
