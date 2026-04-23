"""
공통 설정 로더
.env 파일에서 NOTION_TOKEN과 DATABASE_ID를 읽어옴
"""

import os
from pathlib import Path


def load_env(env_path=".env"):
    """간단한 .env 파일 파서 (python-dotenv 없이)"""
    path = Path(env_path)
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


load_env()

NOTION_TOKEN = os.environ.get("NOTION_TOKEN", "")
DATABASE_ID = os.environ.get("DATABASE_ID", "")

if not NOTION_TOKEN or not DATABASE_ID:
    raise EnvironmentError(
        "\n❌ 설정이 없어요!\n"
        "   아직 setup.py를 실행하지 않았다면: python3 setup.py\n"
        "   또는 .env 파일에 NOTION_TOKEN과 DATABASE_ID를 입력해주세요."
    )

NOTION_HEADERS = {
    "Authorization": f"Bearer {NOTION_TOKEN}",
    "Content-Type": "application/json",
    "Notion-Version": "2022-06-28",
}
