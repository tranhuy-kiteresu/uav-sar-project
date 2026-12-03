from pathlib import Path

from streamlit.testing.v1 import AppTest


DASHBOARD = Path(__file__).resolve().parents[1] / "dashboard"


def test_replay_advances_pauses_and_stops(monkeypatch):
    monkeypatch.syspath_prepend(str(DASHBOARD))
    import replay_controls

    app = AppTest.from_string(
        """import streamlit as st
from replay_controls import playback_position, show_playback

def render(key):
    index, _ = playback_position(key, 100)
    st.text(str(index))

show_playback(render, "route")
"""
    ).run()
    now = 100.0
    monkeypatch.setattr(replay_controls, "monotonic", lambda: now)
    app.button(key="route_play").click().run()
    assert not app.exception
    assert app.text[0].value == "0"

    now = 105.0
    app.run()
    assert app.text[0].value == "50"

    app.button(key="route_pause").click().run()
    now = 110.0
    app.run()
    assert app.text[0].value == "50"
    app.button(key="route_Bước tiếp →").click().run()
    assert app.text[0].value == "51"

    app.button(key="route_play").click().run()
    now = 120.0
    app.run()
    assert not app.exception
    assert app.text[0].value == "100"
    assert app.session_state["route_started"] is None
