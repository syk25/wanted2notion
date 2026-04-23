"""
원티드 북마크 공고 → 노션 DB 삽입 스크립트

실행 전 setup.py를 먼저 실행해주세요.
실행: python3 bookmark_to_notion.py
"""

import time
import requests
import browser_cookie3
from playwright.sync_api import sync_playwright
from config import DATABASE_ID, NOTION_HEADERS

WANTED_BOOKMARK_URL = "https://www.wanted.co.kr/profile/bookmarks"


# ── 크롬에서 원티드 쿠키 자동 추출 ───────────────────
def get_wanted_cookies():
    print("🍪 크롬에서 원티드 쿠키 추출 중...")
    try:
        cj = browser_cookie3.chrome(domain_name=".wanted.co.kr")
        cookies = [
            {"name": c.name, "value": c.value, "domain": c.domain, "path": c.path}
            for c in cj
        ]
        print(f"  → {len(cookies)}개 쿠키 추출 완료\n")
        return cookies
    except Exception as e:
        print(f"  ❌ 쿠키 추출 실패: {e}")
        print("  → 크롬에서 원티드에 로그인되어 있는지 확인해주세요.")
        return []


# ── 노션 DB에서 이미 있는 URL 목록 가져오기 ──────────
def get_existing_urls():
    existing = set()
    url = f"https://api.notion.com/v1/databases/{DATABASE_ID}/query"
    payload = {}
    while True:
        resp = requests.post(url, headers=NOTION_HEADERS, json=payload)
        resp.raise_for_status()
        data = resp.json()
        for page in data["results"]:
            job_url = page["properties"].get("URL", {}).get("url", "") or page[
                "properties"
            ].get("userDefined:URL", {}).get("url", "")
            if job_url:
                existing.add(job_url)
        if not data.get("has_more"):
            break
        payload["start_cursor"] = data["next_cursor"]
    return existing


# ── 노션 DB에 공고 삽입 ───────────────────────────────
def insert_job_to_notion(title, company, job_url):
    resp = requests.post(
        "https://api.notion.com/v1/pages",
        headers=NOTION_HEADERS,
        json={
            "parent": {"database_id": DATABASE_ID},
            "properties": {
                "공고명": {"title": [{"type": "text", "text": {"content": title}}]},
                "회사명": {
                    "rich_text": [{"type": "text", "text": {"content": company}}]
                },
                "URL": {"url": job_url},
            },
        },
    )
    resp.raise_for_status()
    return resp.json()["id"]


# ── 노이즈 텍스트 필터 ────────────────────────────────
NOISE_TEXTS = [
    "합격보상금",
    "합격 보상금",
    "100만원",
    "추천보상금",
    "지원하기",
    "북마크",
    "즐겨찾기",
    "NEW",
    "채용중",
]


def is_noise(text):
    return any(noise in text for noise in NOISE_TEXTS)


# ── 원티드 카드에서 제목/회사명 추출 ─────────────────
def extract_card_info(card):
    title = "제목없음"
    company = "회사명없음"

    # 전략 1: wds-component="card-title" (원티드 공식 구조)
    el = card.query_selector("[wds-component='card-title']")
    if el:
        text = el.inner_text().strip()
        if text and not is_noise(text):
            title = text

    # 전략 2: aria-label
    if title == "제목없음":
        aria = card.get_attribute("aria-label")
        if aria and not is_noise(aria):
            title = aria.strip()

    # 전략 3: class명 탐색
    if title == "제목없음":
        for sel in [
            "[class*='title']",
            "[class*='Title']",
            "[class*='position']",
            "h2",
            "h3",
            "h4",
            "strong",
        ]:
            el = card.query_selector(sel)
            if el:
                text = el.inner_text().strip()
                if text and not is_noise(text):
                    title = text
                    break

    # 회사명
    for sel in [
        "[wds-component='company-name']",
        "[class*='company']",
        "[class*='Company']",
        "[class*='corp']",
    ]:
        el = card.query_selector(sel)
        if el:
            text = el.inner_text().strip()
            if text and text != title and not is_noise(text):
                company = text
                break

    # 전략 4: 카드 전체 텍스트 (최후 수단)
    if title == "제목없음":
        try:
            lines = [
                l.strip()
                for l in card.inner_text().split("\n")
                if l.strip() and not is_noise(l.strip())
            ]
            if lines:
                title = lines[0]
            if company == "회사명없음" and len(lines) > 1:
                company = lines[1]
        except Exception:
            pass

    return title, company


# ── 북마크 공고 수집 ──────────────────────────────────
def collect_bookmarks(page):
    jobs = []
    prev_count = no_change_cnt = 0

    print("  📜 스크롤하며 북마크 수집 중...")

    while no_change_cnt < 5:
        seen_urls = set()
        for card in page.query_selector_all("a[href*='/wd/']"):
            try:
                href = card.get_attribute("href")
                if not href:
                    continue
                if href.startswith("/"):
                    href = "https://www.wanted.co.kr" + href
                href = href.split("?")[0]
                if href in seen_urls:
                    continue
                seen_urls.add(href)
                title, company = extract_card_info(card)
                jobs.append({"title": title, "company": company, "url": href})
            except Exception:
                continue

        jobs = list({j["url"]: j for j in jobs}.values())

        if len(jobs) == prev_count:
            no_change_cnt += 1
        else:
            no_change_cnt = 0
            prev_count = len(jobs)
            print(f"    → {len(jobs)}개 수집됨")

        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(1500)

    return jobs


# ── 메인 실행 ─────────────────────────────────────────
def main():
    cookies = get_wanted_cookies()
    if not cookies:
        return

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        context.add_cookies(cookies)
        page = context.new_page()

        print("📌 북마크 페이지로 이동 중...")
        page.goto(WANTED_BOOKMARK_URL, wait_until="domcontentloaded")
        page.wait_for_timeout(2000)

        if "login" in page.url or "signin" in page.url:
            print(
                "❌ 쿠키가 만료됐어요. 크롬에서 원티드에 다시 로그인 후 재실행해주세요."
            )
            browser.close()
            return

        print("✅ 로그인 상태 확인!\n")
        jobs = collect_bookmarks(page)
        print(f"\n총 {len(jobs)}개 북마크 공고 수집 완료\n")
        browser.close()

    if not jobs:
        print("❌ 수집된 공고가 없어요.")
        return

    print("📂 노션 DB에서 기존 공고 URL 확인 중...")
    existing_urls = get_existing_urls()
    print(f"  → 기존 {len(existing_urls)}개 URL 확인\n")

    new_count = skip_count = 0
    for i, job in enumerate(jobs, 1):
        print(f"[{i}/{len(jobs)}] {job['title']} — {job['company']}")
        if job["url"] in existing_urls:
            print("  ✅ 이미 존재 — 건너뜀\n")
            skip_count += 1
            continue
        try:
            insert_job_to_notion(job["title"], job["company"], job["url"])
            print("  ➕ 노션에 추가 완료\n")
            new_count += 1
        except Exception as e:
            print(f"  ❌ 삽입 실패: {e}\n")
        time.sleep(0.3)

    print(f"🎉 완료! 신규 추가: {new_count}개 / 중복 건너뜀: {skip_count}개")


if __name__ == "__main__":
    main()
