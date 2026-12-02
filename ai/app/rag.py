"""공식 문서 RAG (심화 F3022) — 2회차 KimpScope 의 문서 팩 · 색인 · 실시간 규칙을 옮긴 것

무엇을 색인하나
    허용 목록의 공식 문서 7건(거래소 API 문서 · 프로젝트 공식 가이드 · 정부 보도자료)과
    이 서비스가 쓰는 용어를 풀어 쓴 자체 설명 1건. 임의 URL 은 받지 않는다(SSRF 방지).

무엇을 색인하지 않나 (2회차에서 정한 규칙)
    시세 · 김프 · 입출금 상태 같은 '지금 값'. 색인하는 순간 검색될 때는 지난 값이 된다.
    지금 값은 매번 시세 Tool 이 거래소에서 새로 받는다. 문서 속 숫자는 작성 시점 값이라 현재 값으로 쓰지 않는다.

흐름
    서버 기동 → (백그라운드) 비어 있는 문서만 받아 SQLite 에 보관 → 바뀐 문서만 쪼개 임베딩해 Chroma 에 넣음
    search_official_docs Tool → 질문을 임베딩해 가까운 조각을 찾음. 색인이 없으면 NO_INDEX, 가까운 게 없으면 NO_RESULT
수집 예절: 재귀 수집 없음, 요청 사이 1초, 429 · 5xx 는 최대 3회 백오프(Retry-After 존중).
"""
import hashlib
import io
import json
import logging
import re
import sqlite3
import threading
import time
from urllib.parse import urlparse

from .config import DATA_DIR, llm_base_url, llm_key
from .tool_base import Tool, fail, ok

log = logging.getLogger(__name__)
UA = "KimpPlanner-SSAFY-Education/0.1 (allowlist only, no recursive crawler)"
EMBED_MODEL = "text-embedding-3-small"
CHUNK_SIZE, CHUNK_OVERLAP, MIN_CHARS, MIN_SCORE = 800, 120, 200, 0.28   # 점수 = 의미 유사도 + 0.2 × 핵심어 일치율
COLLECTION = "official_docs"

SOURCES = [  # (제목, URL, 출처 종류, 관련 심볼 — 비어 있으면 모든 코인)
    ("업비트 거래 페어 안내", "https://docs.upbit.com/kr/reference/list-trading-pairs", "거래소 API 문서", []),
    ("업비트 현재가 데이터 필드", "https://docs.upbit.com/kr/reference/websocket-ticker", "거래소 API 문서", []),
    ("비트코인 기초", "https://bitcoin.org/en/how-it-works", "프로젝트 공식 가이드", ["BTC"]),
    ("이더리움 가스와 수수료", "https://ethereum.org/en/developers/docs/gas/", "프로젝트 공식 가이드", ["ETH"]),
    ("외국환거래규정 개정 행정예고: 무증빙 해외송금 한도 연 10만 달러 (기획재정부, 2023-06-08)",
     "https://www.korea.kr/briefing/pressReleaseView.do?newsId=156574043", "정부 보도자료", []),
    ("특정금융정보법 시행령 개정: 트래블룰 전체 거래 확대·해외 이전 제한 (금융위원회, 2026-08-11)",
     "https://www.korea.kr/news/policyNewsView.do?newsId=148969860", "정부 보도자료", []),
    ("제3차 가상자산위원회 브리핑: 법인의 가상자산시장 참여 단계적 허용 (금융위원회, 2025-02-14)",
     "https://www.korea.kr/briefing/policyBriefingView.do?newsId=156674299", "정부 보도자료", []),
]
BY_URL = {s[1]: s for s in SOURCES}
# 본문이 페이지가 아니라 첨부 PDF 에만 있는 문서 (2회차 2026-10-23 실측: 페이지 본문 38자)
ATTACHMENTS = {"https://www.korea.kr/briefing/pressReleaseView.do?newsId=156574043":
               "https://www.korea.kr/common/download.do?fileId=197357191&tblKey=GMN"}
BODY_SELECTORS = {"www.korea.kr": ".view_cont"}   # 공통 규칙으로 찾으면 메뉴 · 관련기사가 섞인다
LICENSES = {"www.korea.kr": "공공누리 제1유형(출처표시) — 텍스트에 한함. 출처: 대한민국 정책브리핑(www.korea.kr)"}
CONTACT = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+|\(?0\d{1,2}\)?[-\s.]?\d{3,4}[-\s.]\d{4}")

# 서비스 자체 설명 — 공식 문서가 아니라는 사실을 출처 종류로 밝힌다
SERVICE_DOC = {
    "url": "service://kimp-planner/glossary", "title": "김프 송금 플래너 용어 설명 (서비스 자체 작성)",
    "source_type": "서비스 자체 설명", "symbols": [],
    "body": (
        "김치 프리미엄(김프)은 같은 코인의 국내 거래소 원화 가격이 해외 거래소 가격을 원화로 환산한 값보다 얼마나 비싼지를 백분율로 나타낸 값이다. "
        "이 서비스는 김프를 빗썸 원화 가격 ÷ (바이낸스 USDT 가격 × 원/달러 기준환율) − 1 로 계산한다. "
        "원/달러 환율 대신 국내 거래소의 USDT/KRW 체결가를 쓰면 테더에 이미 붙은 국내 프리미엄이 상쇄되어 김프가 0에 가깝게 나온다. "
        "국내에서 해외로 코인을 옮기면 국내에서 김프만큼 비싸게 사서 보내므로 김프가 클수록 불리하고, 해외에서 국내로 들여오면 김프가 클수록 유리하다. "
        "거래소가 특정 코인의 입금이나 출금을 중단하면 국내와 해외 사이로 코인을 옮길 수 없어 가격 차이를 줄이는 거래가 막히고, 김프가 평소보다 크게 벌어지기도 한다. "
        "빗썸 투자 경보는 가격 급등락, 거래량 급증, 입금량 급증, 글로벌 시세 차이, 소수 계정 거래 집중 같은 이상 징후가 있을 때 지정된다. "
        "출금 수수료와 전송 시간은 공개 API 로 확인할 수 없으므로 이 서비스는 수수료를 지어내지 않고 '수수료가 이 금액보다 작아야 이득'이라는 기준만 계산한다. "
        "과거 김프와 변동성은 지나간 캔들로 다시 계산한 값이며 앞으로도 같다는 보장은 없다."),
}

health = {"state": "idle", "documents": 0, "chunks": 0, "failures": {}, "error": None}
_lock = threading.RLock()
_client = None
_encoder = None


# ── 문서 보관 (SQLite) ───────────────────────────────────────
def _db():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DATA_DIR / "docs.db", timeout=10)
    c.execute("CREATE TABLE IF NOT EXISTS official_documents (url TEXT PRIMARY KEY, payload TEXT NOT NULL)")
    return c


def stored():
    c = _db()
    try:
        return [json.loads(r[0]) for r in c.execute("SELECT payload FROM official_documents ORDER BY url")]
    finally:
        c.close()


def _put(doc):
    c = _db()
    try:
        c.execute("INSERT INTO official_documents VALUES (?,?) ON CONFLICT(url) DO UPDATE SET payload=excluded.payload",
                  (doc["url"], json.dumps(doc, ensure_ascii=False)))
        c.commit()
    finally:
        c.close()


def _scrub(text):
    """보도자료 끝의 담당자 이메일 · 전화번호는 근거로 쓸 일이 없고 개인 연락처라 저장하지 않는다"""
    return re.sub(r"\s+", " ", CONTACT.sub("", text)).strip()


def extract(html, url):
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "html.parser")
    for n in soup(["script", "style", "nav", "footer", "header"]):
        n.decompose()
    selector = BODY_SELECTORS.get(urlparse(url).netloc)
    main = soup.select_one(selector) if selector else soup.find("article") or soup.find("main") or soup.find(id="content") or soup
    if main is None:                      # 본문 위치를 아는 사이트에서 못 찾으면 페이지 전체로 대신하지 않는다
        return None
    text = _scrub(main.get_text(" ", strip=True))
    return text if len(text) >= MIN_CHARS else None


def extract_pdf(content):
    from pypdf import PdfReader
    try:
        text = " ".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(content)).pages)
    except Exception:
        return None
    text = _scrub(text)
    return text if len(text) >= MIN_CHARS else None


def fetch_missing(wait=time.sleep):
    import requests
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry
    s = requests.Session()
    s.headers["User-Agent"] = UA
    s.mount("https://", HTTPAdapter(max_retries=Retry(total=3, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504],
                                                      respect_retry_after_header=True)))
    have = {d["url"] for d in stored()}
    if SERVICE_DOC["url"] not in have:
        _put({**SERVICE_DOC, "collected_at": time.strftime("%Y-%m-%d"), "license": "이 저장소의 설명 문서"})
    failures = {}
    for title, url, kind, symbols in SOURCES:
        if url in have:
            continue
        try:
            if url in ATTACHMENTS:
                r = s.get(ATTACHMENTS[url], timeout=30, allow_redirects=False)
                r.raise_for_status()
                if not r.content.startswith(b"%PDF"):
                    raise ValueError("첨부가 PDF 가 아님")
                text = extract_pdf(r.content)
            else:
                r = s.get(url, timeout=30)
                r.raise_for_status()
                text = extract(r.content, url)
            if not text:
                raise ValueError(f"본문 {MIN_CHARS}자 미만")
            _put({"url": url, "title": title, "source_type": kind, "symbols": symbols, "body": text,
                  "collected_at": time.strftime("%Y-%m-%d"),
                  **({"license": LICENSES[urlparse(url).netloc]} if urlparse(url).netloc in LICENSES else {})})
        except Exception as e:
            status = getattr(getattr(e, "response", None), "status_code", None)
            failures[url] = f"HTTP {status}" if status else (str(e) if isinstance(e, ValueError) else type(e).__name__)
        wait(1)
    return failures


# ── 색인 (Chroma) ────────────────────────────────────────────
def _collection(name=COLLECTION):
    global _client
    import chromadb
    with _lock:
        if _client is None:
            _client = chromadb.PersistentClient(path=str(DATA_DIR / "chroma"))
        return _client.get_or_create_collection(name, metadata={"hnsw:space": "cosine"})


def _embed(texts):
    global _encoder
    from langchain_openai import OpenAIEmbeddings
    with _lock:
        if _encoder is None:
            _encoder = OpenAIEmbeddings(model=EMBED_MODEL, api_key=llm_key(), base_url=llm_base_url(),
                                        max_retries=2, request_timeout=40, check_embedding_ctx_length=False)
        return _encoder.embed_documents(texts)


def index_documents(docs=None, name=COLLECTION):
    """바뀐 문서만 다시 쪼개 넣는다 (본문 지문이 같으면 건너뜀). 목록에서 빠진 문서의 조각은 지운다"""
    from langchain_text_splitters import RecursiveCharacterTextSplitter
    docs = stored() if docs is None else docs
    split = RecursiveCharacterTextSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)
    with _lock:
        col = _collection(name)
        keep = set()
        for d in docs:
            group = hashlib.sha256(d["url"].encode()).hexdigest()[:16]
            keep.add(group)
            fp = hashlib.sha256((d["body"] + str(CHUNK_SIZE) + str(CHUNK_OVERLAP)).encode()).hexdigest()
            old = col.get(where={"group": group})
            if old["metadatas"] and all(m.get("fingerprint") == fp for m in old["metadatas"]):
                continue
            chunks = split.split_text(d["body"]) or [d["title"]]
            ids = [f"{group}:{i}" for i in range(len(chunks))]
            metas = [{"group": group, "fingerprint": fp, "title": d["title"], "source": d["url"], "source_type": d["source_type"],
                      "symbols": ",".join(d.get("symbols") or []), "collected_at": d.get("collected_at", ""),
                      "license": d.get("license", ""), "chunk": i} for i in range(len(chunks))]
            col.upsert(ids=ids, documents=chunks, metadatas=metas, embeddings=_embed(chunks))
            stale = sorted(set(old["ids"]) - set(ids))
            if stale:
                col.delete(ids=stale)
        every = col.get(include=["metadatas"])
        gone = [i for i, m in zip(every["ids"], every["metadatas"]) if m.get("group") not in keep]
        if gone:
            col.delete(ids=gone)
        return col.count()


def start():
    """서버 기동 뒤 백그라운드에서 수집 → 색인. 대화는 기다리지 않는다 (색인 전에는 NO_INDEX)"""
    def run():
        health.update(state="수집 중")
        try:
            health["failures"] = fetch_missing()
            health["documents"] = len(stored())
            if not llm_key():
                health.update(state="키 없음", error="임베딩에 OPENAI_API_KEY 가 필요합니다.")
                return
            health.update(state="색인 중")
            health["chunks"] = index_documents()
            health.update(state="준비됨", error=None)
        except Exception as e:
            log.warning("RAG 색인 실패: %s", type(e).__name__)
            health.update(state="오류", error=type(e).__name__)
    threading.Thread(target=run, daemon=True, name="rag-index").start()


# ── 검색: 의미 유사도 + 단어 일치 ─────────────────────────────
# 긴 보도자료 조각은 '트래블룰이 뭐야' 같은 짧은 질문과 의미 벡터만으로는 가깝게 잡히지 않는다(실측 0.20, 잡음 바닥 0.20).
# 질문의 핵심어가 조각이나 제목에 그대로 있으면 가산점을 준다.
STOP = {"뭐야", "무엇", "어떻게", "알려줘", "설명", "얼마", "얼마야", "있어", "되나요", "인가요", "지금", "요즘", "오늘", "그리고", "관련"}
JOSA = re.compile(r"(이란|이야|이에요|예요|이냐|이랑|에서|으로|에게|까지|부터|이|가|은|는|을|를|의|도|야|란|로|와|과)$")
LEX_WEIGHT = 0.2


def keywords(query):
    out = []
    for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", query):
        w = JOSA.sub("", w) if re.search(r"[가-힣]$", w) else w
        if len(w) >= 2 and w not in STOP and w not in out:
            out.append(w)
    return out


def _hybrid(col, query, total):
    """[(점수, 의미, 단어, 조각, 메타)] 높은 순. 문서가 적으면 전부 꺼내 직접 계산한다 (근사 검색의 누락이 없다)"""
    import numpy as np
    q = np.array(_embed([query])[0])
    if total <= 2000:
        got = col.get(include=["documents", "metadatas", "embeddings"])
        docs, metas, vecs = got["documents"], got["metadatas"], np.array(got["embeddings"])
        sems = vecs @ q / (np.linalg.norm(vecs, axis=1) * np.linalg.norm(q))
    else:
        got = col.query(query_embeddings=[q.tolist()], n_results=60, include=["documents", "metadatas", "distances"])
        docs, metas, sems = got["documents"][0], got["metadatas"][0], 1 - np.array(got["distances"][0])
    kws = keywords(query)
    out = []
    for text, meta, sem in zip(docs, metas, sems):
        hay = (meta.get("title", "") + " " + text).lower()
        lex = sum(k.lower() in hay for k in kws) / len(kws) if kws else 0.0
        out.append((float(sem) + LEX_WEIGHT * lex, float(sem), lex, text, meta))
    return sorted(out, key=lambda x: x[0], reverse=True)


# ── Tool ────────────────────────────────────────────────────
def search_official_docs(query: str, symbol: str = "", k: int = 4, collection: str = COLLECTION):
    query, symbol = (query or "").strip(), (symbol or "").strip().upper()
    if not query:
        return fail("BAD_ARGUMENT", "query 는 필수입니다.")
    if not 1 <= int(k) <= 8:
        return fail("BAD_ARGUMENT", "k 는 1~8 입니다.")
    try:
        col = _collection(collection)
        total = col.count()
    except Exception:
        return fail("UPSTREAM_ERROR", "문서 색인을 열지 못했습니다.")
    if total == 0:
        return fail("NO_INDEX", "아직 공식 문서를 모아 색인하지 못했습니다. 잠시 뒤 다시 물어봐 주세요.")
    if not llm_key():
        return fail("UPSTREAM_ERROR", "질문을 임베딩할 키가 없어 문서를 찾지 못했습니다.")
    try:
        scored = _hybrid(col, query, total)
    except Exception:
        return fail("UPSTREAM_ERROR", "문서 검색에 실패했습니다.")
    rows, seen = [], set()
    for score, sem, lex, text, meta in scored:
        syms = [x for x in (meta.get("symbols") or "").split(",") if x]
        # 문서마다 가장 가까운 조각 하나만 근거로 쓴다 (같은 보도자료가 [1]~[4] 로 겹쳐 나오지 않게)
        if score < MIN_SCORE or (syms and symbol and symbol not in syms) or meta["source"] in seen:
            continue
        seen.add(meta["source"])
        rows.append({"title": meta["title"], "source": meta["source"], "source_type": meta["source_type"],
                     "collected_at": meta.get("collected_at"), "license": meta.get("license") or None,
                     "score": round(score, 3), "semantic": round(sem, 3), "keyword": round(lex, 2), "text": text[:900]})
        if len(rows) >= int(k):
            break
    if not rows:
        return fail("NO_RESULT", f"'{query}' 와 가까운 공식 문서를 찾지 못했습니다.")
    for i, r in enumerate(rows, 1):
        r["n"] = i
    return ok({"query": query, "results": rows, "indexed_chunks": total,
               "note": "문서 속 숫자 · 가격은 작성 시점 값입니다. 지금 시세 · 김프는 시세 Tool 결과만 씁니다."})


RAG_TOOLS = [
    Tool(name="search_official_docs", kind="local",
         description="김프가 생기는 이유, 해외송금 한도 · 트래블룰 같은 규정, 거래소 API · 코인 개념처럼 시세 API 로는 알 수 없는 "
                     "배경 지식이나 공식 근거가 필요할 때 부른다. 공식 문서 색인에서 관련 문단과 출처를 찾는다. 지금 가격은 알려 주지 않는다.",
         parameters={"type": "object", "properties": {
             "query": {"type": "string"}, "symbol": {"type": "string", "description": "관련 코인(있으면)"},
             "k": {"type": "integer", "minimum": 1, "maximum": 8, "default": 4}}, "required": ["query"]},
         func=search_official_docs),
]
