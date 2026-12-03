import re
def reconstruct(base, delta):
    base_lines = base.split("\n")
    lines = delta.split("\n")[1:]
    if lines == ["Identical output."]:
        return base
    if not (lines[0].startswith("--- ") and lines[1].startswith("+++ ")):
        raise ValueError("Unexpected delta headers")
    out = []
    cursor = 0
    for line in lines[2:]:
        if line.startswith("@@"):
            m = re.fullmatch(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@.*",line)
            if not m:
                raise ValueError(f"Unexpected hunk header {line}")
            offset = int(m[1]) if m[2] == "0" else int(m[1])-1
            if not cursor <= offset <= len(base_lines):
                raise ValueError("Hunk outside base")
            out.extend(base_lines[cursor:offset])
            cursor = offset
            continue
        if line[:1] not in {" ", "+", "-"}:
            raise ValueError("Unexpected diff line")
        if line[0] in " -":
            if cursor >= len(base_lines) or base_lines[cursor] != line[1:]:
                raise ValueError("Hunk has different base text")
            cursor += 1
        if line[0] in " +":
            out.append(line[1:])
    return "\n".join(out+base_lines[cursor:])


