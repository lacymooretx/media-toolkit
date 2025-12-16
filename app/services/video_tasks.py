"""
Video/Audio processing Celery tasks.

Supports: audio extraction, video splitting, video compression.
Uses FFmpeg for all operations.
"""

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

from celery import current_task

from app.services.storage import storage_service
from app.worker import celery_app


# Supported audio formats for extraction
AUDIO_FORMATS = {
    "mp3": {"codec": "libmp3lame", "ext": "mp3", "mime": "audio/mpeg"},
    "aac": {"codec": "aac", "ext": "aac", "mime": "audio/aac"},
    "wav": {"codec": "pcm_s16le", "ext": "wav", "mime": "audio/wav"},
    "flac": {"codec": "flac", "ext": "flac", "mime": "audio/flac"},
    "ogg": {"codec": "libvorbis", "ext": "ogg", "mime": "audio/ogg"},
}

# Video compression presets
COMPRESSION_PRESETS = {
    "ultrafast": {"preset": "ultrafast", "crf": 28},
    "fast": {"preset": "fast", "crf": 26},
    "medium": {"preset": "medium", "crf": 23},
    "slow": {"preset": "slow", "crf": 20},
    "veryslow": {"preset": "veryslow", "crf": 18},
}


def update_progress(stage: str, progress: int, **kwargs):
    """Update task progress for WebSocket clients."""
    current_task.update_state(
        state="PROGRESS",
        meta={"stage": stage, "progress": progress, **kwargs},
    )


def get_video_duration(file_path: str) -> float:
    """Get video duration in seconds using ffprobe."""
    cmd = [
        "ffprobe",
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        file_path,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {result.stderr}")

    data = json.loads(result.stdout)
    return float(data["format"]["duration"])


def get_video_info(file_path: str) -> dict:
    """Get video metadata using ffprobe."""
    cmd = [
        "ffprobe",
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        file_path,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {result.stderr}")

    data = json.loads(result.stdout)

    # Extract relevant info
    format_info = data.get("format", {})
    streams = data.get("streams", [])

    video_stream = next((s for s in streams if s["codec_type"] == "video"), None)
    audio_stream = next((s for s in streams if s["codec_type"] == "audio"), None)

    info = {
        "duration": float(format_info.get("duration", 0)),
        "size": int(format_info.get("size", 0)),
        "bit_rate": int(format_info.get("bit_rate", 0)),
        "format_name": format_info.get("format_name"),
    }

    if video_stream:
        info["video"] = {
            "codec": video_stream.get("codec_name"),
            "width": video_stream.get("width"),
            "height": video_stream.get("height"),
            "fps": eval(video_stream.get("r_frame_rate", "0/1")),
        }

    if audio_stream:
        info["audio"] = {
            "codec": audio_stream.get("codec_name"),
            "sample_rate": int(audio_stream.get("sample_rate", 0)),
            "channels": audio_stream.get("channels"),
        }

    return info


def run_ffmpeg_with_progress(cmd: list, duration: float, stage: str):
    """Run FFmpeg command and report progress."""
    # Add progress output
    cmd_with_progress = cmd + ["-progress", "pipe:1", "-nostats"]

    process = subprocess.Popen(
        cmd_with_progress,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        universal_newlines=True,
    )

    time_pattern = re.compile(r"out_time_ms=(\d+)")

    while True:
        line = process.stdout.readline()
        if not line and process.poll() is not None:
            break

        match = time_pattern.search(line)
        if match:
            time_ms = int(match.group(1))
            time_sec = time_ms / 1_000_000
            progress = min(95, int((time_sec / duration) * 100))
            update_progress(stage, progress, current_time=time_sec, duration=duration)

    return_code = process.wait()
    if return_code != 0:
        stderr = process.stderr.read()
        raise RuntimeError(f"FFmpeg failed: {stderr}")


@celery_app.task(bind=True, name="video.extract_audio")
def extract_audio_task(
    self,
    source_key: str,
    target_key: str,
    audio_format: str,
    bitrate: str = "192k",
) -> dict:
    """
    Extract audio from video file.

    Args:
        source_key: S3 key of source video
        target_key: S3 key for output audio
        audio_format: Output format (mp3, aac, wav, flac, ogg)
        bitrate: Audio bitrate (e.g., "128k", "192k", "320k")

    Returns:
        Dict with success status and output info
    """
    import asyncio

    async def _extract():
        update_progress("downloading", 5)

        # Download source video
        data = await storage_service.download_file(source_key)

        with tempfile.TemporaryDirectory() as tmpdir:
            input_path = Path(tmpdir) / "input"
            output_path = Path(tmpdir) / f"output.{AUDIO_FORMATS[audio_format]['ext']}"

            # Write input file
            input_path.write_bytes(data)
            update_progress("processing", 10)

            # Get duration for progress
            duration = get_video_duration(str(input_path))

            # Build FFmpeg command
            cmd = [
                "ffmpeg",
                "-i", str(input_path),
                "-vn",  # No video
                "-acodec", AUDIO_FORMATS[audio_format]["codec"],
                "-b:a", bitrate,
                "-y",  # Overwrite
                str(output_path),
            ]

            # Run with progress
            run_ffmpeg_with_progress(cmd, duration, "extracting")

            update_progress("uploading", 95)

            # Upload result
            output_data = output_path.read_bytes()
            await storage_service.upload_file(
                key=target_key,
                data=output_data,
                content_type=AUDIO_FORMATS[audio_format]["mime"],
            )

            update_progress("complete", 100)

            return {
                "success": True,
                "target_key": target_key,
                "format": audio_format,
                "output_size": len(output_data),
                "duration": duration,
            }

    return asyncio.get_event_loop().run_until_complete(_extract())


@celery_app.task(bind=True, name="video.split")
def split_video_task(
    self,
    source_key: str,
    target_key_prefix: str,
    num_parts: int,
) -> dict:
    """
    Split video into equal parts.

    Args:
        source_key: S3 key of source video
        target_key_prefix: Prefix for output files
        num_parts: Number of parts to split into

    Returns:
        Dict with success status and list of output files
    """
    import asyncio

    async def _split():
        update_progress("downloading", 5)

        # Download source video
        data = await storage_service.download_file(source_key)

        with tempfile.TemporaryDirectory() as tmpdir:
            input_path = Path(tmpdir) / "input.mp4"
            input_path.write_bytes(data)

            update_progress("analyzing", 10)

            # Get video info
            info = get_video_info(str(input_path))
            duration = info["duration"]
            segment_duration = duration / num_parts

            outputs = []

            for i in range(num_parts):
                start_time = i * segment_duration
                part_num = i + 1

                output_path = Path(tmpdir) / f"part_{part_num}.mp4"
                output_key = f"{target_key_prefix}part_{part_num}.mp4"

                update_progress(
                    "splitting",
                    10 + int((i / num_parts) * 80),
                    current_part=part_num,
                    total_parts=num_parts,
                )

                # Build FFmpeg command
                cmd = [
                    "ffmpeg",
                    "-i", str(input_path),
                    "-ss", str(start_time),
                    "-t", str(segment_duration),
                    "-c", "copy",  # Copy without re-encoding for speed
                    "-avoid_negative_ts", "make_zero",
                    "-y",
                    str(output_path),
                ]

                subprocess.run(cmd, capture_output=True, check=True)

                # Upload part
                output_data = output_path.read_bytes()
                await storage_service.upload_file(
                    key=output_key,
                    data=output_data,
                    content_type="video/mp4",
                )

                outputs.append({
                    "key": output_key,
                    "part": part_num,
                    "start_time": start_time,
                    "duration": segment_duration,
                    "size": len(output_data),
                })

            update_progress("complete", 100)

            return {
                "success": True,
                "source_duration": duration,
                "num_parts": num_parts,
                "segment_duration": segment_duration,
                "outputs": outputs,
            }

    return asyncio.get_event_loop().run_until_complete(_split())


@celery_app.task(bind=True, name="video.compress")
def compress_video_task(
    self,
    source_key: str,
    target_key: str,
    preset: str = "medium",
    target_size_mb: int | None = None,
    max_width: int | None = None,
    max_height: int | None = None,
) -> dict:
    """
    Compress video with quality/size options.

    Args:
        source_key: S3 key of source video
        target_key: S3 key for output video
        preset: Compression preset (ultrafast, fast, medium, slow, veryslow)
        target_size_mb: Target file size in MB (optional, overrides preset CRF)
        max_width: Maximum width (maintains aspect ratio)
        max_height: Maximum height (maintains aspect ratio)

    Returns:
        Dict with success status and output info
    """
    import asyncio

    async def _compress():
        update_progress("downloading", 5)

        # Download source video
        data = await storage_service.download_file(source_key)
        original_size = len(data)

        with tempfile.TemporaryDirectory() as tmpdir:
            input_path = Path(tmpdir) / "input.mp4"
            output_path = Path(tmpdir) / "output.mp4"
            input_path.write_bytes(data)

            update_progress("analyzing", 10)

            # Get video info
            info = get_video_info(str(input_path))
            duration = info["duration"]

            # Build FFmpeg command
            preset_config = COMPRESSION_PRESETS.get(preset, COMPRESSION_PRESETS["medium"])

            cmd = [
                "ffmpeg",
                "-i", str(input_path),
                "-c:v", "libx264",
                "-preset", preset_config["preset"],
            ]

            # Calculate bitrate if target size specified
            if target_size_mb:
                # Target bitrate = (target_size * 8) / duration - audio_bitrate
                target_bits = target_size_mb * 8 * 1024 * 1024
                audio_bitrate = 128 * 1024  # 128kbps for audio
                video_bitrate = int((target_bits / duration) - audio_bitrate)
                video_bitrate = max(video_bitrate, 100000)  # Min 100kbps
                cmd.extend(["-b:v", str(video_bitrate)])
            else:
                cmd.extend(["-crf", str(preset_config["crf"])])

            # Handle resolution scaling
            if max_width or max_height:
                scale_w = max_width or -2
                scale_h = max_height or -2
                cmd.extend(["-vf", f"scale={scale_w}:{scale_h}"])

            # Audio settings
            cmd.extend([
                "-c:a", "aac",
                "-b:a", "128k",
                "-y",
                str(output_path),
            ])

            # Run with progress
            run_ffmpeg_with_progress(cmd, duration, "compressing")

            update_progress("uploading", 95)

            # Upload result
            output_data = output_path.read_bytes()
            await storage_service.upload_file(
                key=target_key,
                data=output_data,
                content_type="video/mp4",
            )

            output_size = len(output_data)
            compression_ratio = original_size / output_size if output_size > 0 else 0

            update_progress("complete", 100)

            return {
                "success": True,
                "target_key": target_key,
                "original_size": original_size,
                "output_size": output_size,
                "compression_ratio": round(compression_ratio, 2),
                "duration": duration,
                "preset": preset,
            }

    return asyncio.get_event_loop().run_until_complete(_compress())


@celery_app.task(bind=True, name="video.info")
def get_video_info_task(
    self,
    source_key: str,
) -> dict:
    """
    Get video metadata.

    Args:
        source_key: S3 key of source video

    Returns:
        Dict with video metadata
    """
    import asyncio

    async def _info():
        update_progress("downloading", 20)

        # Download source video
        data = await storage_service.download_file(source_key)

        with tempfile.TemporaryDirectory() as tmpdir:
            input_path = Path(tmpdir) / "input"
            input_path.write_bytes(data)

            update_progress("analyzing", 60)

            info = get_video_info(str(input_path))

            update_progress("complete", 100)

            return {
                "success": True,
                "source_key": source_key,
                "file_size": len(data),
                **info,
            }

    return asyncio.get_event_loop().run_until_complete(_info())
