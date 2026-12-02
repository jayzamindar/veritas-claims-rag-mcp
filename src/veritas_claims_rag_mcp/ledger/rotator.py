"""Daily JSONL audit log rotation (50MB per-file cap) and retention pruning."""

from __future__ import annotations

import os
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

_AUDIT_FILE_PATTERN = re.compile(r"^audit-(\d{4}-\d{2}-\d{2})(?:\.(\d+))?\.jsonl$")


class JsonlAuditRotator:
    """Manage daily audit-YYYY-MM-DD.jsonl rotation, 50MB file caps, and retention pruning."""

    def __init__(
        self,
        log_dir: Path,
        max_file_size_bytes: int = 50 * 1024 * 1024,
        max_retention_days: int = 30,
        max_total_size_bytes: int = 500 * 1024 * 1024,
    ) -> None:
        if max_file_size_bytes <= 0:
            raise ValueError("max_file_size_bytes must be positive.")
        if max_retention_days <= 0:
            raise ValueError("max_retention_days must be positive.")
        if max_total_size_bytes <= 0:
            raise ValueError("max_total_size_bytes must be positive.")

        self._log_dir = Path(log_dir)
        self._max_file_size_bytes = max_file_size_bytes
        self._max_retention_days = max_retention_days
        self._max_total_size_bytes = max_total_size_bytes
        self._log_dir.mkdir(parents=True, exist_ok=True)

    def _resolve_target_file(self, now_utc: datetime, incoming_bytes: int) -> Path:
        """Return the active daily JSONL file path, rotating if it exceeds max_file_size_bytes."""
        date_str = now_utc.astimezone(UTC).strftime("%Y-%m-%d")
        base_file = self._log_dir / f"audit-{date_str}.jsonl"
        if not base_file.exists():
            return base_file

        if base_file.stat().st_size + incoming_bytes <= self._max_file_size_bytes:
            return base_file

        seq = 1
        while True:
            candidate = self._log_dir / f"audit-{date_str}.{seq}.jsonl"
            if (
                not candidate.exists()
                or candidate.stat().st_size + incoming_bytes <= self._max_file_size_bytes
            ):
                return candidate
            seq += 1

    def write_line(self, json_line: str, now_utc: datetime | None = None) -> Path:
        """Append a single UTF-8 JSONL line with rotation and retention pruning."""
        current = (now_utc or datetime.now(UTC)).astimezone(UTC)
        payload = json_line.rstrip("\r\n") + "\n"
        incoming_bytes = len(payload.encode("utf-8"))

        target = self._resolve_target_file(current, incoming_bytes)
        with target.open("a", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())

        self.prune(now_utc=current, protected_path=target)
        return target

    def list_audit_files(self) -> list[Path]:
        """Return all managed audit-*.jsonl files sorted oldest-first."""
        files: list[tuple[str, int, Path]] = []
        if not self._log_dir.exists():
            return []
        for entry in self._log_dir.iterdir():
            if not entry.is_file():
                continue
            match = _AUDIT_FILE_PATTERN.match(entry.name)
            if match:
                date_part = match.group(1)
                seq_part = int(match.group(2) or "0")
                files.append((date_part, seq_part, entry))
        files.sort(key=lambda item: (item[0], item[1], item[2].name))
        return [item[2] for item in files]

    def prune(
        self,
        now_utc: datetime | None = None,
        protected_path: Path | None = None,
    ) -> list[Path]:
        """Prune expired files (> retention days) and enforce cumulative size ceiling."""
        current = (now_utc or datetime.now(UTC)).astimezone(UTC)
        cutoff_date = (current - timedelta(days=self._max_retention_days)).date()
        deleted: list[Path] = []
        remaining: list[Path] = []

        for path in self.list_audit_files():
            if protected_path is not None and path.resolve() == protected_path.resolve():
                remaining.append(path)
                continue
            match = _AUDIT_FILE_PATTERN.match(path.name)
            if match is None:
                continue
            file_date = datetime.strptime(match.group(1), "%Y-%m-%d").replace(tzinfo=UTC).date()
            if file_date < cutoff_date:
                path.unlink(missing_ok=True)
                deleted.append(path)
            else:
                remaining.append(path)

        total_bytes = sum(p.stat().st_size for p in remaining if p.exists())
        for path in remaining:
            if total_bytes <= self._max_total_size_bytes:
                break
            if protected_path is not None and path.resolve() == protected_path.resolve():
                continue
            if path.exists():
                size = path.stat().st_size
                path.unlink(missing_ok=True)
                total_bytes -= size
                deleted.append(path)

        return deleted
