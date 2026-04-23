"""
노션 DB 채용공고 → 상세 텍스트 추출 후 노션 페이지에 삽입

실행 전 setup.py를 먼저 실행해주세요.
실행: python3 scrape_jobs.py
"""

import re
import time
import requests
from playwright.sync_api import sync_playwright
from bs4 import BeautifulSoup
from config import DATABASE_ID, NOTION_HEADERS

SKIP_IF_CONTENT_EXISTS = True

# 섹션 제목 이모지 매핑
SECTION_EMOJI = {
    "주요업무": "💼",
    "자격요건": "✅",
    "우대사항": "⭐",
    "혜택 및 복지": "🎁",
    "복지": "🎁",
    "채용 전형": "📋",
    "전형 절차": "📋",
}


# ── 노션 DB에서 공고 목록 가져오기 ───────────────────
def get_job_pages():
    pages = []
    url = f"https://api.notion.com/v1/databases/{DATABASE_ID}/query"
    payload = {}
    while True:
        resp = requests.post(url, headers=NOTION_HEADERS, json=payload)
        resp.raise_for_status()
        data = resp.json()
        pages.extend(data["results"])
        if not data.get("has_more"):
            break
        payload["start_cursor"] = data["next_cursor"]
    return pages


# ── 노션 페이지 본문이 이미 있는지 확인 ──────────────
def has_content(page_id):
    url = f"https://api.notion.com/v1/blocks/{page_id}/children"
    resp = requests.get(url, headers=NOTION_HEADERS)
    resp.raise_for_status()
    return len(resp.json().get("results", [])) > 0


# ── 텍스트를 1900자 단위로 분할해 paragraph 블록 생성 ─
def make_paragraph_blocks(text):
    CHUNK = 1900
    blocks = []
    for chunk in [text[i : i + CHUNK] for i in range(0, len(text), CHUNK)]:
        if chunk.strip():
            blocks.append(
                {
                    "object": "block",
                    "type": "paragraph",
                    "paragraph": {
                        "rich_text": [{"type": "text", "text": {"content": chunk}}]
                    },
                }
            )
    return blocks


# ── HTML → 구조화된 노션 블록 변환 (원티드 전용) ──────
def html_to_notion_blocks(html):
    soup = BeautifulSoup(html, "html.parser")
    blocks = []

    # ── 1. 상단 소개글 파싱 ───────────────────────────
    # wrapper div 안에서 첫 번째 span (섹션 div 이전 텍스트)
    wrapper = soup.select_one("[class*='paragraph__wrapper']")
    if wrapper:
        # <br> → \n 변환
        for br in wrapper.find_all("br"):
            br.replace_with("\n")

        # 섹션 div 이전 텍스트만 추출
        intro_parts = []
        for child in wrapper.children:
            if getattr(child, "name", None) == "div":
                break
            text = child.get_text(separator="").strip()
            if text:
                intro_parts.append(text)

        intro_text = "\n".join(intro_parts).strip()
        if intro_text:
            for chunk in [
                intro_text[i : i + 1900] for i in range(0, len(intro_text), 1900)
            ]:
                blocks.append(
                    {
                        "object": "block",
                        "type": "callout",
                        "callout": {
                            "rich_text": [{"type": "text", "text": {"content": chunk}}],
                            "icon": {"type": "emoji", "emoji": "🏢"},
                            "color": "gray_background",
                        },
                    }
                )

    # ── 2. 각 섹션 파싱 ───────────────────────────────
    # class에 'paragraph__' 포함하고 'wrapper' 미포함인 div
    all_divs = soup.select("[class*='paragraph__']")
    sections = [
        d
        for d in all_divs
        if any("paragraph__" in c and "wrapper" not in c for c in d.get("class", []))
    ]

    for section in sections:
        h3 = section.find("h3")
        if not h3:
            continue

        section_title = h3.get_text(strip=True)
        emoji = SECTION_EMOJI.get(section_title, "📌")

        # 섹션 제목 → heading_2
        blocks.append(
            {
                "object": "block",
                "type": "heading_2",
                "heading_2": {
                    "rich_text": [
                        {
                            "type": "text",
                            "text": {"content": f"{emoji} {section_title}"},
                        }
                    ]
                },
            }
        )

        # <br> → \n 변환 후 텍스트 추출
        for br in section.find_all("br"):
            br.replace_with("\n")

        # h3 제외하고 텍스트 추출
        h3.decompose()
        raw_text = section.get_text(separator="").strip()
        lines = [l.strip() for l in raw_text.split("\n") if l.strip()]

        for line in lines:
            # 불릿 항목 (•, -, □, ▲ 등으로 시작)
            if re.match(r"^[•\-\*□▲▶►✓]", line):
                clean = re.sub(r"^[•\-\*□▲▶►✓]\s*", "", line).strip()
                if clean:
                    blocks.append(
                        {
                            "object": "block",
                            "type": "bulleted_list_item",
                            "bulleted_list_item": {
                                "rich_text": [
                                    {"type": "text", "text": {"content": clean[:1900]}}
                                ]
                            },
                        }
                    )
            # 소제목 ([대괄호로 감싸진 경우])
            elif re.match(r"^\[.+\]$", line):
                blocks.append(
                    {
                        "object": "block",
                        "type": "heading_3",
                        "heading_3": {
                            "rich_text": [
                                {"type": "text", "text": {"content": line[:1900]}}
                            ]
                        },
                    }
                )
            # 주석 (※ 로 시작)
            elif line.startswith("※"):
                blocks.append(
                    {
                        "object": "block",
                        "type": "paragraph",
                        "paragraph": {
                            "rich_text": [
                                {
                                    "type": "text",
                                    "text": {"content": line[:1900]},
                                    "annotations": {"color": "gray"},
                                }
                            ]
                        },
                    }
                )
            # 일반 텍스트
            else:
                blocks.extend(make_paragraph_blocks(line))

        # 섹션 구분선
        blocks.append({"object": "block", "type": "divider", "divider": {}})

    return blocks


# ── 구조화된 블록을 노션에 삽입 ──────────────────────
def insert_to_notion(page_id, blocks):
    url = f"https://api.notion.com/v1/blocks/{page_id}/children"
    BATCH = 100
    for i in range(0, len(blocks), BATCH):
        resp = requests.patch(
            url, headers=NOTION_HEADERS, json={"children": blocks[i : i + BATCH]}
        )
        resp.raise_for_status()


# ── 원티드 HTML 추출 ──────────────────────────────────
def extract_wanted(pw_page):
    # "더 보기" 버튼 클릭
    for sel in [
        "button:has-text('직무 내용 더 보기')",
        "button:has-text('더 보기')",
        "button:has-text('상세보기')",
        "[class*='more-btn']",
    ]:
        try:
            btn = pw_page.query_selector(sel)
            if btn:
                btn.click()
                pw_page.wait_for_timeout(800)
                break
        except:
            pass

    # 클래스명 prefix 기반으로 article 추출
    for sel in [
        "article[class*='JobDescription_JobDescription__']",
        "article[class*='JobDescription']",
        "[class*='JobDescription_JobDescription__']",
    ]:
        try:
            el = pw_page.query_selector(sel)
            if el:
                return ("html", el.inner_html())
        except:
            pass

    # 폴백: 텍스트
    return ("text", pw_page.inner_text("main").strip())


# ── 사람인 추출 ───────────────────────────────────────
def extract_saramin(pw_page):
    for sel in ["#job_content", ".job-description", ".wrap_jv_cont"]:
        try:
            el = pw_page.query_selector(sel)
            if el:
                return ("text", el.inner_text().strip())
        except:
            pass
    return ("text", pw_page.inner_text("main").strip())


# ── 점핏 추출 ─────────────────────────────────────────
def extract_jumpit(pw_page):
    for sel in [".position-introduce", "[class*='PositionDetail']"]:
        try:
            el = pw_page.query_selector(sel)
            if el:
                return ("text", el.inner_text().strip())
        except:
            pass
    return ("text", pw_page.inner_text("main").strip())


# ── URL에 따라 추출 함수 분기 ─────────────────────────
def extract_job_content(pw_page, url):
    try:
        if "wanted.co.kr" in url:
            return extract_wanted(pw_page)
        elif "saramin.co.kr" in url:
            return extract_saramin(pw_page)
        elif "jumpit.co.kr" in url:
            return extract_jumpit(pw_page)
        else:
            el = pw_page.query_selector("main") or pw_page.query_selector("body")
            return ("text", el.inner_text().strip() if el else "[본문 없음]")
    except Exception as e:
        return ("text", f"[추출 실패: {e}]")


# ── 추출 결과 → 노션 블록 변환 ───────────────────────
def content_to_blocks(content_type, content):
    if content_type == "html":
        return html_to_notion_blocks(content)
    else:
        # 텍스트 폴백: 단순 paragraph
        return make_paragraph_blocks(content)


# ── 메인 실행 ─────────────────────────────────────────
def main():
    print("📂 노션 DB에서 공고 목록 불러오는 중...")
    pages = get_job_pages()
    print(f"  → 총 {len(pages)}개 공고 발견\n")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )

        for i, notion_page in enumerate(pages, 1):
            page_id = notion_page["id"]
            title_list = notion_page["properties"].get("공고명", {}).get("title", [])
            title = title_list[0]["plain_text"] if title_list else "제목없음"
            job_url = notion_page["properties"].get("URL", {}).get("url", "")

            print(f"[{i}/{len(pages)}] {title}")

            if not job_url:
                print("  ⚠️  URL 없음 — 건너뜀\n")
                continue

            if SKIP_IF_CONTENT_EXISTS and has_content(page_id):
                print("  ✅ 이미 본문 있음 — 건너뜀\n")
                continue

            print(f"  🌐 접속: {job_url}")
            pw_page = None
            try:
                pw_page = context.new_page()
                pw_page.goto(job_url, wait_until="domcontentloaded", timeout=20000)
                pw_page.wait_for_timeout(2000)

                content_type, content = extract_job_content(pw_page, job_url)

                if not content or content.startswith("[추출 실패"):
                    print(f"  ❌ {content}\n")
                    continue

                blocks = content_to_blocks(content_type, content)
                insert_to_notion(page_id, blocks)
                print(f"  ✅ 삽입 완료 ({len(blocks)}개 블록)\n")

            except Exception as e:
                print(f"  ❌ 오류: {e}\n")
            finally:
                if pw_page:
                    pw_page.close()

            time.sleep(1)

        browser.close()

    print("🎉 모든 공고 처리 완료!")


if __name__ == "__main__":
    main()
