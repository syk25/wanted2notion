"""
노션 DB 채용공고 → 상세 텍스트 추출 후 노션 페이지에 삽입

실행 전 setup.py를 먼저 실행해주세요.
실행: python3 scrape_jobs.py
"""

import time
import requests
from playwright.sync_api import sync_playwright
from config import DATABASE_ID, NOTION_HEADERS

SKIP_IF_CONTENT_EXISTS = True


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


# ── 노션 페이지에 텍스트 삽입 ─────────────────────────
def insert_to_notion(page_id, text):
    url = f"https://api.notion.com/v1/blocks/{page_id}/children"
    CHUNK = 1900
    chunks = [text[i : i + CHUNK] for i in range(0, len(text), CHUNK)]

    children = [
        {
            "object": "block",
            "type": "heading_2",
            "heading_2": {
                "rich_text": [{"type": "text", "text": {"content": "📋 채용공고 상세"}}]
            },
        }
    ]
    for chunk in chunks:
        children.append(
            {
                "object": "block",
                "type": "paragraph",
                "paragraph": {
                    "rich_text": [{"type": "text", "text": {"content": chunk}}]
                },
            }
        )

    BATCH = 100
    for i in range(0, len(children), BATCH):
        resp = requests.patch(
            url, headers=NOTION_HEADERS, json={"children": children[i : i + BATCH]}
        )
        resp.raise_for_status()


# ── 원티드 텍스트 추출 ────────────────────────────────
def extract_wanted(page):
    for sel in [
        "button:has-text('직무 내용 더 보기')",
        "button:has-text('더 보기')",
        "button:has-text('상세보기')",
        "[class*='more-btn']",
    ]:
        try:
            btn = page.query_selector(sel)
            if btn:
                btn.click()
                page.wait_for_timeout(800)
                break
        except:
            pass

    for sel in [
        "[class*='JobContent_descriptionWrapper']",
        "[class*='JobContent']",
        ".job-description-content",
        "[class*='job-detail']",
    ]:
        try:
            el = page.query_selector(sel)
            if el:
                return el.inner_text().strip()
        except:
            pass
    return page.inner_text("main").strip()


# ── 사람인 텍스트 추출 ────────────────────────────────
def extract_saramin(page):
    for sel in ["#job_content", ".job-description", ".wrap_jv_cont"]:
        try:
            el = page.query_selector(sel)
            if el:
                return el.inner_text().strip()
        except:
            pass
    return page.inner_text("main").strip()


# ── 점핏 텍스트 추출 ──────────────────────────────────
def extract_jumpit(page):
    for sel in [".position-introduce", "[class*='PositionDetail']"]:
        try:
            el = page.query_selector(sel)
            if el:
                return el.inner_text().strip()
        except:
            pass
    return page.inner_text("main").strip()


# ── URL에 따라 추출 함수 분기 ─────────────────────────
def extract_job_text(pw_page, url):
    try:
        if "wanted.co.kr" in url:
            return extract_wanted(pw_page)
        elif "saramin.co.kr" in url:
            return extract_saramin(pw_page)
        elif "jumpit.co.kr" in url:
            return extract_jumpit(pw_page)
        else:
            el = pw_page.query_selector("main") or pw_page.query_selector("body")
            return el.inner_text().strip() if el else "[본문 없음]"
    except Exception as e:
        return f"[추출 실패: {e}]"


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
                text = extract_job_text(pw_page, job_url)

                if not text or text.startswith("[추출 실패"):
                    print(f"  ❌ {text}\n")
                    continue

                insert_to_notion(page_id, text)
                print(f"  ✅ 삽입 완료 ({len(text)}자)\n")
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
