"""把 YouTube 频道的新长视频加到 podcasts.html（由 GitHub Actions 每天运行）。

- 只读取频道的长视频列表，不含 Shorts。
- 只添加比页面上最新一期更新、且页面里还没有的视频；已有内容不改动。
- 简介里带 #nopodcast 的视频会跳过。
- 读取失败时直接报错退出，不改网页。
"""
import html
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
PAGE = Path(__file__).resolve().parents[2] / "podcasts.html"
SKIP_TAG = "#nopodcast"
NS = {
    "a": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}

BLOCK = """<!-- ===== Podcast {no:02d} ===== -->
    <details class="essay" open>
      <summary class="essay-summary">
<span class="essay-click">
        <h3 class="essay-title">Podcast {no:02d} — {title}</h3>
        <div class="essay-meta">{date}</div>
 </span>
      </summary>

      <div class="essay-content">

{paragraphs}<div class="project-video">
  <iframe
    src="https://www.youtube.com/embed/{video_id}?enablejsapi=1"
    title="Podcast {no:02d} — {title}"
    loading="lazy"
    allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
    referrerpolicy="strict-origin-when-cross-origin"
    allowfullscreen>
  </iframe>
</div>

         <p>
         ***
        </p>
      </div>
    </details>

"""


def fetch(url):
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                return r.read()
        except OSError as e:
            print(f"第 {attempt + 1} 次读取失败：{e}")
            if attempt == 3:
                sys.exit("无法读取 YouTube 列表，网页没有改动。")
            time.sleep(20 * (attempt + 1))


def parse(xml):
    videos = []
    for e in ET.fromstring(xml).findall("a:entry", NS):
        published = datetime.fromisoformat(e.findtext("a:published", "", NS))
        videos.append({
            "id": e.findtext("yt:videoId", "", NS),
            "title": e.findtext("a:title", "", NS),
            "description": e.findtext("media:group/media:description", "", NS) or "",
            "published": published.astimezone(ZoneInfo("Europe/Rome")),
        })
    if not videos:
        sys.exit("YouTube 列表是空的，网页没有改动。")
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
        if re.fullmatch(r"(chapters|timestamps)\s*:?", line, re.I):
            continue
        had_url = re.search(r"https?://\S+|www\.\S+", line)
        line = re.sub(r"https?://\S+|www\.\S+", "", line)
        line = re.sub(r"(?:(?<=\s)|^)#\w+", "", line)
        line = re.sub(r"\s{2,}", " ", line).strip()
        # "Website: https://..." 去掉网址后只剩标签，整行不要
        if not line or (had_url and (line.endswith(":") or len(line.split()) <= 3)):
            continue
        out.append(line)
    return out


def format_date(d):
    suffix = "th" if 11 <= d.day <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(d.day % 10, "th")
    months = ("January February March April May June July August September "
              "October November December").split()
    return f"{d.day}{suffix} {months[d.month - 1]}, {d.year}"


def newest_date(page):
    m = re.search(r'class="essay-meta">(\d+)\w\w (\w+), (\d{4})<', page)
    if not m:
        sys.exit("podcasts.html 里找不到最新一期的日期，网页没有改动。")
    return datetime.strptime(" ".join(m.groups()), "%d %B %Y").date()


def add(page, video):
    numbers = [int(n) for n in re.findall(r"<!-- ===== Podcast (\d+) ===== -->", page)]
    if not numbers:
        sys.exit("podcasts.html 的结构变了，找不到插入位置，网页没有改动。")
    block = BLOCK.format(
        no=max(numbers) + 1,
        title=html.escape(clean_title(video["title"])),
        date=format_date(video["published"]),
        video_id=video["id"],
        paragraphs="".join(f"<p>\n{html.escape(p, quote=False)}\n</p>\n\n"
                           for p in clean_description(video["description"])),
    )
    page = page.replace('<details class="essay" open>', '<details class="essay">')
    at = page.index("<!-- ===== Podcast ")
    return page[:at] + block + page[at:]


def main():
    raw = PAGE.read_bytes().decode("utf-8")
    newline = "\r\n" if "\r\n" in raw else "\n"
    page = raw.replace("\r\n", "\n")
    since = newest_date(page)

    added = []
    for v in parse(fetch(FEED)):
        if not re.fullmatch(r"[\w-]{11}", v["id"]):
            sys.exit(f"视频 ID 不正常：{v['id']!r}，网页没有改动。")
        if v["id"] in page or v["published"].date() < since:
            continue
        if SKIP_TAG in v["description"].lower():
            print(f"跳过（{SKIP_TAG}）：{v['title']}")
            continue
        page = add(page, v)
        added.append(v["title"])

    if added:
        PAGE.write_bytes(page.replace("\n", newline).encode("utf-8"))
        print("已添加：" + "；".join(added))
    else:
        print("没有新视频。")


if __name__ == "__main__":
    main()
