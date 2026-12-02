# Issue #16 — [W3-K3] Aktarım ilerleme göstergesi ve çözüm önerili hata ekranları

- Dal: `k3/week-3-progress-and-errors` (`k3/week-2-ui-approval-flow` üzerine açıldı)
- PR hedefi: `week/3`
- Ortam: Windows 11 Home 10.0.26200, Python 3.13.15, Tk 8.6, ekran ölçeği %125
- Veri: `fixtures.fake_transfers.MOCK_OFFER` (`sample_bilkod.pdf`, 4.00 MB) ve `ui/fake_transfer.py` içindeki sahte ilerleme ve hata olayları. Gerçek soket veya disk işlemi yoktur.
- Kanıt klasörü: Issue'daki izinli dosyalar listesinde `docs/evidence/week-3/issue-15/**` yazıyor. 15, K2'nin issue numarası olduğu için iki kanıt çakışmasın diye W2'deki düzene uyularak `issue-16` kullanıldı.

## Yapılanlar

- **İlerleme paneli** (`ui/main_window.py`): dosya adı, ilerleme çubuğu, `%0`–`%100` yüzde, aktarılan/toplam boyut ve anlık hız (`KB/s` / `MB/s`).
- **Olay işleyicileri**: `begin_transfer(offer, on_cancel)`, `on_transfer_progress(TransferProgress)`, `on_transfer_result(TransferResult)`. Başka bir aktarıma ait olan veya sonuçtan sonra gelen olaylar yok sayılır.
- **Hata ve iptal penceresi** (`ui/error_dialog.py`, metinler `ui/error_messages.py`): "Ne oldu?" ve "Ne yapabilirsiniz?" bölümleri vardır. Bağlantı kopması, zaman aşımı, SHA-256 uyuşmazlığı, disk yazma hatası, geçersiz dosya adı ve bilinmeyen hata için ayrı metinler; iptal ve ret için bilgi penceresi. Ham teknik mesaj pencerede gösterilmez, yalnızca Durum ve Log alanına yazılır.
- **İptal**: Buton yalnızca iptal edilebilir bir aktarım sürerken açıktır. Basıldığında durum "İptal Ediliyor..." olur; aktarım katmanından `CANCELLED` sonucu gelince bilgi penceresi açılır.
- **Sahte aktarım** (`ui/fake_transfer.py`): Tk zamanlayıcısıyla 200 ms'de bir değişken hızlı `TransferProgress` üretir. Senaryolar: `success`, `connection_lost` (%45), `timeout` (%20), `hash_mismatch` (%100'den sonra), `disk_error` (%70).
- **Yerleşim düzeltmesi**: Hız metninin uzunluğu değiştikçe paneller sağa sola kayıyordu; sütunlar `uniform` ile 2:3 oranında sabitlendi.
- **Entegrasyon notu**: `docs/ui/aktarim-ilerleme-ve-hatalar.md`.

## Çalıştırma adımları

Repo kökünde:

```powershell
python --version
python -m ui.main_window --demo-transfer success
python -m ui.main_window --demo-transfer connection_lost
python -m ui.main_window --demo-transfer timeout
python -m ui.main_window --demo-transfer hash_mismatch
python -m ui.main_window --demo-transfer disk_error
```

```text
Python 3.13.15
```

- Aktarım, pencere açıldıktan yaklaşık 500 ms sonra başlar; `success` yaklaşık 5 saniye sürer.
- **Kullanıcı iptali:** `success` senaryosu sürerken **İptal** butonuna basın.
- Pencerede odak **Tamam** butonundadır. Pencere Tamam, Enter, Escape veya X düğmesiyle kapanır.
- W2 demosu değişmedi: `python -m ui.main_window --demo-offer`. İki demo bayrağı birlikte verilemez.

## Senaryo sonuçları

| Senaryo | Gözlenen | Durum satırı |
|---|---|---|
| Normal tamamlanma | Çubuk ve yüzde adım adım %100'e çıkar; hız 419.92 KB/s ile 1.29 MB/s arasında değişir | Aktarım Tamamlandı |
| Kullanıcı iptali | Çubuk durduğu yerde kalır, turuncu bilgi penceresi açılır | Aktarım İptal Edildi |
| Bağlantı kopması | %45'te durur, kırmızı hata penceresi açılır | Aktarım Başarısız: Bağlantı Koptu |
| Zaman aşımı | %20'de durur | Aktarım Başarısız: Karşı Cihaz Yanıt Vermiyor |
| SHA-256 uyuşmazlığı | %100'e ulaştıktan sonra doğrulama hatası verir | Aktarım Başarısız: Dosya Doğrulanamadı |
| Disk yazma hatası | %70'te durur | Aktarım Başarısız: Dosya Kaydedilemedi |

Beş `--demo-transfer` komutu gerçek giriş noktasından çalıştırıldı ve her biri tablodaki durum satırına ulaştı.

## Otomatik testler

```powershell
$env:PYTHONIOENCODING='utf-8'
python -B -m unittest discover -s docs/evidence/week-3/issue-16 -p test_ui_progress_errors.py -v
```

Gerçek çalıştırmanın sonuç özeti (uygulamanın log satırları çıkarılmıştır):

```text
test_error_scenarios_open_matching_guides ... ok
test_success_updates_step_by_step_until_completed ... ok
test_user_cancel_mid_transfer ... ok
test_cancel_notice_uses_information_title ... ok
test_dialog_shows_cause_and_suggestions_as_modal ... ok
test_initial_focus_is_ok_button ... ok
test_ok_enter_escape_and_window_close_dismiss ... ok
test_result_handler_does_not_block_and_next_transfer_closes_dialog ... ok
test_codes_match_case_insensitively ... ok
test_guides_are_plain_turkish_without_technical_codes ... ok
test_missing_or_unknown_messages_fall_back_to_generic_guide ... ok
test_raw_technical_messages_are_translated ... ok
test_result_status_selects_guide ... ok
test_cancel_reports_cancelled_and_stops_timer ... ok
test_failure_scenarios_stop_at_their_point_with_technical_message ... ok
test_rejects_unknown_scenario_and_invalid_interval ... ok
test_success_reports_increasing_progress_then_completed ... ok
test_timer_drives_transfer_to_completion ... ok
test_percentage_is_whole_and_clamped ... ok
test_speed_uses_binary_units_per_second ... ok
test_begin_transfer_shows_file_and_enables_cancel ... ok
test_cancel_button_requests_cancel_then_shows_notice ... ok
test_cancel_stays_disabled_without_cancel_callback ... ok
test_cancel_without_active_transfer_only_logs ... ok
test_completed_result_fills_bar_without_dialog ... ok
test_events_after_final_result_are_ignored ... ok
test_failed_result_shows_guide_and_logs_technical_detail ... ok
test_fixture_progress_updates_bar_percentage_size_and_speed ... ok
test_initial_panel_is_idle ... ok
test_non_final_status_is_ignored ... ok
test_panel_split_stays_fixed_while_progress_text_changes ... ok
test_progress_of_another_transfer_is_ignored ... ok
test_rejected_result_shows_notice ... ok
test_ui_code_has_no_socket_file_io_or_print ... ok

----------------------------------------------------------------------
Ran 34 tests in 2.726s

OK
```

W2 testleri (`docs/evidence/week-2/issue-12/test_ui_approval.py`) bu dalda yeniden çalıştırıldı: `Ran 19 tests`, `OK`.

## Kapsam kontrolü

```powershell
git diff --stat k3/week-2-ui-approval-flow
git diff --check k3/week-2-ui-approval-flow
git diff --name-only k3/week-2-ui-approval-flow -- network/ discovery/ transfer/ storage/ core/ contracts/ fixtures/ app.py
```

Değişiklikler yalnızca `ui/`, `docs/ui/` ve `docs/evidence/week-3/issue-16/` altındadır; son komutun çıktısı boştur. Yeni paket, socket import'u, gerçek dosya işlemi veya `print()` eklenmedi. Geçmiş listesi ve ayarlar paneli (4. hafta) eklenmedi.

## Ekran görüntüleri

Görüntüler, demo senaryolarıyla aynı `FakeTransfer` ve `MainWindow` akışı çalışırken uygulama penceresinden otomatik olarak yakalandı.

### Aktarım sürüyor (dosya adı, %47, 1.91 MB / 4.00 MB, 703.12 KB/s)
![](01-aktarim-suruyor.png)

### Aktarım tamamlandı
![](02-aktarim-tamamlandi.png)

### Kullanıcı iptali
![](03-kullanici-iptali.png)

### Hata: Bağlantı koptu
![](04-hata-baglanti-koptu.png)

### Hata: SHA-256 uyuşmazlığı
![](05-hata-sha256-uyusmazligi.png)

### Hata: Disk yazma
![](06-hata-disk-yazma.png)

## Kişisel not

- Aktarım katmanının (K1/K2) hangi hata kodlarını göndereceği henüz kesin değil. Bu yüzden arayüz hem sabit kodları (`HASH_MISMATCH` gibi) hem de ham Python hata mesajlarını tanıyor, tanımadığı her durumda genel bir pencere açıyor. Kodlar ortak bir listede sabitlenirse entegrasyon kolaylaşır.
- `TransferProgress.speed_bps` alanını saniyede bayt olarak yorumladım (fixture'daki `524288.0` = 512 KB/s). Başka bir birim kastedildiyse yalnızca `format_speed` değişmeli.
- Ekran görüntülerinde hız metni değiştikçe panellerin kaydığını fark ettim. 2:3 oranını sabitleyip bunun için bir test ekledim.
