"""Counts what is written to the shared (Google Drive) folder, so a test can say "this many changed files,
this many bytes" for a simulated stretch of activity (decision #77: every changed file is uploaded again by
Google Drive, and the old copy is kept for a while).

    with DriveTraffic(shared) as traffic:
        ...run the code...
    traffic.writes_to("ledger")   # how many times a file under shared/ledger was changed
"""
import os
from collections import Counter
from pathlib import Path

from cedarwoodcommon import files


class DriveTraffic:
    def __init__(self, root):
        self.root = Path(root)
        self.writes = Counter()  #: path relative to the root -> times it was changed
        self.bytes = Counter()  #: ... and bytes written to it (appends) or its size afterwards (replacements)

    def _rel(self, path):
        try:
            return Path(path).relative_to(self.root).as_posix()
        except ValueError:
            return None

    def __enter__(self):
        self._append, self._atomic = files.append_jsonl, files.atomic_writer
        traffic = self

        def append_jsonl(path, records):
            before = os.path.getsize(path) if os.path.exists(path) else 0
            traffic._append(path, records)
            rel = traffic._rel(path)
            if rel is not None:
                traffic.writes[rel] += 1
                traffic.bytes[rel] += os.path.getsize(path) - before

        def atomic_writer(path):
            outer = traffic._atomic(path)

            class Wrapper:
                def __enter__(self):
                    return outer.__enter__()

                def __exit__(self, *exc):
                    result = outer.__exit__(*exc)
                    rel = traffic._rel(path)
                    if rel is not None and exc[0] is None:
                        traffic.writes[rel] += 1
                        traffic.bytes[rel] += os.path.getsize(path)
                    return result
            return Wrapper()

        files.append_jsonl, files.atomic_writer = append_jsonl, atomic_writer
        return self

    def __exit__(self, *exc):
        files.append_jsonl, files.atomic_writer = self._append, self._atomic

    def writes_to(self, prefix: str) -> int:
        return sum(n for rel, n in self.writes.items() if rel.startswith(prefix))

    def bytes_to(self, prefix: str) -> int:
        return sum(n for rel, n in self.bytes.items() if rel.startswith(prefix))
