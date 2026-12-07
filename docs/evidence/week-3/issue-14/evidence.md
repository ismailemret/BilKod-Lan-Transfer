# Issue #14 Evidence

## Test Bilgileri

- **Ortam:** Windows 11 Home Single Language (10.0.26100), Python 3.13.5
- **Kısa Adımlar:** Depo kökünden PowerShell'de
  `python -m unittest discover -s docs/evidence/week-3/issue-14 -p "test_*.py" -v`
  komutunu çalıştır.
- **Kişisel Not:** Hash kontrolü tamamlanmadan dosyayı nihai adıyla bırakmamak,
  kötü dosyayı geçici olarak tutup doğrulamayı geçmezse silmek güvenli ve
  anlaşılır bir yaklaşım oldu.

## Uygulama Özeti

- Gelen dosya adı mutlak yol, `../` geçişi, dizin ayırıcıları, kontrol
  karakterleri ve Windows'a ait geçersiz karakterlere karşı reddedilir.
- İndirme tamamlandığında `.part` dosyasının SHA-256 özeti beklenen değerle
  karşılaştırılır. Eşleşirse dosya atomik olarak nihai adına taşınır.
- Hash uyuşmazlığında `.part` dosyası silinir ve `HashMismatchError`
  beklenen/gerçek hash değerleriyle birlikte döndürülür.
- Iptal isteğinde taşıma iterator'u kapatılır, geçici dosya temizlenir.
- Açık veya zaten var olan `.part` dosyası iptal ve güvenli olmayan dosya adı
  senaryolarında diskten kaldırılır.

## Doğrulama Senaryoları

Çalıştırılan test kodu `test_integrity_cleanup.py` dosyasındadır:

1. Geçerli SHA-256 ile `.part` dosyasını nihai dosya adına taşımayı doğrular.
2. Bozuk içeriğin beklenen hash ile uyuşmadığını ve `.part` dosyasının
   silindiğini doğrular.
3. Iptal callback'i tetiklendiğinde `.part` ve `.tmp` dosyalarının kalmadığını
   doğrular.
4. Açıkça çağrılan iptal temizliği işlevinin mevcut `.part` dosyasını
   kaldırdığını doğrular.
5. `../evil.exe`, mutlak yol ve Windows yol ayırıcılarını reddeder.
6. Güvensiz dosya adıyla birlikte var olan `.part` dosyasının da silindiğini
   doğrular.

## Gerçek Çalıştırma Çıktısı

```text
test_cancel_callback_removes_partial_file ... ok
test_explicit_cancel_removes_existing_part_file ... ok
test_hash_mismatch_removes_partial_file ... ok
test_matching_hash_promotes_part_to_final_file ... ok
test_untrusted_filename_is_rejected ... ok
test_untrusted_filename_removes_existing_partial_file ... ok

Ran 6 tests in 0.082s

OK
```
