"""Uvicorn import target for the loopback-only local API."""

from backend.api.app import create_app
from computer_vision.detection.demo_profile import load_food_demo_detector

app = create_app(detector=load_food_demo_detector())
