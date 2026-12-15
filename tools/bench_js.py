"""Times YouTube's JS challenge solving with Deno and with QuickJS-ng on a real player.

    python tools/bench_js.py DENO_EXE QJS_EXE
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request

from yt_dlp_ejs.yt.solver import core, lib

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130 Safari/537.36"}


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read().decode()


def script(data):
    return f"""{lib()}
function require(name) {{ const r = (lib?.lib ?? lib)[name]; if (!r) throw `Missing library: ${{name}}`; return r; }}
if (typeof structuredClone !== "function") {{ function structuredClone(x) {{ return JSON.parse(JSON.stringify(x)); }} }}
{core()}
console.log(JSON.stringify(jsc.default({json.dumps(data)})));
"""


def run(kind, exe, code):
    t = time.time()
    if kind == "deno":
        p = subprocess.run([exe, "run", "--ext=js", "--no-code-cache", "--no-prompt", "--no-remote", "--no-lock",
                            "--node-modules-dir=none", "--no-config", "--no-npm", "--cached-only", "-"],
                           input=code, capture_output=True, text=True, encoding="utf-8")
    else:
        f = tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8")
        f.write(code)
        f.close()
        p = subprocess.run([exe, "--script", f.name], capture_output=True, text=True, encoding="utf-8")
        os.unlink(f.name)
    dt = time.time() - t
    if p.returncode or p.stderr.strip():
        print(kind, "ERROR", p.returncode, p.stderr[-800:])
    return dt, json.loads(p.stdout or "{}")


def main(deno, qjs):
    page = get("https://www.youtube.com/iframe_api")
    pid = re.search(r"player\\?/([0-9a-fA-F]{8})\\?/", page).group(1)
    player = get(f"https://www.youtube.com/s/player/{pid}/player_ias.vflset/en_US/base.js")
    print("player", pid, len(player) // 1000, "kB")
    reqs = [{"type": "n", "challenges": ["ZdZIqFPQK-Ty8wId", "4GMrWHyKI5cEvhDO"]},
            {"type": "sig", "challenges": ["".join(chr(65 + (i * 7) % 26) for i in range(100))]}]
    out = {}
    for kind, exe in (("deno", deno), ("qjs", qjs)):
        dt, res = run(kind, exe, script({"type": "player", "player": player, "requests": reqs,
                                         "output_preprocessed": True}))
        pre = res.get("preprocessed_player")
        dt2, res2 = run(kind, exe, script({"type": "preprocessed", "preprocessed_player": pre, "requests": reqs})) \
            if pre else (0, {})
        out[kind] = (res.get("responses"), res2.get("responses"))
        print(f"{kind:5} first video {dt:6.2f}s   next videos (cached player) {dt2:6.2f}s   {res.get('type')}")
    print("same answers:", out["deno"] == out["qjs"])
    print(json.dumps(out["qjs"])[:400])


if __name__ == "__main__":
    main(*sys.argv[1:])
