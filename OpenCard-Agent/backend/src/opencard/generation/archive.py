"""Portable source archive, built only from a verified manifest."""

import hashlib
import io
import zipfile

from opencard.contracts.internal import PortError, WorkspaceSnapshot

from .static import verify_snapshot


def archive_source(snapshot: WorkspaceSnapshot) -> bytes:
    verify_snapshot(snapshot)
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for source in sorted(snapshot.manifest.files, key=lambda item: item.path):
            entry = zipfile.ZipInfo(source.path, date_time=(1980, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            content = (snapshot.path / source.path).read_bytes()
            if len(content) != source.bytes or hashlib.sha256(content).hexdigest() != source.sha256:
                raise PortError("SOURCE_HASH_MISMATCH", "Source changed while archiving")
            archive.writestr(entry, content)
    verify_snapshot(snapshot)
    return stream.getvalue()
