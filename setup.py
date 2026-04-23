"""
wanted2notion 최초 설정 스크립트
- 노션 토큰 입력받기
- 노션 DB 자동 생성
- .env 파일에 저장

실행: python3 setup.py
"""

import os
import re
import requests
from pathlib import Path

NOTION_VERSION = "2022-06-28"
ENV_FILE = Path(".env")


def get_headers(token):
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Notion-Version": NOTION_VERSION,
    }


# ── 토큰 유효성 확인 ──────────────────────────────────
def validate_token(token):
    resp = requests.get(
        "https://api.notion.com/v1/users/me", headers=get_headers(token)
    )
    return resp.status_code == 200


# ── 노션 DB 생성 ──────────────────────────────────────
def create_database(token, parent_page_id):
    url = "https://api.notion.com/v1/databases"
    payload = {
        "parent": {"type": "page_id", "page_id": parent_page_id},
        "title": [{"type": "text", "text": {"content": "채용공고 리스트"}}],
        "properties": {
            "공고명": {"title": {}},
            "회사명": {"rich_text": {}},
            "URL": {"url": {}},
            "고용형태": {
                "select": {
                    "options": [
                        {"name": "정규직", "color": "green"},
                        {"name": "인턴→정규직", "color": "blue"},
                        {"name": "계약직", "color": "red"},
                        {"name": "프리랜서", "color": "gray"},
                    ]
                }
            },
            "직무": {
                "select": {
                    "options": [
                        {"name": "PM", "color": "blue"},
                        {"name": "BD", "color": "orange"},
                        {"name": "AI 엔지니어", "color": "purple"},
                        {"name": "기타", "color": "gray"},
                    ]
                }
            },
            "끌림 정도": {
                "select": {
                    "options": [
                        {"name": "A - 꼭 지원", "color": "green"},
                        {"name": "B - 괜찮음", "color": "yellow"},
                        {"name": "C - 보류", "color": "red"},
                        {"name": "D - 마지노선", "color": "brown"},
                    ]
                }
            },
            "마감일": {"date": {}},
            "메모": {"rich_text": {}},
            "지원": {"checkbox": {}},
            "배제": {"checkbox": {}},
            "배제 이유": {
                "select": {
                    "options": [
                        {"name": "10인 이하", "color": "red"},
                        {"name": "업력 2년 이하", "color": "red"},
                        {"name": "키워드", "color": "orange"},
                        {"name": "기술스택 불일치", "color": "brown"},
                        {"name": "기타", "color": "gray"},
                    ]
                }
            },
        },
    }
    resp = requests.post(url, headers=get_headers(token), json=payload)
    resp.raise_for_status()
    return resp.json()["id"]


# ── .env 저장 ─────────────────────────────────────────
def save_env(token, database_id):
    content = f"""# wanted2notion 설정
# 이 파일을 절대 외부에 공유하지 마세요 (깃허브 업로드 금지)

NOTION_TOKEN={token}
DATABASE_ID={database_id}
"""
    ENV_FILE.write_text(content)
    print(f"  ✅ .env 파일 저장 완료\n")


# ── URL에서 페이지 ID 추출 ────────────────────────────
def extract_page_id(url_or_id):
    # UUID 형식 추출 (with or without dashes)
    match = re.search(r"([a-f0-9]{32}|[a-f0-9-]{36})", url_or_id.replace("-", ""))
    if match:
        raw = match.group(1).replace("-", "")
        return f"{raw[:8]}-{raw[8:12]}-{raw[12:16]}-{raw[16:20]}-{raw[20:]}"
    return url_or_id


# ── 메인 ─────────────────────────────────────────────
def main():
    print("=" * 50)
    print("  wanted2notion 초기 설정")
    print("=" * 50)
    print()

    # 이미 .env가 있으면 덮어쓸지 확인
    if ENV_FILE.exists():
        answer = (
            input("⚠️  .env 파일이 이미 있어요. 덮어쓸까요? (y/N): ").strip().lower()
        )
        if answer != "y":
            print("설정을 유지합니다. 종료합니다.")
            return
        print()

    # 1. 노션 토큰 입력
    print("📋 Step 1. 노션 인테그레이션 토큰 입력")
    print("   발급 방법: https://www.notion.so/my-integrations")
    print("   → '+ New integration' → 토큰 복사\n")

    while True:
        token = input("   토큰 입력 (secret_...): ").strip()
        if not token:
            print("   토큰을 입력해주세요.\n")
            continue
        print("   토큰 확인 중...")
        if validate_token(token):
            print("   ✅ 토큰 유효!\n")
            break
        else:
            print("   ❌ 토큰이 유효하지 않아요. 다시 입력해주세요.\n")

    # 2. DB를 만들 페이지 입력
    print("📋 Step 2. DB를 만들 노션 페이지 URL 또는 ID 입력")
    print("   (채용공고 DB가 생성될 부모 페이지)\n")

    while True:
        page_input = input("   페이지 URL 또는 ID: ").strip()
        if not page_input:
            print("   페이지 URL 또는 ID를 입력해주세요.\n")
            continue
        parent_page_id = extract_page_id(page_input)
        print(f"   → 페이지 ID: {parent_page_id}")
        break

    # 3. DB 생성
    print("\n📋 Step 3. 노션 DB 생성 중...")
    print("   ⚠️  페이지에 인테그레이션이 연결되어 있어야 해요.")
    print("   (페이지 우측 상단 '...' → Connections → 인테그레이션 선택)\n")

    try:
        database_id = create_database(token, parent_page_id)
        print(f"   ✅ DB 생성 완료! ID: {database_id}\n")
    except Exception as e:
        print(f"   ❌ DB 생성 실패: {e}")
        print("   → 페이지에 인테그레이션이 연결되어 있는지 확인해주세요.")
        return

    # 4. .env 저장
    print("📋 Step 4. 설정 저장 중...")
    save_env(token, database_id)

    print("=" * 50)
    print("🎉 설정 완료!")
    print()
    print("이제 다음 스크립트를 실행할 수 있어요:")
    print("  python3 bookmark_to_notion.py  — 원티드 북마크 수집")
    print("  python3 scrape_jobs.py         — 공고 상세 텍스트 추출")
    print("=" * 50)


if __name__ == "__main__":
    main()
