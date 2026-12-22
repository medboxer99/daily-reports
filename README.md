# daily-reports

텔레그램 봇 리포트 모음(날짜별). 리포트는 모두 비밀번호로 암호화(AES-256-GCM, PBKDF2-SHA256 600,000회)돼 있어 이 저장소에는 암호문만 있다.

- 올리기: `tools/site_publish.py` (봇마다 사본)
- 목록·배포: `.github/workflows/pages.yml` → `tools/build_list.py`
- 정리: `.github/workflows/compact.yml` (매달)
