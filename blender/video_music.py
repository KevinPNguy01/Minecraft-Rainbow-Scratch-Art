"""Put the music on the recorded tracing video, lined up so a set moment of the song lands on the big map view.

python blender/video_music.py <recorded.mp4> <song> <out_dir>
Writes <out_dir>/scratchmap_tracing_video.mp4 (full quality), _share.mp4 and _preview.mp4.
"""
import json, struct, subprocess, sys

FFMPEG = "C:/Users/kevin/Minecraft/1.18/ffmpeg-5.0.1-essentials_build/bin/ffmpeg.exe"
FPS = 60
SONG_AT_BIG = 133.5        # song time (s) at the zoom into the map
FADE_AFTER_BIG = 4.0       # the fade to black starts this long after the zoom (song 2:17.5)
FADE = 2.5                 # and lasts this long
FADE_IN = 2.0              # the song fades in over the first seconds of the video
AUDIO_LEAD = 0.5           # the music plays this much earlier than the picture timing above

rec, song, out = sys.argv[1:4]
setup = json.load(open("work/video/setup.json", encoding="utf-8"))
with open("work/video/frames.bin", "rb") as fh:
    M = struct.unpack("<i", fh.read(4))[0]
big = setup["bigFrame"] / FPS
fade_at = big + FADE_AFTER_BIG
end = fade_at + FADE
offset = SONG_AT_BIG - big + AUDIO_LEAD
print(f"video {M / FPS:.3f} s, zoom at {big:.3f} s, song starts at {offset:.3f} s, fade {fade_at:.3f}-{end:.3f} s")
assert offset >= 0 and end <= M / FPS + 0.05
vf = f"fade=t=out:st={fade_at:.3f}:d={FADE}"
af = f"afade=t=in:st=0:d={FADE_IN},afade=t=out:st={fade_at:.3f}:d={FADE}"
inp = ["-i", rec, "-ss", f"{offset:.3f}", "-i", song, "-map", "0:v", "-map", "1:a", "-t", f"{end:.3f}"]
enc_a = ["-af", af, "-c:a", "aac", "-b:a", "192k"]
for name, v in [("", ["-vf", vf, "-c:v", "libx264", "-preset", "slow", "-crf", "16"]),
                ("_share", ["-vf", vf, "-c:v", "libx264", "-preset", "slow", "-crf", "23"]),
                ("_preview", ["-vf", vf + ",scale=1280:-2", "-r", "30", "-c:v", "libx264", "-preset", "slow",
                              "-b:v", "1400k", "-maxrate", "1800k", "-bufsize", "3000k"])]:
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", *inp, *v, "-pix_fmt", "yuv420p", *enc_a,
                    "-movflags", "+faststart", f"{out}/scratchmap_tracing_video{name}.mp4"], check=True)
