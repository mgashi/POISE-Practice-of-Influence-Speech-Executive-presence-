"""Fallback API for ``POISE_SERVE_MODE=gradio`` (plain ``demo.launch()``, no FastAPI).

Exposes the same operations as the REST routes as Gradio API endpoints, callable with
``gradio_client``: start_session, text_turn, get_session, debrief.
"""

from __future__ import annotations

from typing import Any

import gradio as gr
from gradio.events import api as gradio_api

from poise.core.models import Pillar
from poise.core.service import PoiseService


def register_gradio_api(demo: gr.Blocks, service: PoiseService) -> None:
    def start_session(pillar: str, scenario_id: str) -> dict[str, Any]:
        """Start a session. scenario_id is a role ID (negotiation) or drill ID."""
        p = Pillar(pillar)
        if p == Pillar.NEGOTIATION:
            view = service.start(p, role_id=scenario_id)
        else:
            view = service.start(p, drill_id=scenario_id)
        return view.model_dump(mode="json")

    def text_turn(session_id: str, text: str) -> dict[str, Any]:
        """Send a text answer and get the updated public session."""
        return service.submit_text(session_id, text).model_dump(mode="json")

    def get_session(session_id: str) -> dict[str, Any]:
        """Get the public view of a session."""
        return service.view(session_id).model_dump(mode="json")

    def debrief(session_id: str) -> dict[str, Any]:
        """Finish a session and get metrics plus the coach's debrief."""
        return service.finish(session_id).model_dump(mode="json")

    with demo:
        gradio_api(start_session, api_name="start_session")
        gradio_api(text_turn, api_name="text_turn")
        gradio_api(get_session, api_name="get_session")
        gradio_api(debrief, api_name="debrief")
