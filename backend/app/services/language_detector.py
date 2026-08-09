from functools import lru_cache

from lingua import Language, LanguageDetectorBuilder


@lru_cache(maxsize=1)
def _get_detector():
    languages = [
        Language.RUSSIAN,
        Language.ENGLISH,
        Language.UKRAINIAN,
        Language.BELARUSIAN,
        Language.GERMAN,
        Language.FRENCH,
    ]
    return LanguageDetectorBuilder.from_languages(*languages).with_low_accuracy_mode().build()


def detect_language(text: str) -> str | None:
    if not text or not text.strip():
        return None
    sample = text[:4000]
    detector = _get_detector()
    language = detector.detect_language_of(sample)
    if language is None:
        return None
    return language.iso_code_639_1.name.lower()
