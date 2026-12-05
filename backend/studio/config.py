import os
from dotenv import load_dotenv

load_dotenv()

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "mock")

# IMAGE: pillow(기본 카드 레이아웃) | gemini(Nano Banana 이미지 생성)
IMAGE_PROVIDER = os.getenv("IMAGE_PROVIDER", "pillow")
GEMINI_IMAGE_MODEL = os.getenv("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image")

# TTS: edge(기본) | typecast
TTS_PROVIDER = os.getenv("TTS_PROVIDER", "edge")

TYPECAST_API_KEY = os.getenv("TYPECAST_API_KEY", "")
TYPECAST_VOICE_ID = os.getenv("TYPECAST_VOICE_ID", "")

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STORAGE_DIR = os.path.join(BASE_DIR, "storage")
OUTPUT_DIR = os.path.join(STORAGE_DIR, "outputs")
RULES_DIR = os.path.join(STORAGE_DIR, "rules")
CHANNELS_DIR = os.path.join(STORAGE_DIR, "channels")
TEMPLATES_DIR = os.path.join(STORAGE_DIR, "templates")
