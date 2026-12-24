"""Lexical code search: BM25 over function/class level chunks.

Chunking follows the AST so a hit points at a whole function rather than an
arbitrary window. Identifiers are split on snake_case and camelCase so a query word
like "timeout" matches `http_timeout_ms`.
"""

from __future__ import annotations

import ast
import math
import re
from collections import Counter
from dataclasses import dataclass

STOPWORDS = {
    "the",
    "a",
    "an",
    "and",
    "or",
    "is",
    "are",
    "to",
    "of",
    "in",
    "on",
    "for",
    "it",
    "we",
    "with",
    "this",
    "that",
    "be",
    "as",
    "at",
    "by",
    "from",
    "after",
    "since",
    "but",
    "not",
    "self",
    "return",
    "def",
    "import",
    "none",
    "true",
    "false",
    "our",
    "every",
    "all",
    "was",
    "were",
    "has",
    "have",
    "into",
    "when",
    "then",
    "than",
    "only",
    "one",
    "same",
}
_WORD = re.compile(r"[A-Za-z][A-Za-z0-9]*")


def tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    for word in _WORD.findall(text):
        parts = re.findall(r"[A-Z]?[a-z0-9]+|[A-Z]+(?![a-z])", word)
        for tok in {word.lower(), *(p.lower() for p in parts)}:
            if len(tok) > 1 and tok not in STOPWORDS:
                tokens.append(tok)
    return tokens


@dataclass
class Chunk:
    file: str
    start: int
    end: int
    name: str
    text: str


def chunk_file(name: str, text: str) -> list[Chunk]:
    lines = text.splitlines()
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return [Chunk(name, 1, max(len(lines), 1), "<module>", text)]
    chunks: list[Chunk] = []
    covered: set[int] = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            start = min([d.lineno for d in node.decorator_list] + [node.lineno])
            end = node.end_lineno or node.lineno
            chunks.append(Chunk(name, start, end, node.name, "\n".join(lines[start - 1 : end])))
            covered.update(range(start, end + 1))
    rest = [i for i in range(1, len(lines) + 1) if i not in covered and lines[i - 1].strip()]
    if rest:
        body = "\n".join(lines[i - 1] for i in rest)
        chunks.append(Chunk(name, rest[0], rest[-1], "<module>", body))
    return chunks


class BM25Index:
    def __init__(self, files: dict[str, str], k1: float = 1.4, b: float = 0.75) -> None:
        self.chunks = [c for name, text in sorted(files.items()) for c in chunk_file(name, text)]
        # File paths are part of the document: "checkout" should find orders/checkout.py.
        self.docs = [Counter(tokenize(c.text + " " + c.file)) for c in self.chunks]
        self.lengths = [sum(d.values()) for d in self.docs]
        self.avg = (sum(self.lengths) / len(self.lengths)) if self.lengths else 1.0
        df: Counter = Counter()
        for d in self.docs:
            df.update(d.keys())
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.k1, self.b = k1, b

    def search(self, query: str, k: int = 5) -> list[tuple[Chunk, float]]:
        q = Counter(tokenize(query))
        scored = []
        for chunk, doc, length in zip(self.chunks, self.docs, self.lengths, strict=True):
            s = 0.0
            for term in q:
                tf = doc.get(term, 0)
                if tf:
                    norm = tf + self.k1 * (1 - self.b + self.b * length / self.avg)
                    s += self.idf[term] * tf * (self.k1 + 1) / norm
            if s > 0:
                scored.append((chunk, s))
        scored.sort(key=lambda x: (-x[1], x[0].file, x[0].start))
        return scored[:k]
