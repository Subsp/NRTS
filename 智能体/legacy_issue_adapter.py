"""Read old per-run diagnostics without changing their archive or promoting their status."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

MAX_ARCHIVE_BYTES = 16 * 1024 * 1024


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


class LegacyIssueAdapter:
    def __init__(self, archive):
        archive = Path(archive)
        with archive.open("rb") as stream:
            payload = stream.read(MAX_ARCHIVE_BYTES + 1)
        if len(payload) > MAX_ARCHIVE_BYTES:
            raise ValueError("Legacy diagnostic archive exceeds the read budget.")
        self.archive_sha256 = sha256(payload).hexdigest()
        root = json.loads(payload.decode("utf-8-sig"), object_pairs_hook=_unique_keys)
        self._issues = root["issues"] if isinstance(root, dict) else root
        if not isinstance(self._issues, list) or not all(isinstance(row, dict) for row in self._issues):
            raise ValueError("Expected an explicit archive issue list.")

    def get(self, diagnostic_id):
        matches = [row for row in self._issues if row.get("id") == diagnostic_id]
        if len(matches) != 1:
            raise ValueError("Legacy diagnostic identity is absent or ambiguous.")
        return deepcopy(matches[0])

    def import_arguments(self, diagnostic_id, *, scope, subject_refs, affected_record_refs=(), reason):
        """Prepare data for the trusted Core importer. This adapter writes no files."""
        return {
            "archiveSha256": self.archive_sha256,
            "diagnostic": self.get(diagnostic_id),
            "scope": scope,
            "subjectRefs": list(subject_refs),
            "affectedRecordRefs": list(affected_record_refs),
            "reason": reason,
        }
