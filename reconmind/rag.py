from __future__ import annotations
import os
import re
import math
from collections import Counter
from pathlib import Path
from .settings import KNOWLEDGE_DIR, CHROMA_PATH, EMBEDDING_MODEL, has_cloud_key

TOKEN = re.compile(r'[\w-]+')

def tokenize(text: str) -> list[str]:
    return TOKEN.findall(text.lower())

def load_chunks(directory: Path = KNOWLEDGE_DIR, chunk_chars: int = 1000, overlap: int = 100) -> list[dict]:
    docs = []
    for path in sorted(directory.rglob('*.md')):
        content = path.read_text(encoding='utf-8')
        if not content.strip(): continue
        # Simple paragraph-based chunks to avoid requiring local embedding downloads.
        start = 0; index = 0
        while start < len(content):
            end = min(start+chunk_chars, len(content))
            if end < len(content):
                boundary = content.rfind('\n', start+chunk_chars//2, end)
                if boundary > start: end = boundary+1
            chunk = content[start:end].strip()
            if chunk:
                docs.append({'id':f'{path.stem}:{index}','source':path.name,'text':chunk})
            if end == len(content): break
            start = max(end-overlap,start+1)
            index += 1
    return docs

class HybridRetriever:
    """BM25 + OpenAI embeddings in Chroma + reciprocal rank fusion + lexical rerank.

    When no cloud credentials exist, keyword search works but is explicitly labelled
    keyword-only; it is not misrepresented as hybrid/vector retrieval.
    """
    def __init__(self, directory: Path = KNOWLEDGE_DIR, chroma_path: Path = CHROMA_PATH):
        self.chunks = load_chunks(directory)
        self.chroma_path = chroma_path
        self._collection = None
        self._embed_client = None
        self._vector_error = None

    def _embed(self, texts: list[str]) -> list[list[float]]:
        from openai import OpenAI
        if self._embed_client is None: self._embed_client = OpenAI()
        result = self._embed_client.embeddings.create(model=EMBEDDING_MODEL, input=texts)
        return [item.embedding for item in result.data]

    def index(self) -> str:
        if not self.chunks: return 'empty'
        if not has_cloud_key(): return 'keyword-only (OPENAI_API_KEY missing)'
        try:
            import chromadb
            self.chroma_path.mkdir(parents=True, exist_ok=True)
            client = chromadb.PersistentClient(path=str(self.chroma_path))
            self._collection = client.get_or_create_collection(name='reconmind_knowledge', embedding_function=None)
            # Explicit API embeddings avoid unapproved local model inference/downloads.
            for i in range(0,len(self.chunks),32):
                batch = self.chunks[i:i+32]
                existing = set(self._collection.get(ids=[x['id'] for x in batch],include=[])['ids'])
                missing = [x for x in batch if x['id'] not in existing]
                if missing:
                    vectors = self._embed([x['text'] for x in missing])
                    self._collection.upsert(ids=[x['id'] for x in missing],documents=[x['text'] for x in missing],
                                            metadatas=[{'source':x['source']} for x in missing],embeddings=vectors)
            return 'hybrid-ready'
        except Exception as exc:
            self._vector_error = f'{type(exc).__name__}: {exc}'
            self._collection = None
            return f'keyword-only (vector indexing failed: {type(exc).__name__})'

    def search(self, query: str, limit: int = 5) -> dict:
        if not self.chunks: return {'mode':'empty','results':[]}
        docs = [tokenize(x['text']) or [''] for x in self.chunks]
        query_tokens = tokenize(query)
        try:
            from rank_bm25 import BM25Okapi
            scores = BM25Okapi(docs).get_scores(query_tokens)
        except ImportError:
            # Equivalent small pure-Python BM25 fallback for development environments.
            n, avgdl = len(docs), sum(len(d) for d in docs)/max(len(docs),1)
            df = Counter(t for row in docs for t in set(row))
            scores = []
            for row in docs:
                tf = Counter(row)
                score = 0.0
                for term in query_tokens:
                    if tf[term]:
                        idf = math.log(1 + (n - df[term] + 0.5)/(df[term] + 0.5))
                        score += idf * (tf[term] * 2.5) / (tf[term] + 1.5*(0.25 + 0.75*len(row)/max(avgdl,1)))
                scores.append(score)
        lexical = [i for i in sorted(range(len(self.chunks)), key=lambda i:float(scores[i]),reverse=True) if scores[i] > 0][:15]
        ranks: dict[str,float] = {}
        methods: dict[str,set] = {}
        for idx,pos in enumerate(lexical):
            item_id = self.chunks[pos]['id']
            ranks[item_id] = ranks.get(item_id,0)+1/(60+idx+1)
            methods.setdefault(item_id,set()).add('BM25')
        mode = 'keyword-only'
        if self._collection is None and has_cloud_key(): self.index()
        if self._collection is not None:
            try:
                vector = self._embed([query])[0]
                response = self._collection.query(query_embeddings=[vector],n_results=min(15,len(self.chunks)),include=['documents','metadatas'])
                for rank,item_id in enumerate(response['ids'][0]):
                    ranks[item_id] = ranks.get(item_id,0)+1/(60+rank+1)
                    methods.setdefault(item_id,set()).add('vector')
                mode = 'hybrid'
            except Exception as exc:
                self._vector_error = f'{type(exc).__name__}: {exc}'
                mode = 'keyword-only (vector unavailable)'
        by_id = {x['id']:x for x in self.chunks}
        q_tokens = set(tokenize(query))
        def rerank(item_id: str) -> float:
            passage = set(tokenize(by_id[item_id]['text']))
            coverage = len(q_tokens & passage)/max(len(q_tokens),1)
            return ranks[item_id]*100 + coverage*0.25
        selected = sorted((x for x in ranks if x in by_id), key=rerank,reverse=True)[:limit]
        return {'mode':mode,'results':[{**by_id[x],'score':round(rerank(x),4),'retrieved_by':sorted(methods[x])} for x in selected],
                'vector_error':self._vector_error}
