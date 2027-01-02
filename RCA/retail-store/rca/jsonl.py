"""Stream records and publish verified JSON Lines files on the same filesystem."""
import json
from itertools import zip_longest
from tempfile import NamedTemporaryFile


def read(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def write(path, records):
    """Re-read the source after serialization. Large trace arrays stay one turn at a time."""
    with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as stream:
        temp = path.parent / stream.name
        try:
            for record in records():
                stream.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
            stream.close()
            if any(a != b for a, b in zip_longest(records(), read(temp), fillvalue=object())):
                raise ValueError(f"JSONL verification failed for {path}")
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)
