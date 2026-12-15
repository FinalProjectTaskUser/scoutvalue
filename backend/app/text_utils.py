"""Search normalisation.

* fold():          accent-insensitive key, 'Martin Ødegaard' -> 'martin odegaard'
                   (stored in players.search_name by scripts/load_db.py)
* search_terms():  turns the user's query into words that must ALL occur in search_name.
                   Georgian script is transliterated, so 'კვარაცხელია' finds 'Khvicha
                   Kvaratskhelia' and 'ჰაალანდი' finds 'Erling Haaland'.
"""
from __future__ import annotations

import unicodedata

# letters that NFKD does not decompose into base letter + accent
_SPECIAL = str.maketrans({
    "ø": "o", "Ø": "o", "æ": "ae", "Æ": "ae", "œ": "oe", "Œ": "oe", "ß": "ss",
    "đ": "d", "Đ": "d", "ł": "l", "Ł": "l", "ı": "i", "þ": "th", "ð": "d",
})

# Georgian (Mkhedruli) -> Latin, national romanisation system (2002) as used for names in
# Latin script (ყ -> k instead of q, because Transfermarkt spellings use k).
_GEORGIAN = str.maketrans({
    "ა": "a", "ბ": "b", "გ": "g", "დ": "d", "ე": "e", "ვ": "v", "ზ": "z", "თ": "t",
    "ი": "i", "კ": "k", "ლ": "l", "მ": "m", "ნ": "n", "ო": "o", "პ": "p", "ჟ": "zh",
    "რ": "r", "ს": "s", "ტ": "t", "უ": "u", "ფ": "p", "ქ": "k", "ღ": "gh", "ყ": "k",
    "შ": "sh", "ჩ": "ch", "ც": "ts", "ძ": "dz", "წ": "ts", "ჭ": "ch", "ხ": "kh", "ჯ": "j",
    "ჰ": "h",
})


def _is_georgian(text: str) -> bool:
    return any("ა" <= ch <= "ჿ" for ch in text)


def fold(text: str | None) -> str:
    """Lower-case, strip diacritics and control characters, collapse whitespace."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKD", text.translate(_SPECIAL))
    # combining accents and control characters (e.g. NUL, which PostgreSQL rejects) are dropped
    text = "".join(ch for ch in text
                   if not unicodedata.combining(ch) and unicodedata.category(ch) != "Cc")
    return " ".join(text.lower().split())


def search_terms(query: str | None) -> list[str]:
    """Words of the query that must all be contained in players.search_name.

    Georgian input is transliterated. Georgian adds a nominative '-ი' to foreign names
    (ჰაალანდი = Haaland, მამარდაშვილი = Mamardashvili), so a trailing 'i' is dropped from
    longer transliterated words: substring matching still finds names that end in 'i'.
    """
    if not query:
        return []
    georgian = _is_georgian(query)
    words = fold(query.translate(_GEORGIAN)).split()
    if georgian:
        words = [w[:-1] if len(w) >= 5 and w.endswith("i") else w for w in words]
    return words
