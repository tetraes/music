import json, os, urllib.request

URL = "https://rss.marketingtools.apple.com/api/v2/jp/music/most-played/50/songs.json"
with urllib.request.urlopen(URL) as r:
    feed = json.load(r)["feed"]["results"]

songs = [{"rank": i + 1, "title": s["name"], "artist": s["artistName"],
          "img": s["artworkUrl100"]} for i, s in enumerate(feed)]

os.makedirs("data", exist_ok=True)
with open("data/ranking.json", "w", encoding="utf-8") as f:
    json.dump(songs, f, ensure_ascii=False, indent=2)
