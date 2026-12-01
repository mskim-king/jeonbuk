# 🌾 전북청년혜택톡

> 나이·사는 곳·상황만 입력하면 받을 수 있는 **전북 지원 혜택**을 근거와 함께 찾아주는 정착·복지 비서
> (전북특별자치도 생성형 AI 활용 교육 실전 프로젝트)

## 핵심 기능

| 탭 | 기능 |
|---|---|
| 🔎 맞춤 혜택 | **전북 시·군 히트맵 지도**(마우스를 올리면 지역·건수·순위 툴팁, 클릭하면 지역 조회 결과·TOP 5·정책 목록) + 프로필 입력 → **규칙 기반 자격 판정**(해당 가능 / 확인 필요 / 해당 어려움) + 판정 근거·신청 방법·출처 |
| 💬 AI 상담 | RAG(FAISS) + Gemini. 공고에 있는 내용만 근거로 답하고 `[1]` 번호로 출처 표시 |
| 📄 공고문 분석 | PDF·TXT·이미지·붙여넣기 → 사업 정보 추출 → 내 프로필로 즉시 판정, 상담 탭에도 반영 |
| ℹ️ 안내 | 데이터·AI 연결 상태, 판정 방식, 개인정보 처리 |

설계 원칙
- **자격 판정은 LLM이 아니라 규칙**으로 합니다(연령·거주지·활동 상태·소득). LLM은 설명과 추출만 담당 → 환각으로 자격을 잘못 안내하지 않도록.
- 거주지만 맞는다고 '해당 가능'이라 하지 않습니다. 세부 조건을 확인할 수 없으면 '확인 필요'.
- **키가 없어도 항상 동작**: 샘플 데이터 + 로컬 TF-IDF 검색 + 추출형 답변으로 자동 폴백. 키가 일부만 발급돼도 OK.
- 업로드 파일·입력 정보는 저장하지 않고, 주민등록번호·휴대전화는 AI 처리 전에 마스킹.
- 지도에서 시·군을 누르면 그 지역 **청년센터**(이름·전화·주소·홈페이지)도 함께 보여줍니다. 온통청년 청년센터 API(`/go/ythip/getSpace`)를 수집해 `data/youth_centers.json` 에 저장하고, AI 상담 검색에도 함께 색인합니다. 키는 `YOUTH_CENTER_API_KEY`(없으면 `YOUTH_POLICY_API_KEY`)를 씁니다. 온통청년 마이페이지 > OPEN API 에서 청년센터 API 를 따로 신청·승인받아야 하고, 승인된 키가 다르면 GitHub 저장소 Settings > Secrets > Actions 에 `YOUTH_CENTER_API_KEY` 로 등록하세요. 매일 09:00(KST) 자동 수집되며, 바로 돌리려면 Actions 의 *Collect public data* 를 `only=center` 로 실행합니다. 이 API 권한이 없으면 센터 영역만 숨겨지고 나머지는 그대로 동작합니다.
- 큰 글씨 모드, 모바일 우선 레이아웃.
- 지도 색은 수집된 공공데이터의 **시·군별 정책 건수**입니다(예산·혜택 크기와 무관). '전북 전체' 대상 사업은 모든 지역에 해당하므로 지도 집계에서 제외하고 따로 표시합니다.
- 처리 중 화면에는 전북특별자치도 CI와 슬로건(도민과 함께 체감성장 · 세계와 함께 더 큰 성장)이 나옵니다.

## 빠른 시작 (로컬)

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env                                    # 값은 나중에 채워도 됩니다
streamlit run app.py
python -m pytest -q                                     # 테스트
```

## 키 설정 — `.env`

`.env.example` 을 `.env` 로 복사해 채웁니다. `.env` 는 `.gitignore` 에 있어 git 에 올라가지 않습니다.

| 변수 | 용도 | 없으면 |
|---|---|---|
| `GOOGLE_API_KEY` | Gemini 답변·임베딩·이미지 인식 | 공고 본문 검색 결과로 답변 |
| `DATA_GO_KR_API_KEY` | 지자체복지서비스(복지로) 수집 | 해당 수집 건너뜀 |
| `YOUTH_POLICY_API_KEY` | 온통청년 청년정책 수집 | 해당 수집 건너뜀 |
| `GEMINI_MODEL`, `GEMINI_EMBEDDING_MODEL` | 모델 이름 (기본값 있음) | 기본값 사용 |

배포 환경에서는 `.env` 대신 **플랫폼의 Secrets/환경변수**에 같은 이름으로 등록합니다(아래 참고). 우선순위: 환경변수 > `.env` > Streamlit secrets.

## 공공데이터 수집

현재 상태: 복지서비스(`DATA_GO_KR_API_KEY`) 인증키만 발급, 청년정책(`YOUTH_POLICY_API_KEY`)은 미발급 → 청년정책 수집은 자동으로 건너뜁니다.
발급 직후에는 키 반영에 시간이 걸려 `SERVICE_KEY_IS_NOT_REGISTERED_ERROR(30)` 가 날 수 있으니 잠시 뒤 다시 시도하세요.

```bash
python scripts/check_api.py youth      # ① 키 발급 직후, 실제 응답 구조 확인
python scripts/check_api.py welfare
python scripts/collect.py              # ② 수집 → data/policies.json
python scripts/collect.py --dry-run    #    저장 없이 건수만 확인
```

- 키가 있는 API만 호출하고 없으면 건너뜁니다. 한 소스가 실패해도 이전 수집분은 보존됩니다.
- `data/policies.json` 이 있으면 자동으로 샘플 대신 사용됩니다(안내 탭에 건수·갱신일 표시).
- ⚠️ **수집기는 공개 명세를 기준으로 한 초안입니다.** 응답 필드명은 후보 키 목록(`src/collectors/*.py` 의 `KEYS`)으로 느슨하게 매핑했지만, 실제 키로 호출해 검증한 적이 없습니다. 키가 나오면 `check_api.py` 로 필드명을 확인하고 다르면 `KEYS` 와 `.env` 의 `YOUTH_POLICY_*` 값만 고치세요. 전북 시도코드(`YOUTH_REGION_PREFIXES`)도 명세로 확인하세요.
- 수집 데이터의 연령·소득·활동 상태는 자유서술에서 추정하지 않습니다(없으면 '확인 필요'로 안전하게 표시). 필요 시 수집 단계에서 LLM 구조화 추출을 추가할 수 있습니다.

## git push 자동 배포

### A. Streamlit Community Cloud (권장 — 설정이 가장 간단)

1. GitHub 에 저장소를 만들고 push
   ```bash
   git init -b main && git add . && git commit -m "feat: 전북청년혜택톡 초기 버전"
   git remote add origin https://github.com/mskim-king/jeonbuk.git
   git push -u origin main
   ```
2. [share.streamlit.io](https://share.streamlit.io) → *Create app* → 저장소 / 브랜치 `main` / 파일 `app.py` 선택
   (Advanced settings 에서 Python 3.12 권장)
3. 앱 **Settings → Secrets** 에 `.streamlit/secrets.toml.example` 형식으로 키 입력
4. 이후 **`main` 에 push 할 때마다 자동 재배포**됩니다.

### B. Render (CI 통과 후에만 배포하고 싶을 때)

1. Render 에서 *Blueprint* 로 이 저장소 연결(`render.yaml`, `autoDeploy: false`) → 환경변수 3개 입력
2. Render 서비스 *Settings → Deploy Hook* URL 을 복사해 GitHub **Secrets** 에 `RENDER_DEPLOY_HOOK_URL` 로 등록
3. push → `CI` 통과 → `deploy-render.yml` 이 훅 호출 → 배포
   (CI 게이트가 필요 없으면 `render.yaml` 을 `autoDeploy: true` 로 바꾸세요. Streamlit Cloud 를 쓰면 이 워크플로는 삭제해도 됩니다.)

### GitHub Actions

| 워크플로 | 시점 | 하는 일 |
|---|---|---|
| `ci.yml` | push / PR | 테스트 실행 |
| `collect.yml` | 매일 09:00 KST + 수동 | 공공데이터 수집 → 변경 시 `data/policies.json` 커밋 → 배포 플랫폼이 자동 재배포 |
| `deploy-render.yml` | CI 성공 후 | (선택) Render 배포 훅 호출 |

`collect.yml` 이 쓰려면 저장소 **Settings → Secrets and variables → Actions** 에 `YOUTH_POLICY_API_KEY`, `DATA_GO_KR_API_KEY` 등록(없으면 건너뜀). *Settings → Actions → General → Workflow permissions* 가 *Read and write* 인지 확인하세요.

## 구조

```
app.py                  Streamlit 화면
src/config.py           .env / secrets 설정
src/models.py           Policy · Profile · 선택지
src/eligibility.py      규칙 기반 자격 판정
src/rag.py              FAISS(Gemini 임베딩) ⇄ TF-IDF 폴백
src/llm.py              LangChain 프롬프트 체인 · 추출 · 이미지 인식
src/upload.py           공고문 업로드 · PII 마스킹 · 규칙 기반 추출
src/centers.py          청년센터(온통청년 청년센터 API) 로딩 · 화면/AI 색인용 변환
src/regionmap.py        시·군별 건수 집계 · 히트맵 색 · 지도 컴포넌트 연결
src/map_component/      클릭·툴팁이 되는 SVG 지도(index.html, 빌드 불필요)
assets/                 전북 CI · 시·군 경계(통계청 2013 경계 단순화)
src/collectors/         온통청년 · 청년센터 · 복지로 수집기
scripts/                collect.py · check_api.py
data/policies.sample.json   데모용 샘플 5건(출처 표기)
tests/                  판정 · 업로드 · 수집 · RAG · 화면(AppTest)
```

## 제출 전 점검

- [ ] API 키가 코드·커밋에 없는가 (`git log -p | grep -i key`, `.env` 미추적)
- [ ] 배포 URL 에서 샘플 입력 → 결과 → 상담 → 업로드 시연이 되는가
- [ ] 안내 탭에 'Gemini 연결됨' / 검색 방식이 'Gemini 임베딩 + FAISS' 로 보이는가
- [ ] 시연 시 개인정보 없는 가상 프로필·가상 공고를 쓰는가

## 알려진 한계

- 샘플 5건은 공개 공고·보도자료 요약이며 연도별로 조건이 바뀝니다(신청 전 원문 확인 필수). 복지 분야 데이터는 API 수집 후 채워집니다.
- Gemini 호출 경로(답변·임베딩·이미지 인식)는 가짜 모델로 연결 구조만 테스트했고, 실제 키로는 아직 실행해 보지 않았습니다. 첫 배포 때 안내 탭 상태로 확인하세요.
- 스캔 PDF 는 글자를 못 읽으면 안내 메시지를 보여줍니다(이미지로 올리면 Gemini 가 인식).
- `langchain-community`(FAISS) 는 향후 지원 종료 예정이라는 경고가 있습니다. 동작에는 문제 없고, 필요 시 FAISS 를 직접 사용하도록 교체할 수 있습니다.
