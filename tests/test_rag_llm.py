from src.llm import answer_question, extractive_answer, _parse_json
from src.models import Profile
from src.rag import PolicyIndex, tfidf_rank
from src.store import load_policies


def test_tfidf_search_finds_relevant_policy():
    policies, _ = load_policies()
    index = PolicyIndex(policies)
    assert index.backend == "tfidf"
    hits = index.search("미취업 청년 구직활동 수당 월 50만원", k=3)
    assert hits and hits[0].name == "전북형 청년활력수당"
    hits = index.search("군산 적금 2년 만기", k=3)
    assert hits[0].name.startswith("2026 전북청년 함께 두배적금")


def test_search_empty_and_no_match():
    policies, _ = load_policies()
    index = PolicyIndex(policies)
    assert index.search("   ", k=3) == []
    assert tfidf_rank("anything", [], k=3) == []


def test_answer_without_key_is_extractive_and_never_raises():
    policies, _ = load_policies()
    index = PolicyIndex(policies)
    chunks = index.search("영농정착지원금", k=2)
    res = answer_question("영농정착지원금이 뭐예요?", chunks, Profile(age=30))
    assert res.used_llm is False
    assert "청년창업농" in res.text and "공고 원문" in res.text


def test_extractive_answer_empty():
    assert "찾지 못했어요" in extractive_answer([])


def test_parse_json_variants():
    assert _parse_json('{"a": 1}') == {"a": 1}
    assert _parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert _parse_json('설명 {"a": {"b": 2}} 끝') == {"a": {"b": 2}}
    assert _parse_json("not json") is None
    assert _parse_json("[1,2]") is None


def test_llm_failure_falls_back(monkeypatch):
    """키가 있어도 호출이 실패하면 추출형 답변으로 안전하게 대체."""
    import src.llm as llm

    from langchain_core.runnables import RunnableLambda

    def _fail(_):
        raise ConnectionError("network down")

    boom = RunnableLambda(_fail)

    monkeypatch.setenv("GOOGLE_API_KEY", "dummy")
    monkeypatch.setattr(llm, "get_chat_model", lambda s=None: boom)
    policies, _ = load_policies()
    chunks = PolicyIndex(policies).search("청년활력수당", k=2)
    res = llm.answer_question("조건이 뭐예요?", chunks, None)
    assert res.used_llm is False and res.error == "ConnectionError"
    assert "청년활력수당" in res.text


# --- LangChain 연결부(성공 경로)를 가짜 모델/임베딩으로 검증 -------------------
def test_faiss_path_with_fake_embeddings(monkeypatch):
    import langchain_google_genai
    from langchain_core.embeddings import DeterministicFakeEmbedding

    monkeypatch.setenv("GOOGLE_API_KEY", "dummy")
    monkeypatch.setattr(
        langchain_google_genai, "GoogleGenerativeAIEmbeddings", lambda **kw: DeterministicFakeEmbedding(size=64)
    )
    policies, _ = load_policies()
    index = PolicyIndex(policies)
    assert index.backend == "faiss" and "FAISS" in index.backend_label
    hits = index.search("청년활력수당", k=3)
    assert len(hits) == 3 and all(h.name for h in hits)


def test_embedding_failure_falls_back_to_tfidf(monkeypatch):
    import langchain_google_genai

    def boom(**kw):
        raise RuntimeError("invalid key")

    monkeypatch.setenv("GOOGLE_API_KEY", "dummy")
    monkeypatch.setattr(langchain_google_genai, "GoogleGenerativeAIEmbeddings", boom)
    policies, _ = load_policies()
    index = PolicyIndex(policies)
    assert index.backend == "tfidf" and index.error == "RuntimeError"
    assert index.search("영농정착지원금", k=1)


def test_llm_success_path_with_fake_chat_model(monkeypatch):
    import src.llm as llm
    from langchain_core.language_models.fake_chat_models import FakeListChatModel

    monkeypatch.setenv("GOOGLE_API_KEY", "dummy")
    monkeypatch.setattr(llm, "get_chat_model", lambda s=None: FakeListChatModel(responses=["월 50만원을 6개월간 받아요 [1]"]))
    policies, _ = load_policies()
    chunks = PolicyIndex(policies).search("청년활력수당", k=2)
    res = llm.answer_question("얼마 받아요?", chunks, Profile(age=28, region="전주시"), [{"role": "user", "content": "안녕"}])
    assert res.used_llm is True and "[1]" in res.text and res.error == ""


def test_notice_extraction_with_fake_chat_model(monkeypatch):
    import src.llm as llm
    from langchain_core.language_models.fake_chat_models import FakeListChatModel
    from src.upload import analyze_notice

    payload = (
        '```json\n{"name": "AI가 읽은 사업", "regions": ["전북 전체"], "age_min": 19, "age_max": 34, '
        '"statuses": ["미취업·구직 중", "없는상태"], "apply_start": "2026-07-01", "apply_end": null, '
        '"benefit": "월 20만원"}\n```'
    )
    monkeypatch.setenv("GOOGLE_API_KEY", "dummy")
    monkeypatch.setattr(llm, "get_chat_model", lambda s=None: FakeListChatModel(responses=[payload]))
    a = analyze_notice("지원대상: 만 19세 이상 ~ 34세 이하 청년\n접수 2026.7.1 ~ 2026.7.15", "x.txt")
    assert a.used_llm is True
    assert a.policy.name == "AI가 읽은 사업"
    assert (a.policy.age_min, a.policy.age_max) == (19, 34)
    assert a.policy.statuses == ["미취업·구직 중"]  # 허용되지 않은 값은 걸러냄
