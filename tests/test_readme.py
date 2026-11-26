"""Static checks for the bilingual project README.

The README is project documentation, not shipped code, so it is validated
by reading its raw text: it must exist, carry both the French and English
sections and document the CLI and UI commands.
"""

from pathlib import Path

README = Path("README.md")
THIRD_PARTY_NOTICES = Path("THIRD_PARTY_NOTICES.md")


def _text() -> str:
    return README.read_text(encoding="utf-8")


def _language_sections() -> tuple[str, str]:
    text = _text()
    french_start = text.index("## Français")
    english_start = text.index("## English")
    return text[french_start:english_start], text[english_start:]


def _normalized(text: str) -> str:
    return " ".join(text.split())


def test_readme_exists():
    assert README.is_file()


def test_readme_has_french_and_english_sections():
    text = _text()
    assert "## Français" in text
    assert "## English" in text


def test_readme_documents_cli_and_ui_commands():
    french, english = _language_sections()
    assert "separateur-de-stems morceau.flac" in french
    assert "separateur-de-stems-ui --file morceau.flac" in french
    assert "separateur-de-stems track.flac" in english
    assert "separateur-de-stems-ui --file track.flac" in english


def test_each_language_documents_supported_python_range():
    french, english = map(_normalized, _language_sections())
    assert ">=3.12,<3.13" in french
    assert ">=3.12,<3.13" in english


def test_each_language_documents_responsive_lifecycle():
    french, english = map(_normalized, _language_sections())
    assert "L'annulation et la fermeture sont asynchrones" in french
    assert "Cancellation and closing are asynchronous" in english
    assert "QThread.finished" in french
    assert "QThread.finished" in english


def test_each_language_documents_background_pipeline():
    french, english = map(_normalized, _language_sections())
    assert "exports WAV/MP3 s'exécutent hors de l'interface" in french
    assert "espace de travail privé" in french
    assert "WAV/MP3 exports run outside the GUI" in english
    assert "private workspace" in english


def test_readme_distinguishes_development_downloads():
    french, english = map(_normalized, _language_sections())
    assert "`audio-separator` peut télécharger" in french
    assert "`audio-separator` may download" in english


def test_each_language_warns_about_model_licences():
    french, english = map(_normalized, _language_sections())
    assert "Q-004" in french
    assert "Q-004" in english


def test_third_party_notices_records_only_verified_and_pending_statuses():
    text = THIRD_PARTY_NOTICES.read_text(encoding="utf-8")
    assert "audio-separator 0.47.0" in text
    assert "PySide6 6.11.2" in text
    assert "Selected UVR models: payloads" in text
