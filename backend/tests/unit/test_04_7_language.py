"""04-7 A (BUG-294): Turkish suffixes and one chance hit do not make a Turkish record foreign.

`ATM'in` gave the English function word `in`, `POS'a` gave `a`, `on` is ten in Turkish. In a text
of 40 words and more without a Turkish function word one such hit was `language_not_allowed`.
All texts are made up.
"""

import random

import pytest

from ffcore.knowledge import gates

BOTH = ("tr", "en")
# 45 words, Turkish, no function word of either list.
PLAIN = "\n".join(["Cihaz ekranı hata mesajı rapor listesi tutar alanı bağlantı kaydı"] * 5)

TURKISH = {
    "genitive": "ATM'in ekranı",
    "genitive, curly": "ATM’in ekranı",
    "dative": "POS'a rapor gönderimi",
    "dative n": "HSM'an bağlantısı",
    "ten": "on adet cihaz kaydı",
    "suffixes and ten": "ATM'in ekranı\nPOS'a rapor\non adet cihaz",
    "horse": "at figürlü kart tasarımı",
}


@pytest.mark.parametrize("extra", TURKISH.values(), ids=TURKISH.keys())
def test_04_7_a_turkish_record_passes_gate1_with_a_suffix_or_a_chance_hit(extra):
    text = f"{PLAIN}\n{extra}"
    assert gates.gate1(text, title="Kayıt", allowed_languages=BOTH) == ("ok", None)
    assert gates.gate1(text, title="Kayıt", allowed_languages=("tr",)) == ("ok", None)


def test_04_7_a_turkish_record_is_not_english():
    """Only English allowed: the record is refused as Turkish, not admitted as unmeasurable."""
    text = f"{PLAIN}\nATM'in ekranı\non adet cihaz"
    assert not gates.language_allowed(text, ("en",))


def test_04_7_a_suffix_heavy_text_is_not_english():
    """A suffix on every line reached the English minimum: wrong as soon as only `tr` is allowed."""
    text = "\n".join(["ATM'in ekranı bağlantı hatası", "POS'a kayıt gönderimi başarısız"] * 6)
    assert gates.language_allowed(text, ("tr",))


# All refused before this package as well: the rule for chance hits must not let them in.
FOREIGN = {
    "German": "Das Gerät zeigt in der Anzeige einen Fehler, die Verbindung zum Server wurde "
    "getrennt. Bitte prüfen Sie die Einstellungen der Kasse und melden Sie das Ergebnis. Der "
    "Kunde wartet auf eine Lösung, weil keine Zahlung möglich ist. Vielen Dank für Ihre "
    "schnelle Rückmeldung und freundliche Grüße.",
    "Polish": "Terminal wyświetla komunikat o awarii i przerywa połączenie z serwerem. Klient "
    "czeka na rozwiązanie, ponieważ płatności kartą nie działają. Proszę sprawdzić ustawienia "
    "urządzenia on line, wymienić moduł komunikacyjny oraz przesłać wynik testu. Sklep "
    "pozostaje zamknięty, kolejka klientów rośnie, a kasjer przyjmuje wyłącznie gotówkę.",
    "Azerbaijani": "Cihazın ekranında xəta mesajı görünür, serverlə əlaqə kəsilib. Zəhmət "
    "olmasa on cihazın parametrlərini yoxlayın. Müştəri həll gözləyir, çünki ödəniş mümkün "
    "deyil. Sürətli cavab üçün əvvəlcədən təşəkkür edirik. Xahiş edirik nəticəni bizə "
    "bildirin, mağaza işləmir, növbə yaranıb, kassir yalnız nağd pul qəbul edir. Texniki "
    "dəstək komandası sabah gəlməlidir.",
    "German with a Turkish name": "Işık Yağış meldet in der Anzeige einen Fehler. Die "
    "Verbindung zum Server wurde getrennt. Bitte prüfen Sie die Einstellungen der Kasse und "
    "melden Sie das Ergebnis. Der Kunde wartet auf eine Antwort, weil keine Zahlung geht. "
    "Vielen Dank und freundliche Grüsse, bis morgen.",
}


@pytest.mark.parametrize("text", FOREIGN.values(), ids=FOREIGN.keys())
def test_04_7_a_foreign_text_is_still_refused(text):
    assert len(gates.words(text)) >= gates.DEFAULT.language_min_words
    assert gates.gate1(text, title="x", allowed_languages=BOTH) == (
        "skipped",
        "language_not_allowed",
    )


# A.3: Turkish mixed with technical English. The shape of four refused records: both ratios under
# 0.05, English above Turkish, over 2800 characters, few to many different Turkish words.
TURKISH_PROSE = {
    3: "Güncelleme sonrası servis açılmadı ve kayıt bekliyor. Sorun için ayarlar yenilendi, "
    "bağlantı daha sonra sağlandı.",
    5: "Güncelleme sonrası servis açılmadı ve kayıt bekliyor. Sorun için ayarlar yenilendi, "
    "bağlantı daha sonra sağlandı ama uyarı görülüyor.",
    14: "Bu kayıt için inceleme yapıldı ve sonuç eklendi. Servis daha önce kapanmış, ama neden "
    "belli değil. Her istek gibi bu da sırada kalıyor, çünkü bağlantı yok ya da çok yavaş. "
    "Ayarlar en son dün değişti, sonra uyarı ile hata oldu.",
}
LOG_LINES = (
    "Worker thread {n} connection pool timeout host payment gateway retry attempt",
    "Session handler {n} response parser terminal queue message status pending batch",
    "Listener socket {n} closed remote peer transaction rollback module loader",
    "Scheduler task {n} completed with warning cache refresh device registry update",
    "Adapter channel {n} handshake failure certificate store is missing entry",
)


def log(lines):
    return "\n".join(LOG_LINES[n % len(LOG_LINES)].format(n=n) for n in range(lines))


def mixed(turkish):
    return f"## Açıklama\n\n{TURKISH_PROSE[turkish]}\n\n## Ek bilgi\n\n{log(50)}"


@pytest.mark.parametrize("turkish", TURKISH_PROSE)
def test_04_7_a_turkish_record_mixed_with_technical_english_passes_gate1(turkish):
    text = mixed(turkish)
    found = set(gates.words(text))
    assert len(found & gates.TR_STOPWORDS) >= 3 and len(found & gates.EN_STOPWORDS) >= 2
    tr = gates.stopword_ratio(text, gates.TR_STOPWORDS)
    en = gates.stopword_ratio(text, gates.EN_STOPWORDS)
    assert tr < en < gates.DEFAULT.min_stopword_ratio and len(text) > 2800
    assert gates.gate1(text, title="Kayıt", allowed_languages=BOTH) == ("ok", None)
    assert gates.gate1(text, title="Kayıt", allowed_languages=("tr",)) == ("ok", None)
    assert not gates.language_allowed(text, ("en",))
    # Kapı 2 is unchanged: a long text with few function words is taken with a flag.
    assert gates.document_quality(text, title="Kayıt", has_attachment_text=False) == (
        "flagged",
        "no_prose",
    )


NOT_TURKISH = {
    "English log": log(50),
    "English log with a Turkish name": f"{log(50)}\nIşıl Yağış",
    "two Turkish words": f"{log(50)}\nIşık ve bağlantı için",
    "no Turkish letter": f"{log(50)}\nve ama daha sonra",
    "a foreign letter": f"{log(50)}\nışık ve ama daha sonra für größere",
}


@pytest.mark.parametrize("text", NOT_TURKISH.values(), ids=NOT_TURKISH.keys())
def test_04_7_a_log_with_a_little_turkish_is_still_refused(text):
    assert gates.gate1(text, title="x", allowed_languages=BOTH) == (
        "skipped",
        "language_not_allowed",
    )


def test_04_7_an_english_text_stays_english():
    text = "The printer is missing from the list and the driver doesn't start. " * 5
    assert gates.language_allowed(text, ("en",))
    assert not gates.language_allowed(text, ("tr",))


# --- r1 MAJOR-3: what 0.2.4 admits is still admitted ---


def allowed_in_024(text, allowed, thresholds=gates.DEFAULT):
    """`language_allowed` as it was before this package, word for word."""
    tr = gates.stopword_ratio(text, gates.TR_STOPWORDS)
    en = gates.stopword_ratio(text, gates.EN_STOPWORDS)
    diluted = max(tr, en) < thresholds.min_stopword_ratio
    if diluted and gates.turkish_sentences(text, thresholds):
        return "tr" in allowed
    if len(gates.words(text)) < thresholds.language_min_words:
        return True
    if gates._ratios_allowed(tr, en, allowed, thresholds):
        return True
    prose = gates.running_text(text)
    if not diluted or gates.approx_tokens(prose) < thresholds.min_chunk_tokens:
        return False
    tr = gates.stopword_ratio(prose, gates.TR_STOPWORDS)
    en = gates.stopword_ratio(prose, gates.EN_STOPWORDS)
    return gates._ratios_allowed(tr, en, allowed, thresholds)


STILL_ADMITTED = {
    "typed without Turkish letters": "ATM'in ekrani siyah, POS'a baglanti hatasi\n"
    "HSM'in lambasi kirmizi, ATM'in modem kaydi\nPOS'a kart okutma denemesi basarisiz\n"
    "HSM'in yedek parcasi, ATM'in kapak kilidi arizali\non adet cihaz listesi\n"
    "cihaz ekrani hata mesaji rapor listesi tutar alani baglanti kaydi",
    "two chance hits": "ATM'in ekranı siyah, POS'a bağlantı yok; HSM'in lambası kırmızı\n"
    "ATM'in modem kaydı, POS'a kart okutma denemesi başarısız\n"
    "HSM'in yedek parçası, ATM'in kapak kilidi arızalı\n"
    "on adet cihaz listesi, terminal at kuyruğu\n"
    "cihaz ekranı hata mesajı rapor listesi tutar alanı bağlantı kaydı",
}


@pytest.mark.parametrize("text", STILL_ADMITTED.values(), ids=STILL_ADMITTED.keys())
def test_04_7_r1_a_record_admitted_before_is_admitted_now(text):
    assert len(gates.words(text)) >= gates.DEFAULT.language_min_words
    assert allowed_in_024(text, BOTH)
    assert gates.gate1(text, title="Kayıt", allowed_languages=BOTH) == ("ok", None)


POOLS = {
    "Turkish": "Cihaz ekranı hata mesajı rapor listesi tutar alanı bağlantı kaydı",
    "without Turkish letters": "Cihaz ekrani hata mesaji rapor listesi tutar alani baglanti kaydi",
    "English log": "connection pool timeout host payment gateway retry attempt session handler",
    "Italian": "apparecchio stampa video compare errore cassa cliente aspetta negozio chiuso",
    "German": "Gerät zeigt Anzeige Fehler Verbindung Kasse melden Ergebnis Lösung größer",
}
MIXED_IN = (
    "ATM'in POS'a HSM'an KASA'in ATM’in l'apparecchio don't it's user's on at ve bu ile daha is "
    "the in a e non da"
).split()


def test_04_7_r1_no_random_text_admitted_before_is_refused_now():
    """The new rules only add: whatever 0.2.4 admits passes, for every language setting."""
    rnd = random.Random(47)
    before = after = 0
    words = {name: pool.split() for name, pool in POOLS.items()}
    words["mixed"] = words["Turkish"] + words["English log"]
    for pool in words.values():
        for _ in range(1500):
            text = [rnd.choice(pool) for _ in range(rnd.randint(36, 110))]
            for _ in range(rnd.randint(0, 9)):
                text.insert(rnd.randrange(len(text)), rnd.choice(MIXED_IN))
            text = "".join(w + rnd.choice("     \n") for w in text)
            for allowed in (BOTH, ("tr",), ("en",)):
                old, new = allowed_in_024(text, allowed), gates.language_allowed(text, allowed)
                assert new or not old, (allowed, text)
                before, after = before + old, after + new
    assert after > before > 0


def test_04_7_r1_two_english_words_are_no_chance_hit():
    text = f"{PLAIN}\non adet cihaz\nservice is down"
    assert not allowed_in_024(text, BOTH)
    assert gates.gate1(text, title="x", allowed_languages=BOTH) == (
        "skipped",
        "language_not_allowed",
    )
