"""Prepare a traceable Russian educational reading corpus from a pinned Wikimedia snapshot."""
import collections
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys
import pyarrow.parquet as pq
from huggingface_hub import HfApi, hf_hub_download

SOURCE = "wikimedia/wikipedia"
REVISION = "90f4255398cf28a623e5843079bd99bce484e8ba"
CONFIG = "20231101.ru"
TOPICS = {
    "language": r"грамматик|лингвист|орфограф|пунктуац|фонетик|морфологи|синтаксис|русский язык|словообразован|лексик",
    "literature": r"сказк|басн|литератур|фольклор|поэзи|проз[аы]|чехов|толстой|пушкин|ушинский|афанасьев",
    "mathematics": r"математик|арифметик|алгебр|геометр|теорем|уравнен|интеграл|дифференциал|множест|числ[оа]|вероятност|статистик",
    "physics": r"физик|механик|термодинамик|электр|магнит|оптик|квант|энерги|движен|астроном|скорост|ускорен",
    "science": r"биологи|хими[яи]|молекул|атом|клетк|ботаник|зоологи|геологи|экологи|физиологи|анатоми",
    "engineering": r"инженер|робот|машиностро|программир|алгоритм|вычислен|конструкц|материаловед|механизм|технологи",
}
patterns = {k: re.compile(v, re.I) for k,v in TOPICS.items()}
root = Path(sys.argv[1])
root.mkdir(parents=True, exist_ok=False)
cache = root.parent / "source-cache"
api = HfApi()
info = api.dataset_info(SOURCE, revision=REVISION, files_metadata=True)
if info.sha != REVISION:
    raise ValueError("Snapshot revision mismatch")
paths = sorted(f.rfilename for f in info.siblings if f.rfilename.startswith(CONFIG + "/") and f.rfilename.endswith(".parquet"))
if len(paths) != 21:
    raise ValueError(f"Expected 21 shards, got {len(paths)}")
counts = collections.Counter()
topic_counts = collections.Counter()
shards = []
seen = set()
with gzip.open(root / "reading.jsonl.gz", "wt", encoding="utf-8", compresslevel=6) as out:
    for name in paths:
        path = Path(hf_hub_download(SOURCE, name, repo_type="dataset", revision=REVISION, local_dir=cache))
        with path.open("rb") as f:
            sha = hashlib.file_digest(f, "sha256").hexdigest()
        pf = pq.ParquetFile(path)
        fields = ["id", "url", "title", "text"]
        if not set(fields).issubset(pf.schema_arrow.names):
            raise ValueError("Unexpected source schema")
        rows = accepted = 0
        for batch in pf.iter_batches(batch_size=64, columns=fields):
            for row in batch.to_pylist():
                rows += 1
                title, body, url = row["title"], row["text"], row["url"]
                if not all(isinstance(v,str) for v in (title,body,url)) or not url.startswith("https://ru.wikipedia.org/"):
                    counts["invalid"] += 1
                    continue
                topics = [k for k,p in patterns.items() if p.search(title)]
                if not topics:
                    counts["outside_subject_selection"] += 1
                    continue
                if len(body.strip()) < 300:
                    counts["short"] += 1
                    continue
                digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
                if digest in seen:
                    counts["duplicate"] += 1
                    continue
                seen.add(digest)
                n = int(hashlib.sha256(str(row["id"]).encode()).hexdigest()[:16],16)%100
                split = "train" if n < 96 else "validation" if n < 98 else "test"
                record = {"source": SOURCE, "revision": REVISION, "config": CONFIG, "article_id": row["id"], "title": title, "url": url, "text": body, "sha256": digest, "topics": topics, "split": split, "license_declared": ["CC-BY-SA-3.0","GFDL"], "training_approved": False}
                out.write(json.dumps(record, ensure_ascii=False, separators=(",",":"))+"\n")
                accepted += 1
                counts[split] += 1
                topic_counts.update(topics)
        if rows != pf.metadata.num_rows:
            raise ValueError("Incomplete parquet scan")
        shards.append({"path":name,"sha256":sha,"rows":rows,"accepted":accepted})
        del pf
        path.unlink()
        print("READING_SHARD",name,"rows",rows,"accepted",accepted,flush=True)
if not all(counts[k] > 0 for k in ("train","validation","test")):
    raise ValueError("Missing selected splits")
with (root/"reading.jsonl.gz").open("rb") as f:
    digest=hashlib.file_digest(f,"sha256").hexdigest()
manifest={"source":SOURCE,"revision":REVISION,"config":CONFIG,"source_url":"https://huggingface.co/datasets/wikimedia/wikipedia/tree/"+REVISION+"/"+CONFIG,"counts":dict(counts),"topic_counts":dict(topic_counts),"shards":shards,"archive_sha256":digest,"training_approved":False,"limitations":"Title-based subject selection; source article URLs retained for attribution; separate content/privacy and redistribution checks pending."}
(root/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
print("READING_COUNTS",json.dumps(dict(counts)), "TOPICS",json.dumps(dict(topic_counts)),flush=True)
