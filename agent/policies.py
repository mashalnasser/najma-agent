"""The policy pack (English + Arabic): loading, and a small keyword search.

Drop every policy file the organisers give you into policies/ (.md, .txt, .json,
.html, .csv). If the whole pack is small it is put into the cached system prompt;
the search_policy tool works either way.
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from html import unescape

from . import config

_AR_DIACRITICS = re.compile(r"[ً-ْـ]")
_TOKEN = re.compile(r"[\w؀-ۿ]+", re.UNICODE)
_STOP = set("the a an of to and or in on for is are be with by at as it this that you your we our "
            "من في على الى إلى عن ان أن او أو ما هو هي مع هذا هذه التي الذي".split())


def normalize(text: str) -> str:
    t = _AR_DIACRITICS.sub("", text.lower())
    t = re.sub("[إأآا]", "ا", t)
    t = t.replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    return t


def tokens(text: str) -> list[str]:
    out = []
    for w in _TOKEN.findall(normalize(text)):
        if w in _STOP or len(w) < 2:
            continue
        if w.startswith("ال") and len(w) > 4:  # crude Arabic article strip
            w = w[2:]
        out.append(w)
    return out


@dataclass
class Chunk:
    source: str
    text: str


def _read(path) -> str:
    raw = path.read_text(encoding="utf-8", errors="ignore")
    if path.suffix == ".json":
        try:
            return json.dumps(json.loads(raw), ensure_ascii=False, indent=1)
        except ValueError:
            return raw
    if path.suffix in (".html", ".htm"):
        raw = re.sub(r"(?s)<(script|style).*?</\1>", " ", raw)
        return unescape(re.sub(r"<[^>]+>", " ", raw))
    return raw


class PolicyPack:
    def __init__(self, folder=None):
        folder = folder or config.POLICY_DIR
        self.files: dict[str, str] = {}
        if folder.exists():
            for p in sorted(folder.rglob("*")):
                if p.is_file() and p.suffix.lower() in (".md", ".txt", ".json", ".html", ".htm", ".csv", ".yaml", ".yml"):
                    self.files[str(p.relative_to(folder))] = _read(p).strip()
        self.chunks = [Chunk(src, c) for src, text in self.files.items() for c in self._split(text)]
        self._tf = [Counter(tokens(c.text)) for c in self.chunks]
        df = Counter(t for tf in self._tf for t in tf)
        n = max(len(self.chunks), 1)
        self._idf = {t: math.log(1 + n / d) for t, d in df.items()}
        self._avg = sum(sum(tf.values()) for tf in self._tf) / n if self.chunks else 1

    @staticmethod
    def _split(text: str, size: int = 1200) -> list[str]:
        parts = re.split(r"\n(?=#+ )|\n\s*\n", text)
        out, cur = [], ""
        for p in parts:
            if len(cur) + len(p) > size and cur:
                out.append(cur.strip())
                cur = ""
            cur += p + "\n\n"
        if cur.strip():
            out.append(cur.strip())
        return out

    @property
    def total_chars(self) -> int:
        return sum(len(t) for t in self.files.values())

    def full_text(self) -> str:
        return "\n\n".join(f"===== {name} =====\n{text}" for name, text in self.files.items())

    def search(self, query: str, k: int = 5) -> str:
        q = tokens(query)
        if not q or not self.chunks:
            return "No policy text found."
        scores = []
        for i, tf in enumerate(self._tf):
            dl = sum(tf.values()) or 1
            s = 0.0
            for t in q:
                f = tf.get(t, 0)
                if f:
                    s += self._idf.get(t, 0) * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * dl / self._avg))
            scores.append((s, i))
        best = [i for s, i in sorted(scores, reverse=True)[:k] if s > 0]
        if not best:
            return "No matching policy section. Try other words (English and Arabic)."
        return "\n\n---\n\n".join(f"[{self.chunks[i].source}]\n{self.chunks[i].text}" for i in best)
