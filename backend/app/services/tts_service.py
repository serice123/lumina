"""语音合成：调用硅基流动 TTS，本地缓存生成结果；失败时返回静音占位（可关闭）。"""

from __future__ import annotations

import hashlib
import wave
from pathlib import Path

from app.core.config import settings

AUDIO_CACHE = Path("data/audio_cache")
_MP3_HEADER = bytes.fromhex("49443303000000000000")


def audio_cache_dir() -> Path:
    path = AUDIO_CACHE
    path.mkdir(parents=True, exist_ok=True)
    return path


def _filename(text: str, word_id: int | None = None) -> str:
    if word_id is not None:
        return str(int(word_id)) + ".mp3"
    digest = hashlib.md5(text.encode("utf-8")).hexdigest()
    return digest + ".mp3"


def _silent_mp3(path: Path, seconds: float = 1.0) -> None:
    """写一个静音 MPEG 帧序列，作为远端不可用时的兜底。"""
    frame = bytes([0xFF, 0xFB, 0x90, 0x00]) + bytes(413)
    with path.open("wb") as handle:
        handle.write(_MP3_HEADER)
        for _ in range(max(1, int(seconds * 38))):
            handle.write(frame)


def _silent_wav(path: Path, seconds: float = 1.0) -> None:
    rate = 24000
    frames = bytes(2 * rate * max(1, int(seconds)))
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(frames)


def _remote_speech(text: str, voice: str | None = None) -> bytes | None:
    """请求硅基流动 /audio/speech，成功返回 MP3 字节。"""
    if not settings.siliconflow_api_key:
        return None
    model = settings.tts_model
    payload = {
        "model": model,
        "input": text,
        "voice": voice or settings.tts_voice or f"{model}:anna",
        "response_format": "mp3",
    }
    try:
        import httpx

        response = httpx.post(
            settings.siliconflow_base_url.rstrip("/") + "/audio/speech",
            headers={
                "Authorization": f"Bearer {settings.siliconflow_api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=float(settings.tts_timeout),
        )
        if response.status_code == 200 and len(response.content) > 1024:
            return response.content
    except Exception:
        return None
    return None


def synthesize_audio(
    text: str,
    *,
    word_id: int | None = None,
    voice: str | None = None,
    allow_placeholder: bool = True,
) -> str:
    """生成/复用语音缓存，返回文件路径；allow_placeholder=False 时失败直接抛错。"""
    value = (text or "").strip()
    if not value:
        raise ValueError("文本不能为空")
    target = audio_cache_dir() / _filename(value, word_id)
    if target.exists() and target.stat().st_size > 1024:
        return str(target.as_posix())
    payload = _remote_speech(value, voice)
    if payload:
        target.write_bytes(payload)
        return str(target.as_posix())
    if not allow_placeholder:
        raise RuntimeError("语音合成服务不可用")
    _silent_mp3(target)
    return str(target.as_posix())


def placeholder_audio(text: str = "placeholder") -> str:
    path = audio_cache_dir() / (hashlib.md5(text.encode("utf-8")).hexdigest() + ".wav")
    if not path.exists():
        _silent_wav(path)
    return str(path.as_posix())


def audio_url(audio_path: str | None) -> str | None:
    if not audio_path:
        return None
    return "/api/audio/" + Path(audio_path).name
