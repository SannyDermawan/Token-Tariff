"""Reading the agent's answer: the RESULT line, and which language it is in. No model is involved."""
from __future__ import annotations

import json
import re


def parse_result(reply: str) -> dict | None:
    """Read the last RESULT line. Tolerates markdown around it, nothing else."""
    found = None
    for m in re.finditer(r"RESULT[\s*`:]*", reply or ""):
        start = reply.find("{", m.end() - 1)
        if start == -1 or reply[m.end():start].strip("`* \n:json"):
            continue
        try:
            obj, _ = json.JSONDecoder().raw_decode(reply[start:])
        except ValueError:
            continue
        if isinstance(obj, dict):
            found = obj
    return found


_ID = set("yang untuk dan anda dengan dari ini itu di ke pada adalah tidak ada bisa akan atau jika sudah berikut biaya biayanya uang kembalian sisa slot tersedia kantor saya hari tanggal pukul jam mulai perlu harus juga oleh sebesar kurang".split())
_EN = set("the to and you of your for is are with from this that on at in a an will need it be if have can not available office day date starting costs cost fee change short total left i would please also".split())


_ASK_ID = _ID | set("berapa apa apakah gimana bagaimana butuh mau bikin buat uang totalnya kembaliannya rangkap kilat cepat besok lusa senin selasa rabu kamis jumat dokumen syarat hilang paspor perpanjang dong ya".split())


def leaning(text: str) -> str:
    """Which of the two languages a short question looks more like. Only used to label a visitor's trace."""
    words = re.findall(r"[a-z]+", text.lower())
    return "id" if sum(w in _ASK_ID for w in words) > sum(w in _EN for w in words) else "en"


def reply_language(text: str) -> str | None:
    """English or Indonesian, by counting everyday words. None when there is too little text to tell."""
    words = re.findall(r"[a-z]+", re.sub(r"RESULT.*", "", text or "", flags=re.S).lower())
    i, e = sum(w in _ID for w in words), sum(w in _EN for w in words)
    if i + e < 3 or max(i, e) < 2 * min(i, e):
        return None
    return "id" if i > e else "en"
