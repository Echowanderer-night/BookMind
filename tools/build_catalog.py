"""Join Goodbooks expansions by two identifiers. No training inputs are modified."""

from pathlib import Path
import csv
import html
import json
import re
import sys
from collections import Counter

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from api.names import ZH


def prose(text):
    s = html.unescape(re.sub(r"<[^>]{1,200}>", " ", text))
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"(?<=[a-z!?])\.(?=[A-Z][a-z])", ". ", s)
    cleaned = re.sub(
        r"^(?:(?:an? )?alternat(?:e|ive) cover (?:edition|of|for).*?(?:here\.|\.\s)|(?:librarian.s )?note:\s*(?:this|an) (?:is |alternative |alternate )?(?:an )?alternate cover.*?\.\s)",
        "",
        s,
        flags=re.I,
    )
    return cleaned.strip() if len(cleaned.strip()) >= 65 else s


def translation(text, heading):
    t = re.sub(r"(?<=[\u3400-\u9fff]) +(?=[\u3400-\u9fff])", "", text.strip())
    t = re.sub(r"(?<=[\u3400-\u9fff]),", "，", t)
    t = re.sub(r"(?<=[\u3400-\u9fff])\?", "？", t)
    if re.search(
        r"([^\s])\1{3}|(.{2,6})\2\2|[<>]|https?://|[{}]|ISBN|封面|封皮|版本说明|重新发行|链接|www\.|\.com|图书馆员|替代版|^注[:：]",
        t,
        re.I,
    ):
        return ""
    if not re.search(r"[\u3400-\u9fff]", t):
        return ""
    if heading:
        if (
            len(t) > 20
            or len(t) < 2
            or re.search(r"[\u0600-\u06ff]|[a-zA-Z]{5}|[.!?？。！]{2}|订阅|^第\d+页", t)
        ):
            return ""
        if len(re.findall(r"[\u3400-\u9fff]", t)) < len(t) * 0.65:
            return ""
    else:
        if len(t) < 24 or len(t) > 172 or t[-1] in ",，:：、":
            return ""
        if len(re.findall(r"[\u3400-\u9fff]", t)) < len(t) * 0.55:
            return ""
        if t[-1] not in '。！？.!?”）"':
            t += "。"
    return t


def remote(row):
    url = row["image_url"]
    if re.fullmatch(r"https://images\.gr-assets\.com/books/\d+m/\d+\.jpg", url):
        return url
    isbn = row["isbn"].strip().zfill(10)
    if (
        re.fullmatch(r"\d{9}[\dX]", isbn)
        and int(isbn[:9])
        and sum((10 - k) * (10 if ch == "X" else int(ch)) for k, ch in enumerate(isbn))
        % 11
        == 0
    ):
        return f"https://images-na.ssl-images-amazon.com/images/P/{isbn}.01.M.jpg"
    return ""


def build(source, translated):
    base = list(csv.DictReader((root / "data/books.csv").open(encoding="utf8")))
    expanded = {
        r["goodreads_book_id"]: r for r in csv.DictReader(open(source, encoding="utf8"))
    }
    assert len(base) == len(expanded) == 10000
    names = ZH.copy()
    for line in (root / "tools/titles_zh.txt").read_text("utf8").splitlines():
        if not line.strip():
            continue
        start, s = line.split(" ", 1)
        for offset, name in enumerate(s.split("|")):
            names[int(start) + offset] = name
    notes = {}
    for line in (root / "tools/reading_notes.txt").read_text("utf8").splitlines():
        if not line.strip():
            continue
        i, name, text = line.split(" ", 2)
        names[int(i)] = name
        notes[int(i)] = text
    translations = {}
    for line in Path(translated).read_text("utf8").splitlines():
        if not line.endswith("]"):
            continue
        kind, i, value = json.loads(line)
        translations[kind, i] = translation(value, kind == "name")
    sources = root / "artifacts/cover_sources.json"
    refs = json.loads(sources.read_text("utf8")) if sources.exists() else {}
    catalog = {}
    for b in base:
        i = int(b["book_id"])
        r = expanded[b["goodreads_book_id"]]
        assert int(r["book_id"]) == i
        img = root / "artifacts/covers" / f"{i}.jpg"
        if img.with_suffix(".source.txt").exists():
            refs[str(i)] = img.with_suffix(".source.txt").read_text("utf8").strip()
        title = names.get(i)
        summary = notes.get(i) or prose(r["description"])
        assert len(summary) > 0, i
        pages = int(float(r["pages"] or 0))
        row = dict(
            title=title,
            summary=summary,
            pages=pages if 0 < pages < 50000 else 0,
            cover=f"/covers/{i}.jpg" if img.exists() else remote(b),
            alias=translations.get(("name", i)) if not title else "",
            intro=translations.get(("intro", i)) if i not in notes else "",
        )
        catalog[i] = {k: v for k, v in row.items() if v}
    sources.write_text(json.dumps(refs, indent=1), encoding="utf8")
    (root / "artifacts/catalog.json").write_text(
        json.dumps(catalog, ensure_ascii=False, separators=(",", ":")), encoding="utf8"
    )
    print(Counter(k for d in catalog.values() for k in d))
    print("Local covers", len(refs))


if __name__ == "__main__":
    build(*sys.argv[1:])
