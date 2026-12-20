"""Build a local passage index from explicitly supplied public or licensed PDFs."""

import hashlib
import json
import sys
from pathlib import Path
from urllib.parse import urlsplit

from marketdata import DATA, SYMS, dump, read


def ingest(manifest):
    import fitz

    entries = json.loads(manifest.read_text())
    dest = DATA / "passages.json.gz"
    docs = read(dest) if dest.exists() else {}
    for item in entries:
        code = item["symbol"]
        url = item["url"]
        if code not in SYMS or urlsplit(url).scheme != "https":
            raise ValueError("Check symbol and citation URL")
        source = manifest.parent / item["file"]
        for key in list(docs):
            if docs[key]["url"] == url:
                del docs[key]
        with fitz.open(source) as pdf:
            for p in pdf:
                content = " ".join(p.get_text("text", sort=True).split())
                for i in range(0, len(content), 680):
                    chunk = content[i : i + 790]
                    if len(chunk) < 75:
                        continue
                    idx = hashlib.sha256(f"{url}#{p.number}-{i}".encode()).hexdigest()[
                        :24
                    ]
                    docs[idx] = dict(
                        symbol=code,
                        title=item["title"],
                        url=url,
                        date=item.get("published"),
                        kind=item["kind"],
                        period=item["period"],
                        page=p.number + 1,
                        content=chunk,
                    )
    dump(dest, docs)
    print("Indexed", len(docs), "passages")


if __name__ == "__main__":
    ingest(Path(sys.argv[1]))
