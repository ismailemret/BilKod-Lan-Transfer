"""BİLKOD LAN Transfer UI using in-memory device and offer fixtures."""

import argparse
from collections.abc import Callable
from datetime import datetime
import tkinter as tk
from tkinter import ttk

from contracts.models import (
    DeviceInfo,
    TransferOffer,
    TransferProgress,
    TransferResult,
    TransferStatus,
)
from fixtures.fake_devices import get_mock_devices
from ui.error_dialog import TransferErrorDialog
from ui.error_messages import ErrorGuide, guide_for_result
from ui.offer_dialog import IncomingOfferDialog, format_size
from utils.logger import get_logger


logger = get_logger(__name__)

NO_VALUE = "-"
RESULT_STATUS_TEXT = {
    TransferStatus.COMPLETED: "Aktarım Tamamlandı",
    TransferStatus.FAILED: "Aktarım Başarısız",
    TransferStatus.CANCELLED: "Aktarım İptal Edildi",
    TransferStatus.REJECTED: "Aktarım Reddedildi",
}


def format_speed(speed_bps: float) -> str:
    """Format a bytes-per-second rate with the same units as file sizes."""
    return f"{format_size(max(0, int(speed_bps)))}/s"


def format_percentage(percentage: float) -> str:
    """Format a whole, Turkish-style percentage clamped to %0-%100."""
    return f"%{int(min(100.0, max(0.0, percentage)))}"


class MainWindow(tk.Tk):
    """Arrange the device, transfer and status panels without performing I/O."""

    def __init__(self) -> None:
        super().__init__()
        self.title("BİLKOD LAN Transfer")
        self.geometry("1000x650")
        self.minsize(800, 500)
        self.resizable(True, True)
        self._devices: dict[str, DeviceInfo] = {}
        self.selected_device: DeviceInfo | None = None
        self.active_transfer: TransferOffer | None = None
        self._cancel_transfer: Callable[[], None] | None = None
        self.problem_dialog: TransferErrorDialog | None = None

        # A uniform group keeps the 2:3 split fixed while progress texts change width.
        self.columnconfigure(0, weight=2, uniform="panels")
        self.columnconfigure(1, weight=3, uniform="panels")
        self.rowconfigure(0, weight=3)
        self.rowconfigure(1, weight=2)

        self._create_device_panel()
        self._create_transfer_panel()
        self._create_status_panel()

    def _create_device_panel(self) -> None:
        panel = ttk.LabelFrame(self, text="Cihazlar", padding=12)
        panel.grid(row=0, column=0, sticky="nsew", padx=(12, 6), pady=(12, 6))
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(1, weight=1)

        ttk.Button(panel, text="Ağı Tara", command=self.on_scan_clicked).grid(
            row=0, column=0, sticky="w", pady=(0, 12)
        )

        self.device_tree = ttk.Treeview(
            panel, columns=("name", "ip"), show="headings", selectmode="browse"
        )
        self.device_tree.heading("name", text="Cihaz adı")
        self.device_tree.heading("ip", text="IP adresi")
        self.device_tree.column("name", width=160, minwidth=100, stretch=True)
        self.device_tree.column("ip", width=130, minwidth=100, stretch=True)
        self.device_tree.grid(row=1, column=0, sticky="nsew")
        self.device_tree.bind("<<TreeviewSelect>>", self._on_device_selected)

        scrollbar = ttk.Scrollbar(
            panel, orient="vertical", command=self.device_tree.yview
        )
        scrollbar.grid(row=1, column=1, sticky="ns")
        self.device_tree.configure(yscrollcommand=scrollbar.set)

        self.target_label = ttk.Label(panel, text="Hedef: Yok", wraplength=300)
        self.target_label.grid(row=2, column=0, sticky="w", pady=(8, 0))

    def _create_transfer_panel(self) -> None:
        panel = ttk.LabelFrame(self, text="Dosya Seçimi ve Transfer", padding=12)
        panel.grid(row=0, column=1, sticky="nsew", padx=(6, 12), pady=(12, 6))
        panel.columnconfigure(0, weight=1)

        ttk.Button(
            panel, text="Dosya Seç", command=self.on_select_file_clicked
        ).grid(row=0, column=0, sticky="w", pady=(0, 12))
        self.selected_file_label = ttk.Label(panel, text="Seçili dosya: Yok")
        self.selected_file_label.grid(row=1, column=0, sticky="w", pady=(0, 20))

        actions = ttk.Frame(panel)
        actions.grid(row=2, column=0, sticky="w", pady=(0, 20))
        ttk.Button(actions, text="Gönder", command=self.on_send_clicked).grid(
            row=0, column=0, padx=(0, 8)
        )
        self.cancel_button = ttk.Button(
            actions, text="İptal", command=self.on_cancel_clicked
        )
        self.cancel_button.grid(row=0, column=1)
        self.cancel_button.state(["disabled"])

        self.transfer_file_label = ttk.Label(
            panel, text=f"Dosya: {NO_VALUE}", wraplength=420
        )
        self.transfer_file_label.grid(row=3, column=0, sticky="w", pady=(0, 6))
        self.progress_bar = ttk.Progressbar(
            panel, orient="horizontal", mode="determinate", maximum=100, value=0
        )
        self.progress_bar.grid(row=4, column=0, sticky="ew")

        details = ttk.Frame(panel)
        details.grid(row=5, column=0, sticky="ew", pady=(6, 0))
        details.columnconfigure(2, weight=1)
        self.transferred_label = ttk.Label(details, text=NO_VALUE)
        self.transferred_label.grid(row=0, column=0, sticky="w")
        self.speed_label = ttk.Label(details, text=f"Hız: {NO_VALUE}")
        self.speed_label.grid(row=0, column=1, sticky="w", padx=(16, 0))
        self.progress_label = ttk.Label(details, text="%0")
        self.progress_label.grid(row=0, column=2, sticky="e")

    def _create_status_panel(self) -> None:
        panel = ttk.LabelFrame(self, text="Durum ve Log", padding=12)
        panel.grid(
            row=1, column=0, columnspan=2, sticky="nsew", padx=12, pady=(6, 12)
        )
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(1, weight=1)

        self.status_text = tk.StringVar(master=self, value="Bekleniyor")
        status_row = ttk.Frame(panel)
        status_row.grid(row=0, column=0, sticky="w", pady=(0, 8))
        ttk.Label(status_row, text="Durum:").grid(row=0, column=0, padx=(0, 6))
        self.status_label = ttk.Label(status_row, textvariable=self.status_text)
        self.status_label.grid(row=0, column=1, sticky="w")

        self.log_area = tk.Text(panel, height=7, wrap="word", state="disabled")
        self.log_area.grid(row=1, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(
            panel, orient="vertical", command=self.log_area.yview
        )
        scrollbar.grid(row=1, column=1, sticky="ns")
        self.log_area.configure(yscrollcommand=scrollbar.set)

    def _append_log(self, message: str) -> None:
        self.log_area.configure(state="normal")
        try:
            self.log_area.insert("end", f"{datetime.now():%H:%M:%S} | {message}\n")
            self.log_area.see("end")
        finally:
            self.log_area.configure(state="disabled")
        logger.info(message)

    def load_devices(self, devices: list[DeviceInfo]) -> None:
        """Replace the device list with remote peers from the supplied snapshot."""
        self.device_tree.delete(*self.device_tree.get_children())
        self._devices = {device.device_id: device for device in devices if not device.is_self}
        for device in self._devices.values():
            self.device_tree.insert(
                "", "end", iid=device.device_id,
                values=(device.hostname, device.ip_address),
            )
        self._on_device_selected()

    def on_scan_clicked(self) -> None:
        self.load_devices(get_mock_devices())
        self._append_log(f"{len(self._devices)} cihaz bulundu (sahte veri)")

    def _on_device_selected(self, event: tk.Event | None = None) -> None:
        previous_device = self.selected_device
        selection = self.device_tree.selection()
        self.selected_device = self._devices.get(selection[0]) if selection else None
        device = self.selected_device
        target = f"Hedef: {device.hostname} ({device.ip_address})" if device else "Hedef: Yok"
        self.target_label.configure(text=target)
        if self.selected_device != previous_device:
            self._append_log(target)

    def on_incoming_offer(
        self, offer: TransferOffer, sender: DeviceInfo | None = None
    ) -> None:
        """Display an offer and notify the decision stub on the Tk UI thread."""
        dialog = IncomingOfferDialog(self, offer, sender)
        self.wait_window(dialog)
        accepted = dialog.result
        status = "Aktarım Başlatılıyor..." if accepted else "Aktarım Reddedildi"
        self.status_text.set(status)
        self._append_log(status)
        self.on_offer_decision(offer, accepted=accepted)

    def on_offer_decision(self, offer: TransferOffer, accepted: bool) -> None:
        """Log a decision; the network response will be integrated separately."""
        self._append_log(f"Teklif kararı: {offer.transfer_id}, accepted={accepted}")

    def on_select_file_clicked(self) -> None:
        pass

    def on_send_clicked(self) -> None:
        pass

    def begin_transfer(
        self, offer: TransferOffer, on_cancel: Callable[[], None] | None = None
    ) -> None:
        """Show a new transfer at %0; İptal is enabled only with a cancel callback.

        This and the other transfer event handlers must run on the Tk thread.
        """
        self._close_problem_dialog()
        self.active_transfer = offer
        self._cancel_transfer = on_cancel
        self.transfer_file_label.configure(text=f"Dosya: {offer.filename}")
        self._show_progress(0, offer.file_size_bytes, 0.0, NO_VALUE)
        self.cancel_button.state(["!disabled" if on_cancel else "disabled"])
        self.status_text.set("Aktarım Sürüyor...")
        self._append_log(
            f"Aktarım başladı: {offer.filename} ({format_size(offer.file_size_bytes)})"
        )

    def on_transfer_progress(self, progress: TransferProgress) -> None:
        """Show percentage, transferred size and speed of the active transfer."""
        if not self._is_active_transfer(progress.transfer_id):
            return
        self._show_progress(
            progress.transferred_bytes,
            progress.total_bytes,
            progress.percentage,
            format_speed(progress.speed_bps),
        )

    def on_transfer_result(self, result: TransferResult) -> None:
        """Show the final state; unsuccessful results also open a guidance dialog."""
        offer = self.active_transfer
        if offer is None or not self._is_active_transfer(result.transfer_id):
            return
        if result.status not in RESULT_STATUS_TEXT:
            logger.warning("Sonuç olmayan aktarım durumu yok sayıldı: %s", result.status.value)
            return
        self.active_transfer = None
        self._cancel_transfer = None
        self.cancel_button.state(["disabled"])
        self.speed_label.configure(text=f"Hız: {NO_VALUE}")
        status = RESULT_STATUS_TEXT[result.status]

        guide = guide_for_result(result)
        if guide is None:
            total = offer.file_size_bytes
            self._show_progress(total, total, 100.0, NO_VALUE)
            self.status_text.set(status)
            saved_to = f" -> {result.file_path}" if result.file_path else ""
            self._append_log(f"Aktarım tamamlandı: {offer.filename}{saved_to}")
            return

        if result.status is TransferStatus.FAILED:
            status = f"{status}: {guide.title}"
            detail = result.error_message or "ayrıntı yok"
            self._append_log(f"{status} | teknik ayrıntı: {detail}")
        else:
            self._append_log(f"{status}: {offer.filename}")
        self.status_text.set(status)
        self.show_transfer_problem(guide)

    def show_transfer_problem(self, guide: ErrorGuide) -> None:
        """Open the cause-and-solution dialog without blocking the caller."""
        self._close_problem_dialog()
        self.problem_dialog = TransferErrorDialog(self, guide)

    def on_cancel_clicked(self) -> None:
        offer = self.active_transfer
        if offer is None or self._cancel_transfer is None:
            self._append_log("İptal edilecek aktif aktarım yok")
            return
        self.cancel_button.state(["disabled"])
        self.status_text.set("İptal Ediliyor...")
        self._append_log(f"İptal istendi: {offer.filename}")
        self._cancel_transfer()

    def _is_active_transfer(self, transfer_id: str) -> bool:
        active = self.active_transfer
        if active is not None and active.transfer_id == transfer_id:
            return True
        logger.warning("Aktif olmayan aktarımın olayı yok sayıldı: %s", transfer_id)
        return False

    def _show_progress(
        self, transferred_bytes: int, total_bytes: int, percentage: float, speed_text: str
    ) -> None:
        value = min(100.0, max(0.0, percentage))
        self.progress_bar.configure(value=value)
        self.progress_label.configure(text=format_percentage(value))
        self.transferred_label.configure(
            text=f"{format_size(transferred_bytes)} / {format_size(total_bytes)}"
        )
        self.speed_label.configure(text=f"Hız: {speed_text}")

    def _close_problem_dialog(self) -> None:
        dialog = self.problem_dialog
        if dialog is not None and dialog.winfo_exists():
            dialog.destroy()
        self.problem_dialog = None


if __name__ == "__main__":
    from fixtures.fake_transfers import MOCK_OFFER
    from ui.fake_transfer import SCENARIOS, FakeTransfer

    parser = argparse.ArgumentParser(description="BİLKOD LAN Transfer")
    demo = parser.add_mutually_exclusive_group()
    demo.add_argument("--demo-offer", action="store_true", help="Sahte gelen teklifi göster")
    demo.add_argument(
        "--demo-transfer",
        choices=tuple(SCENARIOS),
        help="Sahte aktarım senaryosunu çalıştır; aktarım sürerken İptal kullanılabilir",
    )
    args = parser.parse_args()
    window = MainWindow()
    if args.demo_offer:
        sender = next(
            (device for device in get_mock_devices() if device.device_id == MOCK_OFFER.sender_id),
            None,
        )
        window.after(500, lambda: window.on_incoming_offer(MOCK_OFFER, sender))
    elif args.demo_transfer:
        demo_transfer = FakeTransfer(
            window,
            MOCK_OFFER,
            args.demo_transfer,
            on_progress=window.on_transfer_progress,
            on_result=window.on_transfer_result,
        )

        def start_demo_transfer() -> None:
            window.begin_transfer(MOCK_OFFER, on_cancel=demo_transfer.cancel)
            demo_transfer.start()

        window.after(500, start_demo_transfer)
    window.mainloop()
