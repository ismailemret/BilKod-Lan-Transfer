"""Fake transfer events driven by Tk timers, for UI demos and tests.

No socket or disk I/O happens here: progress and results are computed in memory
from the offer metadata, so the UI can be exercised before the transfer layer
is integrated.
"""

from collections.abc import Callable
from dataclasses import dataclass
import tkinter as tk

from contracts.models import (
    TransferOffer,
    TransferProgress,
    TransferResult,
    TransferStatus,
)


DEFAULT_INTERVAL_MS = 200
# Bytes per second used on successive ticks, so the speed indicator visibly changes.
SPEED_PATTERN_BPS = (430_000.0, 610_000.0, 880_000.0, 1_350_000.0, 1_020_000.0, 720_000.0)


@dataclass(frozen=True)
class FakeScenario:
    """Where a fake transfer stops and which technical error it reports."""

    description: str
    fail_at_percent: float | None = None
    error_message: str | None = None


SCENARIOS: dict[str, FakeScenario] = {
    "success": FakeScenario("Normal tamamlanma"),
    "connection_lost": FakeScenario(
        "Bağlantı kopması",
        fail_at_percent=45.0,
        error_message=(
            "ConnectionResetError: [WinError 10054] An existing connection "
            "was forcibly closed by the remote host"
        ),
    ),
    "timeout": FakeScenario(
        "Zaman aşımı", fail_at_percent=20.0, error_message="TimeoutError: timed out"
    ),
    "hash_mismatch": FakeScenario(
        "SHA-256 uyuşmazlığı",
        fail_at_percent=100.0,
        error_message="SHA-256 mismatch: received file does not match the offer",
    ),
    "disk_error": FakeScenario(
        "Disk yazma hatası",
        fail_at_percent=70.0,
        error_message="OSError: [Errno 28] No space left on device",
    ),
}


class FakeTransfer:
    """Emit progress and a final result for one offer on the Tk event loop."""

    def __init__(
        self,
        widget: tk.Misc,
        offer: TransferOffer,
        scenario: str = "success",
        *,
        on_progress: Callable[[TransferProgress], None],
        on_result: Callable[[TransferResult], None],
        interval_ms: int = DEFAULT_INTERVAL_MS,
    ) -> None:
        if scenario not in SCENARIOS:
            raise ValueError(f"Unknown fake transfer scenario: {scenario!r}")
        if interval_ms <= 0:
            raise ValueError("interval_ms must be greater than zero")
        self.offer = offer
        self.scenario = SCENARIOS[scenario]
        self.finished = False
        self._widget = widget
        self._on_progress = on_progress
        self._on_result = on_result
        self._interval_ms = interval_ms
        self._transferred_bytes = 0
        self._tick = 0
        self._after_id: str | None = None

    def start(self) -> None:
        """Begin emitting one step per interval until the transfer ends."""
        if not self.finished and self._after_id is None:
            self._after_id = self._widget.after(self._interval_ms, self._run_tick)

    def step(self) -> None:
        """Advance one interval: emit progress, then the result at the end."""
        if self.finished:
            return
        total = self.offer.file_size_bytes
        fail_at = self.scenario.fail_at_percent
        stop_at = total if fail_at is None else int(total * fail_at / 100)
        speed_bps = SPEED_PATTERN_BPS[self._tick % len(SPEED_PATTERN_BPS)]
        self._tick += 1
        self._transferred_bytes = min(
            stop_at, self._transferred_bytes + int(speed_bps * self._interval_ms / 1000)
        )
        percentage = 100.0 if total == 0 else round(self._transferred_bytes * 100 / total, 2)
        self._on_progress(
            TransferProgress(
                transfer_id=self.offer.transfer_id,
                transferred_bytes=self._transferred_bytes,
                total_bytes=total,
                speed_bps=speed_bps,
                percentage=percentage,
            )
        )
        if self._transferred_bytes >= stop_at:
            if fail_at is None:
                self._finish(TransferStatus.COMPLETED)
            else:
                self._finish(TransferStatus.FAILED, self.scenario.error_message)

    def cancel(self) -> None:
        """Stop emitting progress and report the transfer as cancelled."""
        if not self.finished:
            self._finish(TransferStatus.CANCELLED)

    def _run_tick(self) -> None:
        self._after_id = None
        self.step()
        if not self.finished:
            self._after_id = self._widget.after(self._interval_ms, self._run_tick)

    def _finish(self, status: TransferStatus, error_message: str | None = None) -> None:
        self.finished = True
        if self._after_id is not None:
            self._widget.after_cancel(self._after_id)
            self._after_id = None
        self._on_result(
            TransferResult(
                transfer_id=self.offer.transfer_id,
                status=status,
                error_message=error_message,
            )
        )
