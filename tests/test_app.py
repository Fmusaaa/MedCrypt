from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from components.sidebar import PAGES  # noqa: E402

TIMEOUT = 120
APP_PATH = Path(__file__).resolve().parent.parent / "app.py"


def _app(page: str) -> AppTest:
    app = AppTest.from_file(str(APP_PATH), default_timeout=TIMEOUT)
    app.run()
    app.sidebar.radio[0].set_value(page).run()
    return app


@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders_with_disclaimer(page) -> None:
    app = _app(page)
    assert not app.exception
    text = " ".join(element.value for element in app.caption) + " ".join(w.value for w in app.sidebar.warning)
    assert "bukan sistem klinis" in text


def test_encode_form_embeds_the_synthetic_phantom() -> None:
    app = _app("Encode")
    assert not app.exception
    inputs = {widget.label: widget for widget in app.text_input}
    inputs["Nama pasien *"].set_value("Pasien Sintetis 01")
    inputs["No. rekam medis *"].set_value("RM-000123")
    password = next(label for label in inputs if label.startswith("Password enkripsi"))
    inputs[password].set_value("kata-sandi-uji-2026")
    inputs["Ulangi password *"].set_value("kata-sandi-uji-2026")
    app.checkbox[0].check()
    app.button[0].click().run()

    assert not app.exception
    assert any("berhasil disisipkan" in element.value for element in app.success)
    stored = app.session_state["last_encode"]
    assert stored["metrics"]["roi_pixels_changed"] == 0
    assert "password" not in str(stored.keys()).lower()

    app.sidebar.radio[0].set_value("Analisis citra").run()
    assert not app.exception
    app.sidebar.button[0].click().run()
    assert "last_encode" not in app.session_state


def test_encode_rejects_missing_mask_approval() -> None:
    app = _app("Encode")
    inputs = {widget.label: widget for widget in app.text_input}
    inputs["Nama pasien *"].set_value("Pasien Sintetis 01")
    inputs["No. rekam medis *"].set_value("RM-000123")
    password = next(label for label in inputs if label.startswith("Password enkripsi"))
    inputs[password].set_value("kata-sandi-uji-2026")
    inputs["Ulangi password *"].set_value("kata-sandi-uji-2026")
    app.button[0].click().run()

    assert not app.exception
    assert any("setujui mask" in element.value for element in app.error)
    assert "last_encode" not in app.session_state


def test_evaluation_page_runs_the_protocol_on_phantoms() -> None:
    app = _app("Evaluasi")
    app.number_input[0].set_value(2)
    app.button[0].click().run(timeout=600)

    assert not app.exception
    result = app.session_state["evaluation"]
    assert result.manifest["image_count"] == 2
    assert any(check["rq"] == "RQ1" and check["status"] == "pass" for check in result.acceptance)
