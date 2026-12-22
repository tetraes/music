import json, random, re, time

from gemini import ask_json

KEEP = 12  # 1回で追加する問題数の上限
ASK = 15   # 重複や不合格で減る分を見込んで、少し多めに作ってもらう
ROUNDS = 2

facts = [l.strip() for l in open("data/music_facts.txt", encoding="utf-8") if l.strip() and not l.startswith("#")]
bank = json.load(open("data/trivia.json", encoding="utf-8"))
seen = {b["q"] for b in bank}
factset = set(facts)
total_added = 0
errors = []


def make():
    global total_added
    # 新しい事実を中心に、古いものも少し混ぜる
    pool = facts[-60:] + random.sample(facts[:-60], min(len(facts[:-60]), 60))
    old = [b["q"] for b in bank][-40:]
    prompt = f"""あなたは音楽クイズの作問者です。次の【事実リスト】に書かれている事実だけを使い、4択の裏話クイズを日本語で{ASK}問作ってください。
- 事実リストに無い内容は絶対に使わない。1問につき、使った事実を1行選ぶ。
- 選択肢は4つ。正解以外の3つは、同じ種類の「ありそうな別の語句」にする。ただし、事実として正解になってしまうものは入れない。
- 問題文に答えそのものを含めない。問題文は100文字以内。
- 順位・再生回数・人数など時間で変わる情報は、問題文に日付(事実に書かれた日付)を入れる。
- 恋愛・家族・病気・私生活に関する問題は作らない。
- 聞き方をばらばらにする(タイアップ先、制作の裏話、記録、由来、初披露の場、受賞など)。
- 解説(explain)は、答えの理由や補足を自分の言葉で1〜2文。
- 次の既出問題と重複しない: {json.dumps(old, ensure_ascii=False)}
出力はJSON配列のみ: [{{"q":"問題文","options":["A","B","C","D"],"answer":"正解(optionsのどれかと完全一致)","explain":"解説","fact":"使った事実の行を、一字一句そのままコピー"}}]

【事実リスト】
{chr(10).join(pool)}"""
    items = ask_json(prompt)
    added = 0
    for it in items if isinstance(items, list) else []:
        if added >= KEEP:
            break
        try:
            q, ans, opts = it["q"].strip(), it["answer"].strip(), [str(x).strip() for x in it["options"]]
            fact, explain = it["fact"].strip(), it["explain"].strip()
        except Exception:
            continue
        # 自動チェック: 根拠の事実が実在する / 選択肢が4つで正解を含む / 答えが問題文に出ていない
        if fact not in factset or len(opts) != 4 or len(set(opts)) != 4 or ans not in opts:
            continue
        if not q or q in seen or ans in q or len(q) > 120:
            continue
        m = re.search(r"\(出典: ([^)]+)\)\s*$", fact)
        bank.append({"q": q, "options": opts, "answer": ans, "explain": explain, "source": m.group(1) if m else "ネット記事"})
        seen.add(q)
        added += 1
    print(f"added {added}")
    total_added += added


if len(facts) < 5:
    raise SystemExit("事実が少なすぎます。先に update_knowledge.py を動かしてください")

for _ in range(ROUNDS):
    try:
        make()
        json.dump(bank, open("data/trivia.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    except SystemExit as e:
        print("skip", e)
        errors.append(str(e))
    time.sleep(15)  # 無料枠の回数制限に引っかからないように間をあける

print(f"added {total_added}, total {len(bank)}")
if total_added == 0:
    msg = "1問も追加できませんでした: " + " / ".join(errors)
    print("::error::" + msg[:400])
    raise SystemExit(msg)
