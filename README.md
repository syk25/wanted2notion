# wanted2notion
로그인을 한 상태에서 나의 북마크에 있는 채용공고들을 노션에 옮기는 스크립트

## 기능

- 원티드 북마크 공고를 노션 DB에 추가
- 채용공고 상세 텍스트를 노션 페이지에 삽입
- 중복 공고 자동 건너뜀

## 설치 및 사용 영상
[![실치 및 시연영상 - 유튜브](https://img.youtube.com/vi/C3O8OWRr7IM/maxresdefault.jpg)](https://youtu.be/C3O8OWRr7IM)

## 설치

```bash
# 1. 가상환경 생성 및 활성화
python3 -m venv venv
source venv/bin/activate       # Mac/Linux
venv\Scripts\activate          # Windows

# 2. 패키지 설치
pip install requests playwright browser-cookie3

# 3. 브라우저 설치
playwright install chromium
```

## 최초 설정 (1회만)

```bash
python3 setup.py
```

실행하면:

1. 노션 인테그레이션 토큰 입력 안내 ([발급 방법](https://www.notion.so/my-integrations))
2. DB를 만들 노션 페이지 URL 입력
3. 노션 DB 자동 생성
4. `.env` 파일에 설정 저장

> ⚠️ setup.py 실행 전에 노션 페이지에 인테그레이션을 연결해야 해요.  
> 페이지 우측 상단 `...` → Connections → 인테그레이션 선택

## 사용법

### 1. 원티드 북마크 수집

```bash
python3 bookmark_to_notion.py
```

- 크롬에 저장된 원티드 로그인 쿠키를 자동으로 가져와요
- 크롬에서 원티드에 로그인된 상태여야 해요
- 북마크한 공고가 노션 DB에 추가돼요

### 2. 공고 상세 텍스트 추출

```bash
python3 scrape_jobs.py
```

- 노션 DB의 공고 URL에 접속해서 상세 텍스트를 추출해요
- 각 공고 페이지 본문에 채용공고 내용이 삽입돼요
- 이미 내용이 있는 페이지는 건너뜀

## 지원 플랫폼

| 플랫폼 | 북마크 수집        | 상세 텍스트 추출 |
| ------ | ------------------ | ---------------- |
| 원티드 | ✅                 | ✅               |
| 사람인 | ❌ (URL 직접 입력) | ✅               |
| 점핏   | ❌ (URL 직접 입력) | ✅               |
| 기타   | ❌ (URL 직접 입력) | ✅ (기본 추출)   |

## 주의사항

- `.env` 파일은 절대 깃허브에 올리지 마세요 (`.gitignore`에 추가 권장)
- 원티드 UI가 업데이트되면 선택자가 바뀔 수 있어요
- 크롬이 아닌 다른 브라우저를 사용하면 쿠키 추출이 안 될 수 있어요
