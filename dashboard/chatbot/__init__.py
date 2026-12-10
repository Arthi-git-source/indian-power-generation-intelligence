"""AI Assistant add-on for the Indian Power Intelligence dashboard.

Self-contained: it only READS the existing data/processed/*.csv files and adds
the /api/chat routes. It does not modify any existing dashboard behaviour.
"""
from .routes import register_chatbot  # noqa: F401
