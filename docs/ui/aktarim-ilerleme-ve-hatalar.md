# Aktarım İlerlemesi ve Hata Ekranları

K3 / Hafta 3 (#16). Arayüzün aktarım olaylarını nasıl gösterdiği ve entegrasyonda
`ui.main_window.MainWindow` için hangi çağrıların yapılacağı.

## Arayüz çağrıları

| Çağrı | Ne zaman | Arayüzde |
|---|---|---|
| `begin_transfer(offer, on_cancel=None)` | Aktarım başlarken | Dosya adı, `%0`, `0 B / toplam`. `on_cancel` verilirse **İptal** açılır. |
| `on_transfer_progress(progress)` | Her `TransferProgress` olayında | İlerleme çubuğu, `%0`–`%100` arası tam sayı yüzde, aktarılan/toplam boyut, hız |
| `on_transfer_result(result)` | Aktarım bittiğinde | Durum satırı ve log. `FAILED`, `CANCELLED` ve `REJECTED` için çözüm önerili pencere açılır. |

- **İptal** butonu yalnızca `on_cancel` geri çağrısını çalıştırır. İptal tamamlanınca aktarım
  katmanı `TransferStatus.CANCELLED` sonucunu göndermelidir; bilgi penceresi bu sonuçla açılır.
- Aktif aktarımın `transfer_id` değerine ait olmayan ya da sonuçtan sonra gelen olaylar yok
  sayılır ve log'a `WARNING` olarak düşer.
- Bu metotlar Tk ana iş parçacığında çağrılmalıdır. Ağ veya aktarım iş parçacığından gelen
  olaylar bir `queue.Queue` ile taşınıp `window.after(...)` döngüsünde işlenmelidir.
- `TransferProgress.speed_bps` saniyede **bayt** olarak yorumlanır
  (`fixtures/fake_transfers.py` içindeki `524288.0` değeri `512.00 KB/s` olarak görünür).

## `error_message` eşleştirmesi

`FAILED` sonucunda `error_message` aşağıdaki kodlardan biri olabilir. Ham teknik mesaj
gelirse anahtar kelimelerle eşleştirilir. Teknik metin pencerede gösterilmez, yalnızca
Durum ve Log alanına yazılır.

| Kod | Eşleşen ham mesaj örnekleri | Pencere başlığı |
|---|---|---|
| `CONNECTION_LOST` | `[WinError 10054] ... connection ...`, `Broken pipe` | Bağlantı Koptu |
| `TIMEOUT` | `timed out`, `[WinError 10060]` | Karşı Cihaz Yanıt Vermiyor |
| `HASH_MISMATCH` | `SHA-256 mismatch ...`, `checksum` | Dosya Doğrulanamadı |
| `DISK_WRITE_ERROR` | `[Errno 28] No space left on device`, `Permission denied` | Dosya Kaydedilemedi |
| `INVALID_FILENAME` | `Invalid destination filename ...` | Geçersiz Dosya Adı |
| Diğer veya boş | — | Aktarım Tamamlanamadı |

Pencere metinleri ve öneriler `ui/error_messages.py` içindedir.

## Demo

Gerçek ağ veya disk işlemi yapmadan, `ui/fake_transfer.py` simülatörüyle:

```powershell
python -m ui.main_window --demo-transfer success
python -m ui.main_window --demo-transfer connection_lost   # timeout, hash_mismatch, disk_error
```

`success` çalışırken **İptal** butonuna basmak kullanıcı iptalini gösterir.
