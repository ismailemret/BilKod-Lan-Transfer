"""Turkish, solution-oriented explanations for unsuccessful transfers.

The transfer layer may report ``TransferResult.error_message`` either as one of
the codes in ``ERROR_GUIDES`` or as a raw technical message. Raw messages are
matched by keywords, so exception text never reaches the user-facing dialog.
"""

from dataclasses import dataclass

from contracts.models import TransferResult, TransferStatus


@dataclass(frozen=True)
class ErrorGuide:
    """What happened and what the user can do about it."""

    code: str
    title: str
    reason: str
    suggestions: tuple[str, ...]
    severity: str = "error"


CONNECTION_LOST = ErrorGuide(
    code="CONNECTION_LOST",
    title="Bağlantı Koptu",
    reason=(
        "Aktarım sürerken karşı cihazla bağlantı kesildi, "
        "bu yüzden dosya tamamlanamadı."
    ),
    suggestions=(
        "İki cihazın da aynı yerel ağa (Wi-Fi veya kablo) bağlı olduğunu kontrol edin.",
        "Karşı cihazda uygulamanın açık olduğundan emin olun.",
        "Bağlantı düzelince dosyayı yeniden gönderin.",
    ),
)

TIMEOUT = ErrorGuide(
    code="TIMEOUT",
    title="Karşı Cihaz Yanıt Vermiyor",
    reason="Karşı cihazdan beklenen süre içinde yanıt alınamadı.",
    suggestions=(
        "Karşı cihazın açık ve aynı ağa bağlı olduğunu kontrol edin.",
        "Güvenlik duvarının (firewall) uygulamaya izin verdiğinden emin olun.",
        "Birkaç saniye bekleyip aktarımı yeniden deneyin.",
    ),
)

HASH_MISMATCH = ErrorGuide(
    code="HASH_MISMATCH",
    title="Dosya Doğrulanamadı",
    reason=(
        "Alınan dosyanın SHA-256 doğrulama kodu gönderilen dosyanınkiyle "
        "eşleşmiyor. Dosya aktarım sırasında bozulmuş olabilir."
    ),
    suggestions=(
        "Dosyayı yeniden gönderin; bu sorun çoğunlukla ikinci denemede düzelir.",
        "Gönderim sürerken dosyanın değiştirilmediğinden emin olun.",
        "Sorun sürerse daha kararlı bir ağ bağlantısı kullanın.",
    ),
)

DISK_WRITE_ERROR = ErrorGuide(
    code="DISK_WRITE_ERROR",
    title="Dosya Kaydedilemedi",
    reason=(
        "Gelen dosya diske yazılamadı. Disk dolu olabilir ya da kayıt "
        "klasörüne yazma izni olmayabilir."
    ),
    suggestions=(
        "Diskte dosya için yeterli boş alan olduğunu kontrol edin.",
        "Kayıt klasörüne yazma izninizin olduğundan emin olun.",
        "Sorunu giderdikten sonra aktarımı yeniden başlatın.",
    ),
)

INVALID_FILENAME = ErrorGuide(
    code="INVALID_FILENAME",
    title="Geçersiz Dosya Adı",
    reason=(
        "Gelen dosyanın adı güvenli değil veya izin verilmeyen karakterler "
        "içeriyor, bu yüzden dosya kaydedilmedi."
    ),
    suggestions=(
        "Gönderen kişiden dosyaya yalnızca harf, rakam, - ve _ içeren bir ad vermesini isteyin.",
        "Dosya adında klasör yolu (/ veya \\) ya da : karakteri bulunmamalıdır.",
        "Dosyayı yeni adıyla yeniden gönderin.",
    ),
)

UNKNOWN_ERROR = ErrorGuide(
    code="UNKNOWN",
    title="Aktarım Tamamlanamadı",
    reason="Aktarım beklenmeyen bir nedenle yarıda kaldı.",
    suggestions=(
        "Aktarımı yeniden başlatmayı deneyin.",
        "Sorun sürerse iki cihazda da uygulamayı kapatıp yeniden açın.",
        "Ayrıntılar için Durum ve Log alanındaki son satıra bakın.",
    ),
)

CANCELLED = ErrorGuide(
    code="CANCELLED",
    title="Aktarım İptal Edildi",
    reason="Aktarım tamamlanmadan durduruldu; dosyanın tamamı aktarılmadı.",
    suggestions=(
        "Dosyaya hâlâ ihtiyacınız varsa aktarımı yeniden başlatın.",
        "İptal karşı taraftan geldiyse, hazır olduğunda dosyayı yeniden göndermesini isteyin.",
    ),
    severity="warning",
)

REJECTED = ErrorGuide(
    code="REJECTED",
    title="Aktarım Reddedildi",
    reason="Alıcı cihaz aktarım teklifini kabul etmedi.",
    suggestions=(
        "Doğru cihazı seçtiğinizden emin olun.",
        "Alıcıdan teklifi kabul etmesini isteyip dosyayı yeniden gönderin.",
    ),
    severity="warning",
)

ERROR_GUIDES: dict[str, ErrorGuide] = {
    guide.code: guide
    for guide in (
        CONNECTION_LOST,
        TIMEOUT,
        HASH_MISMATCH,
        DISK_WRITE_ERROR,
        INVALID_FILENAME,
        UNKNOWN_ERROR,
    )
}

# Checked in order, most specific first: a timeout is also a connection problem,
# and an unsafe filename is reported before anything is written to disk.
_KEYWORDS: tuple[tuple[ErrorGuide, tuple[str, ...]], ...] = (
    (HASH_MISMATCH, ("hash", "sha-256", "sha256", "checksum", "integrity", "bütünlük")),
    (TIMEOUT, ("timeout", "timed out", "zaman aşımı", "10060")),
    (INVALID_FILENAME, ("filename", "dosya adı", "escapes its directory")),
    (
        CONNECTION_LOST,
        ("connection", "bağlantı", "broken pipe", "10053", "10054", "unreachable"),
    ),
    (
        DISK_WRITE_ERROR,
        (
            "disk",
            "no space",
            "errno 28",
            "permission denied",
            "errno 13",
            "read-only",
            "not a directory",
            "kaydedilemedi",
        ),
    ),
)


def classify_error(error_message: str | None) -> ErrorGuide:
    """Map an error code or a raw technical message to user guidance."""
    text = (error_message or "").strip()
    if text.upper() in ERROR_GUIDES:
        return ERROR_GUIDES[text.upper()]
    lowered = text.casefold()
    for guide, keywords in _KEYWORDS:
        if any(keyword in lowered for keyword in keywords):
            return guide
    return UNKNOWN_ERROR


def guide_for_result(result: TransferResult) -> ErrorGuide | None:
    """Return guidance for unsuccessful results, or None when nothing went wrong."""
    if result.status is TransferStatus.FAILED:
        return classify_error(result.error_message)
    if result.status is TransferStatus.CANCELLED:
        return CANCELLED
    if result.status is TransferStatus.REJECTED:
        return REJECTED
    return None
