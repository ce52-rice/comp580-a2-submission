"""Deterministic 128-component MinHash and a 32-band LSH index."""
import hashlib
import random
import re
from collections import defaultdict

PRIME = (1 << 61) - 1
_rng = random.Random(580)
COEFFICIENTS = [(_rng.randrange(1, PRIME), _rng.randrange(PRIME)) for _ in range(128)]


def signature(text):
    words = re.findall(r"\w+", text.casefold())
    shingles = {" ".join(group) for group in zip(words, words[1:], words[2:])}
    if not shingles:
        return ()
    values = [int.from_bytes(hashlib.blake2b(s.encode(), digest_size=8).digest(), "big") % PRIME
              for s in shingles]
    return tuple(min((a * x + b) % PRIME for x in values) for a, b in COEFFICIENTS)


class Index:
    def __init__(self):
        self.buckets = defaultdict(set)
        self.signatures = {}

    def add(self, key, sig):
        if sig:
            self.signatures[key] = sig
            for i in range(0, len(sig), 4):
                self.buckets[i, sig[i:i + 4]].add(key)

    def matches(self, sig, threshold):
        keys = set()
        for i in range(0, len(sig), 4):
            keys.update(self.buckets.get((i, sig[i:i + 4]), ()))
        scored = [(sum(x == y for x, y in zip(sig, self.signatures[k])) / 128, k)
                  for k in keys]
        return sorted((pair for pair in scored if pair[0] >= threshold), reverse=True)
