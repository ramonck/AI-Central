"""Builds the vertical video and the drawing with ffmpeg, and checks the finished file."""
import json
import shutil
import subprocess
import threading

from core import Refused
from script import captions

WIDTH, HEIGHT, RATE = 720, 1280, 30
PAUSE = 0.35  # silence after each narration
turn = threading.Lock()  # one ffmpeg at a time on the whole server: each can use 170 MB
LONGEST = 175  # seconds: YouTube treats up to 3 minutes as a Short


def ready():
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def run(program, *args, cwd):
    """File names are always relative to `cwd` and chosen here, so nothing an AI wrote reaches the command line."""
    if not ready():
        raise Refused("no_ffmpeg", "Install ffmpeg on the server: sudo apt install ffmpeg")
    try:
        with turn:
            p = subprocess.run([program, "-v", "error", *args], cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, timeout=900)
    except subprocess.TimeoutExpired:
        raise Refused("bad_video", "Making the video took too long.") from None
    if p.returncode:
        raise Refused("bad_video", "ffmpeg could not process a file of this post.")
    return p.stdout


def facts(folder, name):
    data = json.loads(run("ffprobe", "-show_format", "-show_streams", "-of", "json", name, cwd=folder))
    return {"seconds": float(data["format"].get("duration") or 0), "size": int(data["format"].get("size") or 0),
            "streams": {s["codec_type"]: s for s in data["streams"]}}


def build_scene(folder, i, text):
    """Picture i.img and voice i.wav become i.mp4, moving slowly and with subtitles."""
    seconds = facts(folder, f"{i}.wav")["seconds"]
    if not 0.3 < seconds < 60:
        raise Refused("bad_video", "A narration came out empty or too long.")
    frames = round((seconds + PAUSE) * RATE)
    zoom = f"1+0.12*on/{frames}" if i % 2 else f"1.12-0.12*on/{frames}"
    # the picture is enlarged before moving, or the slow zoom would tremble
    filters = [f"scale={WIDTH * 2}:{HEIGHT * 2}:force_original_aspect_ratio=increase", f"crop={WIDTH * 2}:{HEIGHT * 2}",
               f"zoompan=z='{zoom}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={WIDTH}x{HEIGHT}:fps={RATE}"]
    for n, (start, end, line) in enumerate(captions(text, seconds)):
        (folder / f"{i}-{n}.txt").write_text(line, "utf-8")
        filters.append(f"drawtext=textfile={i}-{n}.txt:expansion=none:font='Sans\\:bold':fontsize=40:fontcolor=white:borderw=4:bordercolor=black:"
                       f"x=(w-text_w)/2:y=h*0.74:enable='between(t,{start},{end})'")
    run("ffmpeg", "-y", "-i", f"{i}.img", "-i", f"{i}.wav", "-filter_complex",
        f"[0:v]{','.join(filters)},format=yuv420p[v];[1:a]aresample=48000,apad[a]", "-map", "[v]", "-map", "[a]", "-frames:v", str(frames),
        "-t", f"{frames / RATE:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-threads", "2", "-g", str(RATE * 2), "-flags", "+cgop",
        "-c:a", "aac", "-b:a", "128k", "-ac", "1", f"{i}.mp4", cwd=folder)


def build_video(folder, says):
    for i, text in enumerate(says):
        build_scene(folder, i, text)
    (folder / "list.txt").write_text("".join(f"file '{i}.mp4'\n" for i in range(len(says))))
    run("ffmpeg", "-y", "-f", "concat", "-i", "list.txt", "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.5", "-ar", "48000", "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart", "post.mp4", cwd=folder)
    f = facts(folder, "post.mp4")
    if not {"video", "audio"} <= set(f["streams"]) or not 3 <= f["seconds"] <= LONGEST or f["size"] > 60_000_000:
        raise Refused("bad_video", "The finished video did not pass the technical check.")
    return "post.mp4"


def build_drawing(folder):
    """Instagram takes JPEG up to 1440 wide and 4:5."""
    run("ffmpeg", "-y", "-i", "0.img", "-vf", "scale=1080:1350:force_original_aspect_ratio=increase,crop=1080:1350", "-frames:v", "1", "-q:v", "2",
        "post.jpg", cwd=folder)
    if facts(folder, "post.jpg")["size"] > 8_000_000:
        raise Refused("bad_video", "The finished drawing did not pass the technical check.")
    return "post.jpg"


def contact_sheet(folder, count):
    """All pictures in one small image, so checking them costs a single question."""
    columns = min(count, 4)
    inputs = [x for i in range(count) for x in ("-i", f"{i}.img")]
    each = "".join(f"[{i}:v]scale=360:640:force_original_aspect_ratio=decrease,pad=360:640:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuvj420p[p{i}];" for i in range(count))
    joined = "".join(f"[p{i}]" for i in range(count))
    layout = "|".join(f"{(i % columns) * 360}_{(i // columns) * 640}" for i in range(count))
    join = f"{joined}xstack=inputs={count}:layout={layout}:fill=black" if count > 1 else "[p0]null"
    run("ffmpeg", "-y", *inputs, "-filter_complex", each + join, "-frames:v", "1", "-q:v", "4", "sheet.jpg", cwd=folder)
    return (folder / "sheet.jpg").read_bytes()
