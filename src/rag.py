"""검색(RAG).

* GOOGLE_API_KEY 가 있으면: Gemini 임베딩 + FAISS 벡터 검색
* 키가 없거나 임베딩 호출이 실패하면: 로컬 TF-IDF(문자 n-gram) 검색으로 자동 폴백
  → 키가 일부만 발급된 상태에서도 앱이 항상 동작합니다.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

from .config import Settings, get_settings
from .models import Policy


@dataclass
class Chunk:
    text: str
    policy_id: str
    name: str
    source_label: str = ""
    source_url: str = ""
    score: float = 0.0


def _splitter(chunk_size: int = 600, overlap: int = 80):
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    return RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
    )


def split_text_chunks(
    text: str, *, policy_id: str, name: str, source_label: str = "", source_url: str = ""
) -> list[Chunk]:
    pieces = _splitter().split_text(text) if text.strip() else []
    return [
        Chunk(
            text=f"[{name}]\n{p}" if not p.startswith("정책명:") else p,
            policy_id=policy_id,
            name=name,
            source_label=source_label,
            source_url=source_url,
        )
        for p in pieces
    ]


def split_policy(policy: Policy) -> list[Chunk]:
    return split_text_chunks(
        policy.full_text(),
        policy_id=policy.id,
        name=policy.name,
        source_label=policy.source_label,
        source_url=policy.source_url,
    )


def tfidf_rank(query: str, chunks: list[Chunk], k: int = 4) -> list[Chunk]:
    """키 없이 동작하는 로컬 검색. 한국어 조사 변화에 강하도록 문자 n-gram 사용."""
    if not chunks or not query.strip():
        return []
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import linear_kernel

    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 3))
    matrix = vec.fit_transform([c.text for c in chunks] + [query])
    sims = linear_kernel(matrix[-1], matrix[:-1]).ravel()
    order = sims.argsort()[::-1][:k]
    return [replace(chunks[i], score=float(sims[i])) for i in order if sims[i] > 0]


class PolicyIndex:
    def __init__(self, policies: list[Policy], settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.chunks: list[Chunk] = [c for p in policies for c in split_policy(p)]
        self.backend = "tfidf"
        self.error = ""
        self._faiss = None
        if self.settings.llm_enabled and self.settings.use_embeddings and self.chunks:
            try:
                self._build_faiss()
            except Exception as exc:  # noqa: BLE001 - 키 오류·네트워크 오류 모두 폴백
                self.error = type(exc).__name__
                self._faiss = None
                self.backend = "tfidf"

    def _build_faiss(self) -> None:
        from langchain_community.vectorstores import FAISS
        from langchain_core.documents import Document
        from langchain_google_genai import GoogleGenerativeAIEmbeddings

        embeddings = GoogleGenerativeAIEmbeddings(
            model=self.settings.embedding_model,
            google_api_key=self.settings.google_api_key,
        )
        docs = [Document(page_content=c.text, metadata={"i": i}) for i, c in enumerate(self.chunks)]
        self._faiss = FAISS.from_documents(docs, embeddings)
        self.backend = "faiss"

    @property
    def backend_label(self) -> str:
        if self.backend == "faiss":
            return "Gemini 임베딩 + FAISS 벡터 검색"
        return "로컬 키워드 검색 (AI 키 설정 시 벡터 검색으로 전환)"

    def search(self, query: str, k: int = 4) -> list[Chunk]:
        if self._faiss is not None:
            try:
                results = self._faiss.similarity_search_with_score(query, k=k)
                return [replace(self.chunks[d.metadata["i"]], score=float(s)) for d, s in results]
            except Exception as exc:  # noqa: BLE001
                self.error = type(exc).__name__
        return tfidf_rank(query, self.chunks, k)
