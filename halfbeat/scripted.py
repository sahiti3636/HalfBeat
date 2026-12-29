"""Reads the recording script."""
import re


def script_lines(path):
    out = {}
    for m in re.finditer(r"^(\d+)\. (.+)$", open(path).read().split("## Lines 1-20", 1)[1], re.M):
        out[int(m[1])] = re.sub(r"\s+", " ", m[2].replace("**[pause]**", " ")).strip()
    return out
