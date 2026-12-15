"""04-7 A (BUG-294): Turkish suffixes and one chance hit do not make a Turkish record foreign.

`ATM'in` gave the English function word `in`, `POS'a` gave `a`, `on` is ten in Turkish. In a text
of 40 words and more without a Turkish function word one such hit was `language_not_allowed`.
All texts are made up.
"""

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


def test_04_7_an_english_text_stays_english():
    text = "The printer is missing from the list and the driver doesn't start. " * 5
    assert gates.language_allowed(text, ("en",))
    assert not gates.language_allowed(text, ("tr",))
