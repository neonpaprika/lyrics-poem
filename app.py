"""
행간 — 웹 서버

내 컴퓨터:  python app.py  (윈도우는 run.bat)  →  http://localhost:5000
Railway:    gunicorn으로 실행 (Procfile 참고)

시 짓기는 1분 가까이 걸려서, 요청을 받으면 바로 '작업 번호'를 돌려주고
뒤에서 시를 짓는다. 페이지는 2초마다 다 됐는지 물어본다.
(Railway 앞단이 60초 넘게 응답 없는 요청을 끊을 수 있어서 이렇게 함)
"""

import json
import os
import shutil
import threading
import time
from datetime import date
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

import poem_pipeline as pp

HERE = Path(__file__).parent
WEB = HERE / "web"

# 사용 제한 (처음 짓는 곡·다시 짓기만 셈. 이미 지은 곡 열기는 무제한)
PER_IP_PER_DAY = int(os.getenv("PER_IP_PER_DAY", "5"))
TOTAL_PER_DAY = int(os.getenv("TOTAL_PER_DAY", "40"))

app = Flask(__name__, static_folder=None)


# ---------------------------------------------------------------------------
# 처음 켤 때: 저장 위치가 비어 있으면 저장소에 들어 있는 기존 결과를 복사
# ---------------------------------------------------------------------------

def seed_results():
    bundled = HERE / "results"
    target = pp.RESULTS_DIR
    target.mkdir(parents=True, exist_ok=True)
    if bundled.resolve() != target.resolve() and not any(target.glob("*.json")) and bundled.exists():
        for f in bundled.glob("*.json"):
            shutil.copy(f, target / f.name)


seed_results()


# ---------------------------------------------------------------------------
# 페이지
# ---------------------------------------------------------------------------

@app.get("/")
def index():
    return send_from_directory(WEB, "index.html")


@app.get("/song")
def song():
    return send_from_directory(WEB, "song.html")


@app.get("/web/<path:name>")
def static_files(name):
    return send_from_directory(WEB, name)


# ---------------------------------------------------------------------------
# 사용 제한
# ---------------------------------------------------------------------------

_lock = threading.Lock()
_usage = {"day": None, "total": 0, "ip": {}}


def client_ip() -> str:
    fwd = request.headers.get("X-Forwarded-For", "")
    return fwd.split(",")[0].strip() if fwd else (request.remote_addr or "?")


def take_quota(ip: str) -> str | None:
    """쓸 수 있으면 None, 막히면 이유를 돌려준다."""
    with _lock:
        today = date.today().isoformat()
        if _usage["day"] != today:
            _usage.update(day=today, total=0, ip={})
        if _usage["total"] >= TOTAL_PER_DAY:
            return "오늘 지을 수 있는 시를 모두 지었어요. 내일 다시 와 주세요. (이미 지어진 시는 계속 볼 수 있어요)"
        if _usage["ip"].get(ip, 0) >= PER_IP_PER_DAY:
            return f"한 사람이 하루에 새로 지을 수 있는 시는 {PER_IP_PER_DAY}편이에요. 내일 다시 와 주세요."
        _usage["total"] += 1
        _usage["ip"][ip] = _usage["ip"].get(ip, 0) + 1
        return None


# ---------------------------------------------------------------------------
# 시 짓기 작업
# ---------------------------------------------------------------------------

_jobs: dict[str, dict] = {}   # key → {"status": running|done|error, "result"|"error", "t"}


def public(result: dict) -> dict:
    keep = ["query", "video", "videos", "comment_total", "interpretation_count", "themes", "poem", "note"]
    return {k: result.get(k) for k in keep}


def cache_path(q: str) -> Path:
    return pp.RESULTS_DIR / f"{pp.slug(q)}.json"


def _work(key: str, q: str, again: bool, regather: bool = False):
    try:
        if regather:  # 예전(영상 1개) 결과를 여러 영상 방식으로 새로
            result = pp.run(q, refresh=True)
        elif again:  # 다시 짓기: 댓글·해석은 그대로, 시만 새로
            result = json.loads(cache_path(q).read_text(encoding="utf-8"))
            result["poem"] = pp.write_poem(q, result["themes"], result.get("comments_used", []),
                                           voices=result.get("voices"))
            cache_path(q).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        else:
            result = pp.run(q)
        _jobs[key] = {"status": "done", "result": public(result), "t": time.time()}
    except SystemExit as e:            # 검색 결과 없음 같은 '정상적인 실패'
        _jobs[key] = {"status": "error", "error": str(e), "t": time.time()}
    except Exception as e:
        app.logger.exception("poem failed")
        _jobs[key] = {"status": "error", "error": f"시를 짓다가 문제가 생겼어요: {e}", "t": time.time()}


@app.post("/api/poem")
def start_poem():
    body = request.get_json(silent=True) or {}
    q = (body.get("q") or "").strip()[:100]
    again = bool(body.get("again"))
    regather = bool(body.get("regather"))
    if not q:
        return jsonify(error="곡 이름을 입력해 주세요."), 400

    # 이미 지은 곡이면 바로 돌려줌 (제한에 안 셈)
    if not again and not regather and cache_path(q).exists():
        return jsonify(status="done", result=public(json.loads(cache_path(q).read_text(encoding="utf-8"))))

    key = pp.slug(q) + (":regather" if regather else ":again" if again else "")
    job = _jobs.get(key)
    if job and job["status"] == "running":     # 누가 이미 짓는 중이면 그걸 기다림
        return jsonify(status="running", job=key)

    if again and not cache_path(q).exists():
        return jsonify(error="먼저 시를 한 번 지어야 다시 지을 수 있어요."), 400

    blocked = take_quota(client_ip())
    if blocked:
        return jsonify(error=blocked), 429

    _jobs[key] = {"status": "running", "t": time.time()}
    threading.Thread(target=_work, args=(key, q, again, regather), daemon=True).start()
    return jsonify(status="running", job=key)


@app.get("/api/job/<path:key>")
def job_status(key):
    job = _jobs.get(key)
    if not job:
        return jsonify(error="작업을 찾을 수 없어요. 다시 검색해 주세요."), 404
    if job["status"] == "running":
        return jsonify(status="running")
    if job["status"] == "error":
        return jsonify(status="error", error=job["error"])
    return jsonify(status="done", result=job["result"])


@app.get("/api/recent")
def api_recent():
    """최근에 지어진 시 (저장된 결과)."""
    d = pp.RESULTS_DIR
    files = [f for f in d.glob("*.json") if not f.name.startswith(("compare_", "mock_"))] if d.exists() else []
    files.sort(key=lambda f: f.stat().st_mtime, reverse=True)
    out = []
    for f in files[:6]:
        try:
            r = json.loads(f.read_text(encoding="utf-8"))
            lines = [l for l in r["poem"]["poem"].splitlines() if l.strip()]
            out.append({"query": r["query"], "title": r["poem"]["title"],
                        "excerpt": "\n".join(lines[:2]),
                        "interpretation_count": r.get("interpretation_count")})
        except Exception:
            continue
    return jsonify(out)


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    print(f"\n  행간이 열렸어요 →  http://localhost:{port}\n  (끄려면 이 창에서 Ctrl+C)\n")
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)
