"""Issue #16: progress indicator and Turkish error dialog tests (fake events only)."""

import ast
from pathlib import Path
import time
import tkinter as tk
import unittest
from unittest.mock import patch

from contracts.models import TransferOffer, TransferProgress, TransferResult, TransferStatus
from fixtures.fake_transfers import MOCK_OFFER, get_mock_progress
from ui.error_dialog import TransferErrorDialog
from ui.error_messages import (
    CANCELLED,
    CONNECTION_LOST,
    DISK_WRITE_ERROR,
    ERROR_GUIDES,
    HASH_MISMATCH,
    INVALID_FILENAME,
    REJECTED,
    TIMEOUT,
    UNKNOWN_ERROR,
    classify_error,
    guide_for_result,
)
from ui.fake_transfer import SCENARIOS, FakeTransfer
from ui.main_window import MainWindow, format_percentage, format_speed


REPO_ROOT = Path(__file__).resolve().parents[4]
SCENARIO_GUIDES = {
    "connection_lost": CONNECTION_LOST,
    "timeout": TIMEOUT,
    "hash_mismatch": HASH_MISMATCH,
    "disk_error": DISK_WRITE_ERROR,
}


def make_result(status, error_message=None, transfer_id=MOCK_OFFER.transfer_id):
    return TransferResult(transfer_id, status, error_message=error_message)


class FormattingTests(unittest.TestCase):
    def test_speed_uses_binary_units_per_second(self):
        cases = (
            (0, "0 B/s"),
            (-5, "0 B/s"),
            (512, "512 B/s"),
            (1536.9, "1.50 KB/s"),
            (524288.0, "512.00 KB/s"),
            (1_572_864, "1.50 MB/s"),
        )
        for speed, expected in cases:
            with self.subTest(speed=speed):
                self.assertEqual(format_speed(speed), expected)

    def test_percentage_is_whole_and_clamped(self):
        cases = ((-3, "%0"), (0, "%0"), (31.99, "%31"), (99.99, "%99"), (100, "%100"), (140, "%100"))
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(format_percentage(value), expected)


class ErrorMessageTests(unittest.TestCase):
    def test_codes_match_case_insensitively(self):
        for code, guide in ERROR_GUIDES.items():
            with self.subTest(code=code):
                self.assertIs(classify_error(code), guide)
                self.assertIs(classify_error(f"  {code.lower()} "), guide)

    def test_raw_technical_messages_are_translated(self):
        cases = (
            (
                "ConnectionResetError: [WinError 10054] An existing connection "
                "was forcibly closed by the remote host",
                CONNECTION_LOST,
            ),
            ("[Errno 32] Broken pipe", CONNECTION_LOST),
            ("TimeoutError: timed out", TIMEOUT),
            ("[WinError 10060] connection attempt failed", TIMEOUT),
            ("SHA-256 mismatch: received file does not match the offer", HASH_MISMATCH),
            ("OSError: [Errno 28] No space left on device", DISK_WRITE_ERROR),
            ("[Errno 13] Permission denied: 'downloads/a.pdf'", DISK_WRITE_ERROR),
            ("Invalid destination filename: '../a.pdf'", INVALID_FILENAME),
            ("Destination escapes its directory: 'a'", INVALID_FILENAME),
        )
        for message, guide in cases:
            with self.subTest(message=message):
                self.assertIs(classify_error(message), guide)

    def test_missing_or_unknown_messages_fall_back_to_generic_guide(self):
        for message in (None, "", "   ", "KeyError: 'x'"):
            with self.subTest(message=message):
                self.assertIs(classify_error(message), UNKNOWN_ERROR)

    def test_result_status_selects_guide(self):
        self.assertIsNone(guide_for_result(make_result(TransferStatus.COMPLETED)))
        self.assertIs(guide_for_result(make_result(TransferStatus.CANCELLED)), CANCELLED)
        self.assertIs(guide_for_result(make_result(TransferStatus.REJECTED)), REJECTED)
        self.assertIs(
            guide_for_result(make_result(TransferStatus.FAILED, "HASH_MISMATCH")), HASH_MISMATCH
        )
        self.assertIs(guide_for_result(make_result(TransferStatus.FAILED)), UNKNOWN_ERROR)

    def test_guides_are_plain_turkish_without_technical_codes(self):
        for guide in (*ERROR_GUIDES.values(), CANCELLED, REJECTED):
            with self.subTest(code=guide.code):
                self.assertTrue(guide.title and guide.reason)
                self.assertGreaterEqual(len(guide.suggestions), 2)
                self.assertIn(guide.severity, ("error", "warning"))
                visible = " ".join((guide.title, guide.reason, *guide.suggestions))
                for technical in (guide.code, "Error", "Errno", "WinError"):
                    self.assertNotIn(technical, visible)


class TkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            probe = tk.Tk()
        except tk.TclError as error:
            raise unittest.SkipTest(f"Tk ekranı kullanılamıyor: {error}") from error
        probe.withdraw()
        probe.destroy()

    def setUp(self):
        self.window = MainWindow()
        self.window.withdraw()
        self.addCleanup(self.window.destroy)

    def show_window(self):
        self.window.deiconify()
        self.window.update()
        self.window.focus_force()

    def pump_until(self, condition, timeout=5.0):
        deadline = time.monotonic() + timeout
        while not condition():
            if time.monotonic() > deadline:
                self.fail("Tk olayı zamanında gerçekleşmedi")
            self.window.update()
            time.sleep(0.001)

    def log_text(self):
        return self.window.log_area.get("1.0", "end-1c")


class FakeTransferTests(TkTests):
    def make(self, scenario, offer=MOCK_OFFER, **kwargs):
        events = []
        transfer = FakeTransfer(
            self.window,
            offer,
            scenario,
            on_progress=events.append,
            on_result=events.append,
            **kwargs,
        )
        # Runs before the window is destroyed, so no timer outlives the test.
        self.addCleanup(transfer.cancel)
        return transfer, events

    def finish(self, transfer):
        for _ in range(500):
            if transfer.finished:
                return
            transfer.step()
        self.fail("Sahte aktarım bitmedi")

    def test_success_reports_increasing_progress_then_completed(self):
        transfer, events = self.make("success")
        self.finish(transfer)
        progress = [event for event in events if isinstance(event, TransferProgress)]
        self.assertEqual(events[-1], make_result(TransferStatus.COMPLETED))
        self.assertGreater(len(progress), 5)
        sizes = [event.transferred_bytes for event in progress]
        self.assertEqual(sizes, sorted(sizes))
        self.assertEqual(sizes[-1], MOCK_OFFER.file_size_bytes)
        self.assertEqual(progress[-1].percentage, 100.0)
        self.assertTrue(all(event.transfer_id == MOCK_OFFER.transfer_id for event in progress))
        self.assertGreater(len({event.speed_bps for event in progress}), 1)

    def test_failure_scenarios_stop_at_their_point_with_technical_message(self):
        for name in SCENARIO_GUIDES:
            with self.subTest(scenario=name):
                scenario = SCENARIOS[name]
                transfer, events = self.make(name)
                self.finish(transfer)
                self.assertEqual(
                    events[-1], make_result(TransferStatus.FAILED, scenario.error_message)
                )
                self.assertAlmostEqual(
                    events[-2].percentage, scenario.fail_at_percent, delta=0.01
                )
                self.assertIs(classify_error(scenario.error_message), SCENARIO_GUIDES[name])

    def test_timer_drives_transfer_to_completion(self):
        # Bytes per tick are speed x interval, so a short interval needs a small file.
        small = TransferOffer("tx-kucuk", "dev-01", "kucuk.txt", 4_000, "0" * 64)
        transfer, events = self.make("success", offer=small, interval_ms=1)
        transfer.start()
        self.pump_until(lambda: transfer.finished)
        self.assertEqual(events[-1].status, TransferStatus.COMPLETED)

    def test_cancel_reports_cancelled_and_stops_timer(self):
        transfer, events = self.make("success", interval_ms=5)
        transfer.start()
        self.pump_until(lambda: len(events) >= 2)
        transfer.cancel()
        count = len(events)
        self.assertEqual(events[-1], make_result(TransferStatus.CANCELLED))
        end = time.monotonic() + 0.1
        while time.monotonic() < end:
            self.window.update()
        transfer.cancel()
        self.assertEqual(len(events), count)

    def test_rejects_unknown_scenario_and_invalid_interval(self):
        with self.assertRaises(ValueError):
            self.make("yok-boyle-senaryo")
        with self.assertRaises(ValueError):
            self.make("success", interval_ms=0)


class MainWindowTransferTests(TkTests):
    def test_initial_panel_is_idle(self):
        window = self.window
        self.assertEqual(window.transfer_file_label.cget("text"), "Dosya: -")
        self.assertEqual(float(window.progress_bar["value"]), 0.0)
        self.assertEqual(window.progress_label.cget("text"), "%0")
        self.assertEqual(window.speed_label.cget("text"), "Hız: -")
        self.assertTrue(window.cancel_button.instate(["disabled"]))

    def test_begin_transfer_shows_file_and_enables_cancel(self):
        self.window.begin_transfer(MOCK_OFFER, on_cancel=lambda: None)
        window = self.window
        self.assertEqual(window.transfer_file_label.cget("text"), "Dosya: sample_bilkod.pdf")
        self.assertEqual(window.transferred_label.cget("text"), "0 B / 4.00 MB")
        self.assertEqual(window.progress_label.cget("text"), "%0")
        self.assertEqual(window.status_text.get(), "Aktarım Sürüyor...")
        self.assertTrue(window.cancel_button.instate(["!disabled"]))
        self.assertIn("Aktarım başladı: sample_bilkod.pdf (4.00 MB)", self.log_text())

    def test_cancel_stays_disabled_without_cancel_callback(self):
        self.window.begin_transfer(MOCK_OFFER)
        self.assertTrue(self.window.cancel_button.instate(["disabled"]))

    def test_fixture_progress_updates_bar_percentage_size_and_speed(self):
        self.window.begin_transfer(MOCK_OFFER)
        self.window.on_transfer_progress(get_mock_progress(1_048_576))
        window = self.window
        self.assertAlmostEqual(float(window.progress_bar["value"]), 25.0)
        self.assertEqual(window.progress_label.cget("text"), "%25")
        self.assertEqual(window.transferred_label.cget("text"), "1.00 MB / 4.00 MB")
        self.assertEqual(window.speed_label.cget("text"), "Hız: 512.00 KB/s")

    def test_progress_of_another_transfer_is_ignored(self):
        self.window.begin_transfer(MOCK_OFFER)
        with self.assertLogs("ui.main_window", level="WARNING"):
            self.window.on_transfer_progress(TransferProgress("tx-baska", 5, 10, 1.0, 50.0))
        self.assertEqual(self.window.progress_label.cget("text"), "%0")

    def test_completed_result_fills_bar_without_dialog(self):
        self.window.begin_transfer(MOCK_OFFER, on_cancel=lambda: None)
        self.window.on_transfer_progress(get_mock_progress(2_097_152))
        completed = TransferResult(
            MOCK_OFFER.transfer_id, TransferStatus.COMPLETED, file_path="indirilenler/a.pdf"
        )
        with patch.object(self.window, "show_transfer_problem") as show:
            self.window.on_transfer_result(completed)
        show.assert_not_called()
        window = self.window
        self.assertEqual(float(window.progress_bar["value"]), 100.0)
        self.assertEqual(window.progress_label.cget("text"), "%100")
        self.assertEqual(window.transferred_label.cget("text"), "4.00 MB / 4.00 MB")
        self.assertEqual(window.speed_label.cget("text"), "Hız: -")
        self.assertEqual(window.status_text.get(), "Aktarım Tamamlandı")
        self.assertTrue(window.cancel_button.instate(["disabled"]))
        self.assertIsNone(window.active_transfer)
        self.assertIn("Aktarım tamamlandı: sample_bilkod.pdf -> indirilenler/a.pdf", self.log_text())

    def test_failed_result_shows_guide_and_logs_technical_detail(self):
        message = "OSError: [Errno 28] No space left on device"
        self.window.begin_transfer(MOCK_OFFER, on_cancel=lambda: None)
        self.window.on_transfer_progress(get_mock_progress(2_097_152))
        with patch("ui.main_window.TransferErrorDialog") as dialog_type:
            self.window.on_transfer_result(make_result(TransferStatus.FAILED, message))
        dialog_type.assert_called_once_with(self.window, DISK_WRITE_ERROR)
        self.assertEqual(self.window.status_text.get(), "Aktarım Başarısız: Dosya Kaydedilemedi")
        self.assertEqual(self.window.progress_label.cget("text"), "%50")
        self.assertEqual(self.window.speed_label.cget("text"), "Hız: -")
        self.assertIn(message, self.log_text())
        self.assertTrue(self.window.cancel_button.instate(["disabled"]))

    def test_cancel_button_requests_cancel_then_shows_notice(self):
        requests = []

        def cancel():
            requests.append(MOCK_OFFER.transfer_id)
            self.window.on_transfer_result(make_result(TransferStatus.CANCELLED))

        self.window.begin_transfer(MOCK_OFFER, on_cancel=cancel)
        with patch("ui.main_window.TransferErrorDialog") as dialog_type:
            self.window.cancel_button.invoke()
        self.assertEqual(requests, [MOCK_OFFER.transfer_id])
        dialog_type.assert_called_once_with(self.window, CANCELLED)
        self.assertEqual(self.window.status_text.get(), "Aktarım İptal Edildi")
        log = self.log_text()
        self.assertLess(
            log.index("İptal istendi: sample_bilkod.pdf"),
            log.index("Aktarım İptal Edildi: sample_bilkod.pdf"),
        )

    def test_rejected_result_shows_notice(self):
        self.window.begin_transfer(MOCK_OFFER)
        with patch("ui.main_window.TransferErrorDialog") as dialog_type:
            self.window.on_transfer_result(make_result(TransferStatus.REJECTED))
        dialog_type.assert_called_once_with(self.window, REJECTED)
        self.assertEqual(self.window.status_text.get(), "Aktarım Reddedildi")

    def test_events_after_final_result_are_ignored(self):
        self.window.begin_transfer(MOCK_OFFER)
        with patch("ui.main_window.TransferErrorDialog") as dialog_type:
            self.window.on_transfer_result(make_result(TransferStatus.CANCELLED))
            with self.assertLogs("ui.main_window", level="WARNING"):
                self.window.on_transfer_progress(get_mock_progress(4_194_304))
                self.window.on_transfer_result(make_result(TransferStatus.COMPLETED))
        self.assertEqual(dialog_type.call_count, 1)
        self.assertEqual(self.window.status_text.get(), "Aktarım İptal Edildi")
        self.assertEqual(self.window.progress_label.cget("text"), "%0")

    def test_non_final_status_is_ignored(self):
        self.window.begin_transfer(MOCK_OFFER)
        with self.assertLogs("ui.main_window", level="WARNING"):
            self.window.on_transfer_result(make_result(TransferStatus.TRANSFERRING))
        self.assertEqual(self.window.active_transfer, MOCK_OFFER)

    def test_cancel_without_active_transfer_only_logs(self):
        self.window.on_cancel_clicked()
        self.assertIn("İptal edilecek aktif aktarım yok", self.log_text())

    def test_panel_split_stays_fixed_while_progress_text_changes(self):
        self.show_window()
        before = self.window.grid_bbox(0, 0)
        self.window.begin_transfer(MOCK_OFFER)
        self.window.on_transfer_progress(
            TransferProgress(MOCK_OFFER.transfer_id, 1, MOCK_OFFER.file_size_bytes, 1_350_000.0, 0.0)
        )
        self.window.update()
        self.assertEqual(self.window.grid_bbox(0, 0), before)


class ErrorDialogTests(TkTests):
    def create_dialog(self, guide=HASH_MISMATCH):
        self.show_window()
        dialog = TransferErrorDialog(self.window, guide)
        self.addCleanup(lambda: dialog.destroy() if dialog.winfo_exists() else None)
        return dialog

    @staticmethod
    def label_texts(widget):
        texts = []
        for child in widget.winfo_children():
            if child.winfo_class() == "TLabel":
                texts.append(child.cget("text"))
            texts.extend(ErrorDialogTests.label_texts(child))
        return texts

    def test_dialog_shows_cause_and_suggestions_as_modal(self):
        dialog = self.create_dialog(HASH_MISMATCH)
        texts = self.label_texts(dialog)
        expected = (
            HASH_MISMATCH.title,
            "Ne oldu?",
            HASH_MISMATCH.reason,
            "Ne yapabilirsiniz?",
            *HASH_MISMATCH.suggestions,
        )
        for text in expected:
            self.assertIn(text, texts)
        self.assertEqual(dialog.title(), "Aktarım Hatası")
        self.assertEqual(str(dialog.transient()), str(self.window))
        self.assertEqual(dialog.grab_current(), dialog)
        self.assertEqual(dialog.resizable(), (0, 0))

    def test_cancel_notice_uses_information_title(self):
        self.assertEqual(self.create_dialog(CANCELLED).title(), "Aktarım Bilgisi")

    def test_initial_focus_is_ok_button(self):
        dialog = self.create_dialog()
        dialog.update()
        self.assertEqual(dialog.focus_get(), dialog.ok_button)

    def test_ok_enter_escape_and_window_close_dismiss(self):
        for action in ("Tamam", "<Return>", "<Escape>", "WM_DELETE_WINDOW"):
            with self.subTest(action=action):
                dialog = self.create_dialog()
                dialog.update()
                if action == "Tamam":
                    dialog.ok_button.invoke()
                elif action == "WM_DELETE_WINDOW":
                    dialog.tk.call(dialog.protocol("WM_DELETE_WINDOW"))
                else:
                    dialog.ok_button.focus_force()
                    dialog.update()
                    dialog.ok_button.event_generate(action)
                self.assertFalse(dialog.winfo_exists())

    def test_result_handler_does_not_block_and_next_transfer_closes_dialog(self):
        self.show_window()
        self.window.begin_transfer(MOCK_OFFER)
        self.window.on_transfer_result(make_result(TransferStatus.FAILED, "TIMEOUT"))
        dialog = self.window.problem_dialog
        self.assertTrue(dialog.winfo_exists())
        self.assertIs(dialog.guide, TIMEOUT)
        self.window.begin_transfer(MOCK_OFFER)
        self.assertFalse(dialog.winfo_exists())
        self.assertIsNone(self.window.problem_dialog)


class DemoFlowTests(TkTests):
    def start(self, scenario):
        transfer = FakeTransfer(
            self.window,
            MOCK_OFFER,
            scenario,
            on_progress=self.window.on_transfer_progress,
            on_result=self.window.on_transfer_result,
        )
        self.window.begin_transfer(MOCK_OFFER, on_cancel=transfer.cancel)
        self.addCleanup(transfer.cancel)
        return transfer

    def test_success_updates_step_by_step_until_completed(self):
        transfer = self.start("success")
        shown = []
        while not transfer.finished:
            transfer.step()
            shown.append(self.window.progress_label.cget("text"))
        self.assertGreater(len(set(shown)), 5)
        self.assertEqual(shown[-1], "%100")
        self.assertEqual(self.window.status_text.get(), "Aktarım Tamamlandı")

    def test_user_cancel_mid_transfer(self):
        transfer = self.start("success")
        for _ in range(5):
            transfer.step()
        with patch("ui.main_window.TransferErrorDialog") as dialog_type:
            self.window.cancel_button.invoke()
        self.assertTrue(transfer.finished)
        dialog_type.assert_called_once_with(self.window, CANCELLED)
        self.assertEqual(self.window.status_text.get(), "Aktarım İptal Edildi")

    def test_error_scenarios_open_matching_guides(self):
        for scenario, guide in SCENARIO_GUIDES.items():
            with self.subTest(scenario=scenario):
                transfer = self.start(scenario)
                with patch("ui.main_window.TransferErrorDialog") as dialog_type:
                    while not transfer.finished:
                        transfer.step()
                dialog_type.assert_called_once_with(self.window, guide)
                self.assertEqual(
                    self.window.status_text.get(), f"Aktarım Başarısız: {guide.title}"
                )


class ScopeTests(unittest.TestCase):
    def test_ui_code_has_no_socket_file_io_or_print(self):
        for path in sorted((REPO_ROOT / "ui").glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                with self.subTest(file=path.name, line=getattr(node, "lineno", 0)):
                    if isinstance(node, ast.Import):
                        self.assertNotIn("socket", [alias.name for alias in node.names])
                    if isinstance(node, ast.ImportFrom):
                        self.assertNotEqual(node.module, "socket")
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                        self.assertNotIn(node.func.id, ("print", "open"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
