"""Compress read_file results against an earlier full result in this trajectory."""
from difflib import unified_diff
from time import perf_counter
from minhash import Index, signature


class ContentCache:
    def __init__(self):
        self.index = Index()
        self.full = {}
        self.seconds = 0.0
        self.hits = 0
        self.example = None

    def render(self, path, output, messages):
        start = perf_counter()
        try:
            if len(output) < 256 or output.startswith("ERROR:"):
                return output
            sig = signature(output)
            for _, key in self.index.matches(sig, 0.45):
                old_path, old = self.full[key]
                if not any(m.get("role") == "tool" and m.get("text") == old for m in messages):
                    continue
                lines = list(unified_diff(old.split("\n"), output.split("\n"),
                                          fromfile=old_path, tofile=path, lineterm=""))
                delta = f"[reuse] {path} relative to full read of {old_path}:\n"
                delta += "\n".join(lines) if lines else "Identical output."
                if len(delta) < len(output) * 0.8:
                    self.hits += 1
                    if self.example is None:
                        self.example = dict(base=old_path, path=path, original_chars=len(output),
                                            replacement_chars=len(delta), delta=delta)
                    return delta
            key = len(self.full)
            self.full[key] = (path, output)
            self.index.add(key, sig)
            return output
        finally:
            self.seconds += perf_counter() - start
