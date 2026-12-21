"""Tests for the OCR package: PDF text layer, scanned pages, languages, registry, preview route.

Tests that need the real Tesseract program are skipped when it is not installed.
"""

import io
from datetime import time
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from app.config import Settings
from app.main import create_app
from app.models import PatientProfile, Prescription
from app.ocr import (
    OcrReadError,
    OcrResult,
    OcrUnavailable,
    PageText,
    TesseractOcrEngine,
    UnknownOcrEngine,
    get_engine,
    ocr_status,
    page_count,
    render_page_png,
    total_non_whitespace_chars,
)
from app.ocr import tesseract_engine as te

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
LETTER_TEXT = "Tab Dolo 650 mg twice daily after food"


# --- helpers ---------------------------------------------------------------------------------


def make_pdf(path: Path, page_texts: list[str]) -> Path:
    """A PDF with one page per entry. An empty entry gives a page with no text at all."""
    doc = pymupdf.open()
    for text in page_texts:
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text, fontsize=14)
    doc.save(str(path))
    doc.close()
    return path


def make_image(path: Path, size=(300, 120), color="white") -> Path:
    Image.new("RGB", size, color).save(path)
    return path


def text_image(text: str, size=(1100, 420)) -> Image.Image:
    image = Image.new("RGB", size, "white")
    font = ImageFont.load_default(size=40)
    ImageDraw.Draw(image).multiline_text((30, 30), text, fill="black", font=font, spacing=24)
    return image


def png_bytes(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def tesseract_installed() -> bool:
    try:
        return "eng" in te.installed_languages(te.find_tesseract(""))
    except OcrUnavailable:
        return False


needs_tesseract = pytest.mark.skipif(
    not tesseract_installed(), reason="Tesseract with English data is not installed"
)


@pytest.fixture
def fake_tesseract(monkeypatch):
    """Replaces the three places that touch the real program. Returns the list of OCR calls."""
    calls: list[dict] = []

    def fake_recognize(image, *, lang, timeout, cmd):
        calls.append({"size": image.size, "lang": lang, "timeout": timeout, "cmd": cmd})
        return "recognised text", 91.5

    monkeypatch.setattr(te, "find_tesseract", lambda configured: "fake-tesseract")
    monkeypatch.setattr(te, "installed_languages", lambda cmd: ["eng", "hin", "osd"])
    monkeypatch.setattr(te, "recognize_image", fake_recognize)
    return calls


@pytest.fixture
def no_tesseract_calls(monkeypatch):
    """Any attempt to find or run Tesseract fails the test."""

    def boom(*args, **kwargs):
        raise AssertionError("Tesseract must not be used here")

    monkeypatch.setattr(te, "find_tesseract", boom)
    monkeypatch.setattr(te, "installed_languages", boom)
    monkeypatch.setattr(te, "recognize_image", boom)


# --- PDF text layer and scanned pages ----------------------------------------------------------


def test_pdf_text_layer_is_used_and_tesseract_is_not_called(tmp_path, no_tesseract_calls):
    path = make_pdf(tmp_path / "rx.pdf", [LETTER_TEXT, "Second page: Tab Pan 40 once daily"])

    result = TesseractOcrEngine(Settings()).read(path)

    assert [p.source for p in result.pages] == ["text_layer", "text_layer"]
    assert [p.confidence for p in result.pages] == [None, None]
    assert "Dolo 650" in result.pages[0].text
    assert "Pan 40" in result.pages[1].text


def test_pdf_page_without_text_is_rendered_and_sent_to_ocr(tmp_path, fake_tesseract):
    path = make_pdf(tmp_path / "mixed.pdf", [LETTER_TEXT, ""])

    result = TesseractOcrEngine(Settings(ocr_timeout_seconds=7)).read(path)

    assert [p.source for p in result.pages] == ["text_layer", "ocr"]
    assert result.pages[1] == PageText(text="recognised text", confidence=91.5, source="ocr")
    assert len(fake_tesseract) == 1  # only the scanned page was recognised
    call = fake_tesseract[0]
    assert call["lang"] == "eng+hin"
    assert call["timeout"] == 7
    # 200 dpi: an A4 page of 595 x 842 points is about 1653 x 2339 pixels.
    assert abs(call["size"][0] - 595 * 200 / 72) <= 2
    assert abs(call["size"][1] - 842 * 200 / 72) <= 2


@pytest.mark.parametrize(
    ("text", "expected_source"),
    [("123456789", "ocr"), ("1234567890", "text_layer")],  # 9 and 10 non-whitespace characters
)
def test_text_layer_threshold_is_ten_characters(tmp_path, fake_tesseract, text, expected_source):
    path = make_pdf(tmp_path / "short.pdf", [text])
    result = TesseractOcrEngine(Settings()).read(path)
    assert result.pages[0].source == expected_source


def test_image_file_is_sent_to_ocr(tmp_path, fake_tesseract):
    result = TesseractOcrEngine(Settings()).read(make_image(tmp_path / "rx.png"))

    assert result.pages == (PageText("recognised text", 91.5, "ocr"),)
    assert fake_tesseract[0]["size"] == (300, 120)


def test_file_type_comes_from_content_not_name(tmp_path, no_tesseract_calls):
    path = make_pdf(tmp_path / "scan.jpg", [LETTER_TEXT])  # a PDF with a wrong extension
    assert TesseractOcrEngine(Settings()).read(path).pages[0].source == "text_layer"


def test_unreadable_files_raise_read_error(tmp_path, no_tesseract_calls):
    engine = TesseractOcrEngine(Settings())
    broken_pdf = tmp_path / "broken.pdf"
    broken_pdf.write_bytes(b"%PDF-1.4\nthis is not a real pdf")
    not_an_image = tmp_path / "notes.png"
    not_an_image.write_bytes(b"just some text")
    for path in (broken_pdf, not_an_image, tmp_path / "missing.png"):
        with pytest.raises(OcrReadError):
            engine.read(path)

    locked = tmp_path / "locked.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), LETTER_TEXT)
    doc.save(str(locked), encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="o")
    doc.close()
    with pytest.raises(OcrReadError, match="password"):
        engine.read(locked)


def test_page_count_and_total_character_helper(tmp_path):
    assert page_count(make_pdf(tmp_path / "three.pdf", ["a", "b", "c"])) == 3
    assert page_count(make_image(tmp_path / "one.png")) == 1

    result = OcrResult(pages=(PageText("a b\n c", None, "ocr"), PageText("  \n ", 50.0, "ocr")))
    assert total_non_whitespace_chars(result) == 3
    assert total_non_whitespace_chars(OcrResult(pages=())) == 0


# --- Tesseract availability, languages, errors ---------------------------------------------------


def test_missing_tesseract_binary_raises_ocr_unavailable(tmp_path):
    engine = TesseractOcrEngine(Settings(tesseract_cmd=str(tmp_path / "no-such-tesseract.exe")))
    with pytest.raises(OcrUnavailable):
        engine.read(make_image(tmp_path / "rx.png"))
    status = engine.status()  # never raises
    assert status.available is False
    assert status.languages == ()


def test_tesseract_not_found_anywhere_raises_ocr_unavailable(monkeypatch):
    monkeypatch.setattr(te.shutil, "which", lambda name: None)
    monkeypatch.setattr(te, "_WINDOWS_INSTALL_PATHS", ())
    with pytest.raises(OcrUnavailable, match="TESSERACT_CMD"):
        te.find_tesseract("")
    assert te.find_tesseract(r"D:\tools\tesseract.exe") == r"D:\tools\tesseract.exe"


def test_text_layer_pdf_works_when_tesseract_is_missing(tmp_path):
    engine = TesseractOcrEngine(Settings(tesseract_cmd=str(tmp_path / "no-such-tesseract.exe")))
    result = engine.read(make_pdf(tmp_path / "rx.pdf", [LETTER_TEXT]))
    assert result.pages[0].source == "text_layer"


def test_tesseract_failure_or_timeout_raises_ocr_unavailable(monkeypatch):
    def timeout(*args, **kwargs):
        raise RuntimeError("Tesseract process timeout")

    monkeypatch.setattr(te.pytesseract, "image_to_data", timeout)
    with pytest.raises(OcrUnavailable):
        te.recognize_image(Image.new("RGB", (50, 50), "white"), lang="eng", timeout=1, cmd="t")


def test_choose_languages_falls_back_to_english():
    assert te.choose_languages("eng+hin", ["eng", "hin", "osd"]) == ("eng", "hin")
    assert te.choose_languages("eng+hin", ["eng", "osd"]) == ("eng",)
    assert te.choose_languages("hin", ["eng", "osd"]) == ("eng",)
    with pytest.raises(OcrUnavailable):
        te.choose_languages("eng+hin", ["osd"])


def test_engine_uses_english_only_when_hindi_data_is_missing(tmp_path, fake_tesseract, monkeypatch):
    monkeypatch.setattr(te, "installed_languages", lambda cmd: ["eng", "osd"])
    engine = TesseractOcrEngine(Settings(ocr_langs="eng+hin"))

    engine.read(make_image(tmp_path / "rx.png"))
    status = engine.status()

    assert fake_tesseract[0]["lang"] == "eng"
    assert status.available is True
    assert status.languages == ("eng",)
    assert status.requested_languages == ("eng", "hin")
    assert status.fallback is True


def test_engine_uses_both_languages_when_installed(tmp_path, fake_tesseract):
    engine = TesseractOcrEngine(Settings(ocr_langs="eng+hin"))
    engine.read(make_image(tmp_path / "rx.png"))
    assert fake_tesseract[0]["lang"] == "eng+hin"
    assert engine.status().fallback is False


def test_words_are_joined_into_lines_and_confidence_is_averaged():
    data = {
        "text": ["", "Tab", "Dolo", "650", "", "Twice", "daily", "   "],
        "conf": [-1, 90, 80, 70, -1, 60, 100, 95],
        "block_num": [1, 1, 1, 1, 2, 2, 2, 2],
        "par_num": [1, 1, 1, 1, 1, 1, 1, 1],
        "line_num": [0, 1, 1, 1, 0, 1, 1, 1],
    }
    text, confidence = te._text_and_confidence(data)
    assert text == "Tab Dolo 650\n\nTwice daily"
    assert confidence == 80.0

    no_words = {"text": [""], "conf": [-1], "block_num": [0], "par_num": [0], "line_num": [0]}
    assert te._text_and_confidence(no_words) == ("", None)


# --- registry ----------------------------------------------------------------------------------


def test_registry_returns_the_tesseract_engine_for_the_configured_name():
    assert isinstance(get_engine(Settings(ocr_engine="tesseract")), TesseractOcrEngine)
    assert isinstance(get_engine(Settings(ocr_engine=" Tesseract ")), TesseractOcrEngine)


def test_registry_reports_unknown_engine_name_clearly():
    with pytest.raises(UnknownOcrEngine, match="nonsense") as error:
        get_engine(Settings(ocr_engine="nonsense"))
    assert "tesseract" in str(error.value)
    assert isinstance(error.value, OcrUnavailable)  # handled like any "text reading unavailable"

    status = ocr_status(Settings(ocr_engine="nonsense"))
    assert status.available is False


# --- preview route -----------------------------------------------------------------------------


@pytest.fixture
def api(tmp_path):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    settings = Settings(
        database_url=f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
        upload_dir=str(upload_dir),
    )
    app = create_app(settings)
    with TestClient(app) as client:
        yield client, app.state.session_factory, upload_dir


def add_prescription(factory, **values) -> int:
    with factory() as session:
        profile = PatientProfile(
            name="Test Patient",
            age=70,
            wake_time=time(7),
            sleep_time=time(22),
            breakfast_time=time(8),
            lunch_time=time(13),
            dinner_time=time(20),
        )
        session.add(profile)
        session.flush()
        prescription = Prescription(profile_id=profile.id, **values)
        session.add(prescription)
        session.commit()
        return prescription.id


def page_url(prescription_id, page) -> str:
    return f"/api/v1/prescriptions/{prescription_id}/pages/{page}.png"


def test_preview_returns_png_for_each_pdf_page(api):
    client, factory, upload_dir = api
    pdf_path = make_pdf(upload_dir / "d41d8cd9.pdf", [LETTER_TEXT, "Second page text here"])
    rx_id = add_prescription(
        factory,
        stored_path=str(pdf_path),
        mime_type="application/pdf",
        original_filename="ramesh_kumar_rx.pdf",
        page_count=2,
    )

    for page in (1, 2):
        response = client.get(page_url(rx_id, page))
        assert response.status_code == 200
        assert response.headers["content-type"] == "image/png"
        assert response.content.startswith(PNG_SIGNATURE)
        width, height = Image.open(io.BytesIO(response.content)).size
        assert width < height  # an upright page

    # The stored name and the original name are never sent back.
    exposed = str(response.headers) + str(response.url)
    assert "d41d8cd9" not in exposed
    assert "ramesh" not in exposed
    assert "content-disposition" not in response.headers
    assert response.headers["cache-control"] == "private, no-store"


def test_preview_returns_png_for_an_image_upload(api):
    client, factory, upload_dir = api
    source = Image.new("RGB", (3000, 1500), "white")  # larger than the preview limit
    path = upload_dir / "photo.jpg"
    source.save(path, format="JPEG")
    rx_id = add_prescription(factory, stored_path=str(path), mime_type="image/jpeg")

    response = client.get(page_url(rx_id, 1))

    assert response.status_code == 200
    assert response.content.startswith(PNG_SIGNATURE)
    assert Image.open(io.BytesIO(response.content)).size == (2000, 1000)


def test_preview_finds_a_file_stored_relative_to_the_upload_folder(api):
    client, factory, upload_dir = api
    make_image(upload_dir / "relative.png")
    rx_id = add_prescription(factory, stored_path="relative.png", mime_type="image/png")
    assert client.get(page_url(rx_id, 1)).status_code == 200


def test_preview_returns_the_standard_404_for_anything_unknown(api):
    client, factory, upload_dir = api
    pdf_path = make_pdf(upload_dir / "one.pdf", [LETTER_TEXT])
    pdf_id = add_prescription(factory, stored_path=str(pdf_path), mime_type="application/pdf")
    image_id = add_prescription(
        factory, stored_path=str(make_image(upload_dir / "p.png")), mime_type="image/png"
    )
    manual_id = add_prescription(factory, source_type="manual")
    gone_id = add_prescription(factory, stored_path=str(upload_dir / "deleted.pdf"))
    broken = upload_dir / "broken.pdf"
    broken.write_bytes(b"%PDF-1.4 garbage")
    broken_id = add_prescription(factory, stored_path=str(broken))

    urls = [
        page_url(9999, 1),  # unknown prescription
        page_url(pdf_id, 2),  # page past the end of the PDF
        page_url(pdf_id, 0),  # pages start at 1
        page_url(image_id, 2),  # an image has one page
        page_url(manual_id, 1),  # no file
        page_url(gone_id, 1),  # file missing on disk
        page_url(broken_id, 1),  # file cannot be read
        page_url(2**70, 1),  # larger than a database integer
        page_url("abc", 1),
        page_url(pdf_id, "x"),
    ]
    for url in urls:
        response = client.get(url)
        assert response.status_code == 404, url
        error = response.json()["error"]
        assert error["code"] == "not_found"
        assert "pdf" not in response.text.lower()


def test_render_page_png_rejects_missing_pages(tmp_path):
    path = make_pdf(tmp_path / "one.pdf", [LETTER_TEXT])
    assert render_page_png(path, 0).startswith(PNG_SIGNATURE)
    for index in (-1, 1):
        with pytest.raises(IndexError):
            render_page_png(path, index)


# --- real Tesseract (skipped when it is not installed) ------------------------------------------


EXPECTED_WORDS = ["Dolo", "650", "tablet", "after", "food", "twice", "daily", "five", "days"]
REAL_TEXT = "Dolo 650 tablet\nTake one tablet after food\nTwice daily for five days"


def share_of_words_found(text: str) -> float:
    lowered = text.lower()
    return sum(word.lower() in lowered for word in EXPECTED_WORDS) / len(EXPECTED_WORDS)


@needs_tesseract
def test_real_tesseract_reads_text_from_an_image(tmp_path):
    path = tmp_path / "rx.png"
    text_image(REAL_TEXT).save(path)
    engine = get_engine(Settings())

    result = engine.read(path)

    assert len(result.pages) == 1
    page = result.pages[0]
    assert page.source == "ocr"
    assert share_of_words_found(page.text) >= 0.8, page.text
    assert page.confidence is not None and page.confidence > 50
    status = engine.status()
    assert status.available and "eng" in status.languages
    assert status.fallback == (status.languages != status.requested_languages)


@needs_tesseract
def test_real_tesseract_reads_a_scanned_pdf_page(tmp_path):
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_image(page.rect, stream=png_bytes(text_image(REAL_TEXT, size=(1654, 2339))))
    path = tmp_path / "scan.pdf"
    doc.save(str(path))
    doc.close()

    result = get_engine(Settings()).read(path)

    assert [p.source for p in result.pages] == ["ocr"]
    assert share_of_words_found(result.pages[0].text) >= 0.8, result.pages[0].text
    assert total_non_whitespace_chars(result) > 30
