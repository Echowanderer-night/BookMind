"""Optional offline translation pass. Input: the licensed expanded CSV and a local Marian model."""

import csv, json, sys, re, html
from pathlib import Path
import torch
from transformers import MarianMTModel, MarianTokenizer

source, model_dir, target = sys.argv[1:4]
torch.set_num_threads(3)
tok = MarianTokenizer.from_pretrained(model_dir, local_files_only=True)
model = (
    MarianMTModel.from_pretrained(model_dir, local_files_only=True).eval().cuda().half()
)
rows = sorted(
    csv.DictReader(open(source, encoding="utf-8")), key=lambda r: int(r["book_id"])
)
done = {}
if Path(target).exists():
    for line in Path(target).read_text("utf8").splitlines():
        kind, i, text = json.loads(line)
        done[kind, i] = text


def excerpt(desc):
    text = html.unescape(re.sub(r"<[^>]+>", " ", desc))
    text = re.sub(r"(?<=[a-z][.!?])(?=[A-Z])", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(
        r"^(?:Alternate cover edition.*?[.!]|An alternate cover.*?[.!]|Librarian.s note.*?[.!])\s*",
        "",
        text,
        flags=re.I,
    )
    candidates = [
        m.end()
        for m in re.finditer(r'[.!?](?:[”"])?(?=\s|$)', text[:340])
        if m.end() > 68
    ]
    if not candidates:
        return ""
    return text[: min(candidates, key=lambda x: abs(x - 194))]


with torch.inference_mode(), open(target, "a", encoding="utf8") as out:
    for kind in ["name", "intro"]:
        work = []
        for row in rows:
            i = int(row["book_id"])
            if (kind, i) in done:
                continue
            s = (
                row["title"].split(" (")[0]
                if kind == "name"
                else excerpt(row["description"])
            )
            if not s or not re.search("[a-zA-Z]", s) or len(s) > 345:
                continue
            work.append((i, s))
        work.sort(key=lambda x: (x[0] > 600, len(x[1])))
        for n in range(0, len(work), 96):
            batch = work[n : n + 96]
            x = tok(
                [x[1] for x in batch],
                padding=True,
                truncation=True,
                max_length=128,
                return_tensors="pt",
            ).to("cuda")
            y = model.generate(
                **x,
                num_beams=1,
                max_new_tokens=44 if kind == "name" else 125,
                no_repeat_ngram_size=4,
            )
            translations = tok.batch_decode(y, skip_special_tokens=True)
            for (i, _), t in zip(batch, translations):
                out.write(json.dumps([kind, i, t], ensure_ascii=False) + "\n")
            out.flush()
            if n % 960 == 0:
                print(kind, n, len(work), flush=True)
