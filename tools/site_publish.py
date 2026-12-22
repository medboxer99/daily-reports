"""텔레그램으로 보낸 리포트를 비밀번호 사이트(medboxer99/daily-reports, GitHub Pages)에도 올린다 (2026-12-22).

원본은 이 파일 하나 — PC(파이썬\\퀀트\\site_publish.py)와 GitHub 봇 리포마다 같은 사본을 둔다. 고치면 모두 복사할 것.

    publish(path, bot, caption)   # 실패해도 예외를 밖으로 내지 않는다(텔레그램 전송에 영향 없음)

- 비밀번호: 환경변수 SITE_PASSWORD (PC 는 '파이썬\\krx 수급데이터\\.env', GitHub 은 Secrets). 없으면 아무것도 안 함.
- 암호화: PBKDF2-SHA256(비밀번호, SALT, ITER) → AES-256-GCM. 파일 = IV 12바이트 + 암호문(gzip 한 HTML).
  사이트(index.html)가 같은 SALT·ITER 로 브라우저에서 푼다 — 셋 중 하나를 바꾸면 index.html·site.json 도 같이.
- 올리기: 저장소를 파일 없이 얕게 받아(--filter=blob:none --sparse) 새 파일 두 개만 커밋·푸시.
  인증 = SITE_DEPLOY_KEY(GitHub Actions, 쓰기 deploy key) 또는 PC 의 gh 로그인 토큰.
- 위치: r/<기준일 YYYY/MM/DD>/<bot>-<보낸 때 YYYYMMDDHHMM>.bin (리포트) + .cap (텔레그램 캡션, 같은 방식으로 암호화).
  기준일 = asof 인자, 없으면 파일 이름의 날짜(시장종합_20261221 · 미국데일리_261218 · 추가상장_260621-261221 의 끝 날짜),
  그것도 없거나 이상하면 보낸 날(2026-12-22 사용자 요청: 글 날짜 = 리포트 기준일).
"""
from __future__ import annotations

import gzip
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone

REPO = "medboxer99/daily-reports"
SALT = bytes.fromhex("828898ce610ae14f13ff20fba8d84699")
ITER = 600_000
KST = timezone(timedelta(hours=9))
_KEY: dict[str, bytes] = {}


def _key(pw: str) -> bytes:
    if pw not in _KEY:
        _KEY[pw] = hashlib.pbkdf2_hmac("sha256", pw.encode(), SALT, ITER, 32)
    return _KEY[pw]


def encrypt(data: bytes, pw: str) -> bytes:
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError:                                   # 다른 PC 에 아직 없으면 한 번 설치
        subprocess.run([sys.executable.replace("pythonw.exe", "python.exe"), "-m", "pip", "install", "--quiet",
                        "cryptography"], capture_output=True, timeout=300,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    iv = os.urandom(12)
    return iv + AESGCM(_key(pw)).encrypt(iv, data, None)


def _git(args: list[str], cwd: str | None = None, env: dict | None = None) -> str:
    r = subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, text=True, timeout=180,
                       encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode:
        raise RuntimeError(f"git {args[0]} 실패: {(r.stderr or r.stdout).strip()[-300:]}")
    return r.stdout


def _remote(tmp: str) -> tuple[str, dict]:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    key = os.environ.get("SITE_DEPLOY_KEY", "").strip()
    if key:                                               # GitHub Actions
        kf = os.path.join(tmp, "deploy_key")
        with open(kf, "w", newline="\n") as f:
            f.write(key + "\n")
        os.chmod(kf, 0o600)
        env["GIT_SSH_COMMAND"] = f'ssh -i "{kf}" -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new'
        return f"git@github.com:{REPO}.git", env
    tok = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=30,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip()
    if not tok:
        raise RuntimeError("gh 로그인 토큰 없음(gh auth login 필요)")
    return f"https://x-access-token:{tok}@github.com/{REPO}.git", env


def base_date(path: str, when: datetime) -> datetime:
    """파일 이름에서 리포트 기준일을 찾는다. 보낸 날 기준 10일 전 ~ 다음 날 사이만 믿는다."""
    name = os.path.basename(path)
    cands = re.findall(r"(?<!\d)(20\d{6})(?!\d)", name) or ["20" + x for x in re.findall(r"(?<!\d)(\d{6})(?!\d)", name)]
    for c in reversed(cands):
        try:
            d = datetime.strptime(c, "%Y%m%d").replace(tzinfo=KST)
        except ValueError:
            continue
        if timedelta(days=-1) <= when - d <= timedelta(days=10):
            return d
    return when


def _publish(path: str, bot: str, caption: str, when: datetime | None, asof: datetime | None = None) -> str:
    pw = os.environ.get("SITE_PASSWORD", "").strip()
    if not pw:
        return "SITE_PASSWORD 없음 - 건너뜀"
    when = (when or datetime.now(KST)).astimezone(KST)
    with open(path, "rb") as f:
        body = encrypt(gzip.compress(f.read(), 6), pw)
    cap = encrypt(gzip.compress(caption.encode("utf-8")), pw)
    rel = f"r/{(asof or base_date(path, when)):%Y/%m/%d}"
    name = f"{bot}-{when:%Y%m%d%H%M}"
    tmp = tempfile.mkdtemp(prefix="site_")
    try:
        url, env = _remote(tmp)
        repo = os.path.join(tmp, "repo")
        _git(["clone", "--quiet", "--depth", "1", "--filter=blob:none", "--sparse", url, repo], env=env)
        os.makedirs(os.path.join(repo, *rel.split("/")), exist_ok=True)
        base = os.path.join(repo, *rel.split("/"), name)
        n = 2
        while os.path.exists(base + ".bin"):              # 같은 분에 두 번 보낸 경우
            base = os.path.join(repo, *rel.split("/"), f"{name}-{n}")
            n += 1
        for ext, data in ((".bin", body), (".cap", cap)):
            with open(base + ext, "wb") as f:
                f.write(data)
        _git(["-c", "user.name=report-bot", "-c", "user.email=report-bot@users.noreply.github.com",
              "add", "--sparse", rel], cwd=repo, env=env)
        _git(["-c", "user.name=report-bot", "-c", "user.email=report-bot@users.noreply.github.com",
              "commit", "--quiet", "-m", f"{bot} {when:%Y-%m-%d %H:%M}"], cwd=repo, env=env)
        for i in range(5):                                # 다른 봇이 동시에 올리면 받아서 다시
            try:
                _git(["push", "--quiet", "origin", "HEAD:main"], cwd=repo, env=env)
                break
            except RuntimeError:
                if i == 4:
                    raise
                time.sleep(3 * (i + 1))
                _git(["pull", "--quiet", "--rebase", "origin", "main"], cwd=repo, env=env)
        return f"사이트 올림 {rel}/{os.path.basename(base)} ({len(body) / 1e6:.1f}MB)"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _say(log, msg: str) -> None:
    try:                                                  # 로그 출력이 실패해도(콘솔 인코딩 등) 봇에 오류를 넘기지 않는다
        log(msg)
    except Exception:                                     # noqa: BLE001
        try:
            log(msg.encode("ascii", "replace").decode())
        except Exception:                                 # noqa: BLE001
            pass


def publish(path: str, bot: str, caption: str = "", when: datetime | None = None, log=print,
            asof: datetime | None = None) -> bool:
    try:
        _say(log, _publish(path, bot, caption, when, asof))
        return True
    except Exception as exc:                              # noqa: BLE001
        _say(log, f"사이트 올리기 실패(텔레그램은 그대로): {str(exc)[:300]}")
        return False


if __name__ == "__main__":                                # python site_publish.py <파일> <봇> [캡션] [YYYY-mm-dd HH:MM]
    w = datetime.strptime(sys.argv[4], "%Y-%m-%d %H:%M").replace(tzinfo=KST) if len(sys.argv) > 4 else None
    sys.exit(0 if publish(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "", w) else 1)
