# 행간 — 시 생성 파이프라인

곡 이름을 넣으면 유튜브 댓글을 모으고, 그중 해석 댓글을 주제별로 정리한 다음, 노래 속 화자의 목소리로 시를 한 편 씁니다.
페이지와는 아직 연결하지 않은, 혼자 돌려보는 버전이에요.

## 0. 웹페이지로 쓰기 (윈도우)

1. `.env`에 `GEMINI_API_KEY`와 `YOUTUBE_API_KEY`를 넣는다.
2. `run.bat`을 더블클릭한다.
   - 처음엔 준비하느라 1~2분 걸리고, 브라우저가 `http://localhost:5000`으로 열린다.
   - 파이썬이 없으면 설치하라는 안내가 뜬다. 설치할 때 "Add python.exe to PATH"를 꼭 체크.
3. 끌 때는 검은 창을 닫으면 된다.

- 한 번 지은 시는 `results/`에 저장돼서 다음엔 바로 열린다.
- "다시 짓기"는 댓글·해석은 그대로 두고 시만 새로 쓴다.

## Railway에 올리기

- 시작 명령은 `Procfile`에 들어 있다 (gunicorn).
- Variables에 넣을 것: `GEMINI_API_KEY`, `YOUTUBE_API_KEY`, `RESULTS_DIR=/data/results`
- Volume을 하나 만들어 `/data`에 붙인다. 지은 시가 재배포 후에도 남는다.
  처음 켤 때 Volume이 비어 있으면 저장소의 `results/`를 복사해 넣는다.
- 사용 제한(새로 짓기만 셈): `PER_IP_PER_DAY`(기본 5), `TOTAL_PER_DAY`(기본 40)

아래는 터미널에서 직접 돌리는 방법이다.

## 댓글을 모으는 방식

1. 곡 이름으로 유튜브 검색 (후보 50개) → 영상마다 댓글 수 조회
2. AI가 '이 곡이 나오는 영상'만 고름 (MV, 가사 영상, 라이브, 다른 가수의 커버 무대 등. 리액션·MR·모음은 뺌)
3. 그중 댓글 많은 영상 최대 4개에서 공감순 댓글 200개씩
4. 복사된 같은 댓글 제거 → 해석다운 댓글(길이, '가사·의미·화자' 같은 말, 한국어) 위주로 250개를 AI에게
- 설정: `MAX_VIDEOS`(4), `PER_VIDEO`(200), `MAX_TO_LLM`(250)
- 예전 방식(영상 1개)으로 지은 결과에는 페이지에 '여러 영상에서 다시 모으기' 버튼이 뜬다.

## 1. 설치 (처음 한 번)

```bash
cd 이_폴더
python -m venv .venv
source .venv/bin/activate        # 윈도우: .venv\Scripts\activate
pip install -r requirements.txt
```

## 2. 키 두 개 받기

**Gemini API 키**
1. aistudio.google.com 에 구글 계정으로 로그인
2. 왼쪽 메뉴의 "Get API key" → "Create API key"
3. 만들어진 키 복사

(Claude를 쓰고 싶으면 `.env`에 `GEMINI_API_KEY` 대신 `ANTHROPIC_API_KEY`를 넣으면 돼요.)

**YouTube API 키**
1. console.cloud.google.com 에서 새 프로젝트 만들기
2. "API 및 서비스 → 라이브러리"에서 **YouTube Data API v3**를 검색해서 "사용" 누르기
3. "사용자 인증 정보 → 사용자 인증 정보 만들기 → API 키"
4. 만들어진 키 복사 (무료예요)

`.env.example`을 복사해서 이름을 `.env`로 바꾸고, 두 키를 붙여 넣으세요.
`.env`는 깃허브에 올리면 안 돼요.

## 3. 실행

```bash
# 유튜브 키 없이 먼저 테스트 (가상의 곡과 예시 댓글, Gemini 키만 필요)
python poem_pipeline.py --mock

# 실제 곡
python poem_pipeline.py "가수 - 곡 이름"

# 검색 결과로 엉뚱한 영상이 잡히면, 영상 주소의 v= 뒤 값을 직접 넣기
python poem_pipeline.py "가수 - 곡 이름" --video-id abc123XYZ

# 같은 곡은 results/에 저장된 걸 다시 씀. 새로 만들려면
python poem_pipeline.py "가수 - 곡 이름" --refresh
```

결과는 화면에 출력되고, `results/곡이름.json`에도 저장돼요. 나중에 페이지를 붙일 때 이 JSON을 그대로 쓰면 돼요.

## 알아둘 것

- **쿼터**: 유튜브 검색 1번에 무료 하루 할당량의 1%를 써요. 그래서 하루에 약 100곡까지 검색할 수 있어요. 댓글을 가져오는 건 거의 공짜예요. 그래서 결과를 저장해 둬요.
- **비용**: 한 곡에 AI를 2~3번 불러요. Gemini Flash 기준으로 아주 적게 나오지만, 정확한 값은 AI Studio의 요금 페이지에서 확인하세요.
- **가사 방지**: 시의 한 줄이 댓글 문장과 똑같으면 가사를 옮긴 걸로 보고 한 번 다시 쓰게 해요. 그래도 남아 있으면 경고를 띄워요.
- **모델 바꾸기**: `.env`에 `GEMINI_MODEL=다른-모델-이름`.
- **품질을 고치고 싶으면** `SYSTEM_ORGANIZE`(해석 정리)와 `SYSTEM_POEM`(시 쓰기) 프롬프트를 수정하면 돼요.
