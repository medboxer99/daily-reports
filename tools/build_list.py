"""r/ 아래 파일로 list.json 을 만들고, 사이트에 올릴 폴더(_site)를 꾸린다 — Pages 워크플로가 부른다.

GitHub Pages 한도(1GB) 안에 들도록 최신 날짜부터 BUDGET 까지만 _site 에 넣는다(저장소엔 compact 워크플로가 정리할 때까지 남음).
"""
import json, os, re, shutil, sys
from collections import defaultdict

BUDGET = 900 * 1024 * 1024
root, out = sys.argv[1] if len(sys.argv) > 1 else ".", sys.argv[2] if len(sys.argv) > 2 else "_site"
days = defaultdict(list)
for dp, _, fs in os.walk(os.path.join(root, "r")):
    for f in fs:
        m = re.fullmatch(r"(.+)-(\d{12}|\d{4})(?:-\d+)?\.bin", f)   # 보낸 때 YYYYMMDDHHMM (옛 이름은 HHMM)
        if not m:
            continue
        rel = os.path.relpath(os.path.join(dp, f), root).replace(os.sep, "/")[:-4]
        y, mo, d = rel.split("/")[1:4]
        size = os.path.getsize(os.path.join(dp, f)) + (os.path.getsize(os.path.join(dp, f[:-4] + ".cap"))
                                                       if os.path.exists(os.path.join(dp, f[:-4] + ".cap")) else 0)
        sent = m.group(2) if len(m.group(2)) == 12 else f"{y}{mo}{d}{m.group(2)}"
        days[f"{y}-{mo}-{d}"].append({"b": m.group(1), "t": sent[-4:], "w": sent, "f": rel, "s": size})
shutil.rmtree(out, ignore_errors=True)
os.makedirs(out)
for f in ("index.html", "site.json", "check.bin", ".nojekyll"):
    shutil.copy(os.path.join(root, f), out)
total, lst = 0, []
for d in sorted(days, reverse=True):
    items = sorted(days[d], key=lambda i: i["w"], reverse=True)
    s = sum(i["s"] for i in items)
    if total + s > BUDGET:
        print(f"용량 한도로 {d} 이전은 사이트에서 뺌")
        break
    total += s
    lst.append({"d": d, "items": [{k: i[k] for k in ("b", "t", "w", "f")} for i in items]})
    for i in items:
        for ext in (".bin", ".cap"):
            src = os.path.join(root, i["f"] + ext)
            if os.path.exists(src):
                dst = os.path.join(out, i["f"] + ext)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy(src, dst)
json.dump(lst, open(os.path.join(out, "list.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print(f"{len(lst)}일 {sum(len(x['items']) for x in lst)}개 {total / 1e6:.0f}MB")
