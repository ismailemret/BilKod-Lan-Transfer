# W3-K1 Kaniti: Otomatik Cihaz Kesfi ve Zaman Asimi

## Hedef

UDP broadcast ile yerel agdaki BilKod cihazlarini kesfetmek ve cevap yoksa
uygulamayi cokertmeden `NO_DEVICES` veya `FAILED` durumu donmek.


## Degistirilen Dosyalar

- `discovery/discovery.py`
- `docs/evidence/week-3/issue-13/test_discovery.py`
- `docs/evidence/week-3/issue-13/evidence.md`

## Ortam

- Isletim sistemi: Microsoft Windows
- Calisma dizini: Proje deposunun kok dizini
- Python: Standart kutuphane ile calisiyor; yeni bagimlilik eklenmedi
- Gelistirme testrleri: UDP loopback uzerinde yapildi

## Calistirma Adimlari

Depo kokunden:

```powershell
python -m unittest discover -s docs/evidence/week-3/issue-13 -p "test_*.py" -v
```

## Beklenen Manuel Cikti

- Aktif discovery responder acikken bir cihaz kesfedilir ve IP, port ve cihaz adi
  terminal/log ciktisinda gorulur.
- Responder kapali veya yanit gelmediginde kontrollu `NO_DEVICES` sonucu uretilir.
- Gecersiz timeout veya socket hatasinda uygulama cokmeden `FAILED` sonucu
  ve aciklayici hata mesaji uretilir.

## Kabul Senaryolari

1. Bir UDP discovery responder acik iken cihaz `DeviceInfo` olarak kesfedilir.
2. Yanit gelmediginde result durumu `NO_DEVICES` olur.
3. Zaman asimi ve gecerli olmayan timeout degerlerinde kontrollu hata donulur.
4. Gecersiz cevaplar yok sayilir ve gecersiz timeout degeri `FAILED` doner.

## Gercek Test Ciktisi

```text
test_discover_devices_never_raises_on_timeout ... ok
test_invalid_timeout_returns_failed_status ... ok
test_listener_discovers_device ... ok
test_no_devices_returns_no_devices_status ... ok

Ran 4 tests in 1.008s

OK
```

## Sinir Kontrolu

- Yalnizca izin verilen `discovery/**` ve `docs/evidence/week-3/issue-13/**`
  alanlarinda degisiklik yapildi.
- `transfer/`, `storage/`, `ui/`, `core/`, `contracts/`, `app.py` dosyalari degistirilmedi.
- `network/**` dosyalarinda bu gorev icin degisiklik yapilmadi.
- Yeni paket eklenmedi.
- Yeniden baglanma veya dosya parcalama mantigi eklenmedi.

## Kisisel Not

UDP responder ve keşfedici birlikte loopback üzerinde test edildi. Cihaz listesi
sahte veri yerine responder yanıtından üretiliyor. Yanıt gelmeyen ve timeout
senaryoları boş liste veya anlamlı discovery durumu ile kontrol ediliyor.
