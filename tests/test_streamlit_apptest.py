import os
from pathlib import Path
import pytest
from streamlit.testing.v1 import AppTest

APP_PATH = str(Path(__file__).parent.parent / "streamlit_app.py")

def test_streamlit_app_loads_without_exceptions():
    """Verify that ForgeAI Streamlit application initializes without any runtime errors."""
    at = AppTest.from_file(APP_PATH, default_timeout=30)
    at.run()
    assert len(at.exception) == 0, f"AppTest raised exceptions: {[e.value for e in at.exception]}"
    assert len(at.markdown) > 0
    assert len(at.selectbox) > 0

def test_streamlit_app_select_preset_domains():
    """Verify selecting different preset domains updates state and renders cleanly."""
    at = AppTest.from_file(APP_PATH, default_timeout=30)
    at.run()
    assert len(at.exception) == 0

    domain_selector = at.selectbox[0]
    options = domain_selector.options
    assert len(options) >= 2

    # Select university regulations if available or iterate options
    for opt in options[:2]:
        domain_selector.select(opt).run()
        assert len(at.exception) == 0

def test_streamlit_app_action_buttons_present():
    """Verify key pipeline buttons and tabs are rendered."""
    at = AppTest.from_file(APP_PATH, default_timeout=30)
    at.run()
    button_labels = [b.label for b in at.button]
    assert any("Clarifying Questions" in b for b in button_labels)
    assert any("Run Autonomous Agent Factory Pipeline" in b for b in button_labels)
