from __future__ import annotations

import socket
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _guess_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    bridge_host: str = Field(default="0.0.0.0", alias="BRIDGE_HOST")
    bridge_port: int = Field(default=8765, alias="BRIDGE_PORT")
    bridge_public_host: str | None = Field(default=None, alias="BRIDGE_PUBLIC_HOST")
    bridge_token: str = Field(default="stackchan-hermes-dev", alias="BRIDGE_TOKEN")

    hermes_profile: str = Field(default="peterparker", alias="HERMES_PROFILE")
    hermes_backend: str = Field(default="hermes", alias="HERMES_BACKEND")
    api_server_url: str = Field(default="http://127.0.0.1:8642", alias="API_SERVER_URL")
    api_server_key: str = Field(default="", alias="API_SERVER_KEY")
    webhook_url: str = Field(default="http://127.0.0.1:8644", alias="WEBHOOK_URL")
    hermes_reply_language: str = Field(default="yue", alias="HERMES_REPLY_LANGUAGE")
    hermes_use_cantonese_prompt: bool = Field(default=False, alias="HERMES_USE_CANTONESE_PROMPT")
    hermes_voice_session_tag: bool = Field(default=True, alias="HERMES_VOICE_SESSION_TAG")
    hermes_extra_toolsets: str = Field(default="", alias="HERMES_EXTRA_TOOLSETS")
    hermes_thinking_ack: str = Field(
        default="",
        alias="HERMES_THINKING_ACK",
    )
    hermes_thinking_delay_s: float = Field(
        default=5.0,
        alias="HERMES_THINKING_DELAY_S",
    )
    post_response_cooldown_s: float = Field(
        default=3.0,
        alias="POST_RESPONSE_COOLDOWN_S",
    )
    hermes_api_conversation: str = Field(
        default="stackchan-voice",
        alias="HERMES_API_CONVERSATION",
    )
    enable_voice_intents: bool = Field(default=False, alias="ENABLE_VOICE_INTENTS")

    asr_backend: str = Field(default="mock", alias="ASR_BACKEND")
    asr_whisper_language: str = Field(default="zh", alias="ASR_WHISPER_LANGUAGE")
    asr_whisper_model: str = Field(default="small", alias="ASR_WHISPER_MODEL")
    asr_whisper_initial_prompt: str = Field(
        default="廣東話口語。你叫咩名。你好。今日天氣點呀。",
        alias="ASR_WHISPER_INITIAL_PROMPT",
    )
    groq_api_key: str = Field(default="", alias="GROQ_API_KEY")
    groq_whisper_url: str = Field(
        default="https://api.groq.com/openai/v1",
        alias="GROQ_WHISPER_URL",
    )
    groq_whisper_model: str = Field(
        default="whisper-large-v3",
        alias="GROQ_WHISPER_MODEL",
    )
    track_max_hz: float = Field(default=15.0, alias="TRACK_MAX_HZ")
    track_default_speed: int = Field(default=300, alias="TRACK_DEFAULT_SPEED")
    tts_backend: str = Field(default="edge", alias="TTS_BACKEND")
    tts_voice: str = Field(default="zh-HK-HiuGaaiNeural", alias="TTS_VOICE")
    tts_language: str = Field(default="zh-HK", alias="TTS_LANGUAGE")

    internal_api_key: str = Field(default="", alias="INTERNAL_API_KEY")

    mock_hermes_response: str = Field(
        default="Hello from Hermes overlay.",
        alias="MOCK_HERMES_RESPONSE",
    )

    opus_sample_rate: int = 16000
    opus_channels: int = 1
    opus_frame_duration_ms: int = 60
    auto_endpoint_silence_ms: int = Field(default=1200, alias="AUTO_ENDPOINT_SILENCE_MS")

    @property
    def public_host(self) -> str:
        return self.bridge_public_host or _guess_lan_ip()

    @property
    def ota_url(self) -> str:
        return f"http://{self.public_host}:{self.bridge_port}/xiaozhi/ota/"

    @property
    def websocket_url(self) -> str:
        return f"ws://{self.public_host}:{self.bridge_port}/xiaozhi/v1/"


@lru_cache
def get_settings() -> Settings:
    return Settings()
