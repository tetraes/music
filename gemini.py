"""Gemini API を呼ぶ共通部品。混み合っていたら待ち直し、だめなら別のモデルに切り替える"""
import json, os, re, sys, time, urllib.error, urllib.request

KEY = os.environ["GEMINI_API_KEY"]
BASE = "https://generativelanguage.googleapis.com/v1beta"
_models = None
_bad = set()


def fail(msg):
    """失敗の理由を、GitHubの画面（Annotations）にそのまま出して終了する"""
    print("::error::" + str(msg).replace("\n", " ")[:300])
    sys.exit(msg)
  # この実行中に何度も失敗したモデル（次からは後回しにする）


def models():
    """使うモデルの候補を、優先順に返す（最新のflash → 1つ前のflash → 最新のflash-lite）"""
    global _models
    if _models:
        return _models
    env = os.environ.get("GEMINI_MODEL")
    if env:
        _models = [env]
        return _models
    req = urllib.request.Request(f"{BASE}/models?pageSize=200", headers={"x-goog-api-key": KEY})
    try:
        items = json.load(urllib.request.urlopen(req, timeout=60)).get("models", [])
    except urllib.error.HTTPError as e:
        fail(f"モデル一覧を取れませんでした HTTP {e.code}: {e.read().decode()[:300]}")
    names = [m["name"].split("/")[-1] for m in items if "generateContent" in m.get("supportedGenerationMethods", [])]
    ver = lambda n: [int(x) for x in re.findall(r"\d+", n)]
    flash = sorted([n for n in names if re.fullmatch(r"gemini-[\d.]+-flash", n)], key=ver, reverse=True)
    lite = sorted([n for n in names if re.fullmatch(r"gemini-[\d.]+-flash-lite", n)], key=ver, reverse=True)
    _models = flash[:2] + lite[:1]
    if not _models:
        other = [n for n in names if "flash" in n and not re.search(r"image|tts|live|audio|thinking", n)]
        _models = sorted(other)[-2:]
    if not _models:
        fail("使えるモデルが見つかりません: " + ", ".join(names[:20]))
    print("models:", _models)
    return _models


def ask_json(prompt, timeout=180):
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }).encode()
    last = ""
    order = [m for m in models() if m not in _bad] + [m for m in models() if m in _bad]
    for model in order:
        for attempt in range(3):
            req = urllib.request.Request(
                f"{BASE}/models/{model}:generateContent", data=body,
                headers={"Content-Type": "application/json", "x-goog-api-key": KEY})
            try:
                res = json.load(urllib.request.urlopen(req, timeout=timeout))
                return json.loads(res["candidates"][0]["content"]["parts"][0]["text"])
            except urllib.error.HTTPError as e:
                last = f"{model} HTTP {e.code}: {e.read().decode()[:300]}"
                print("retry:", last)
                quota = e.code == 429 and re.search(r"limit: 0|PerDay|per day|RESOURCE_EXHAUSTED", last, re.I)
                if quota and re.search(r"limit: 0|PerDay|per day", last, re.I):
                    _bad.add(model)
                    break  # 1日の上限や、無料枠が0のモデルは、待っても直らないので次へ
                if e.code in (429, 500, 503) and attempt < 2:
                    time.sleep(20 * (attempt + 1))  # 20秒、40秒と待ち時間を延ばす
                    continue
                _bad.add(model)
                break  # 次のモデルへ
            except (json.JSONDecodeError, KeyError, IndexError) as e:
                last = f"{model} 返答を読めませんでした: {type(e).__name__}"
                print("retry:", last)
                _bad.add(model)
                break
    fail("生成に失敗: " + last)
