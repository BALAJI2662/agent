"""Capture and review a complete DailyMattr episode through the Android player."""
import json
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

from PIL import Image

from agent import ROOT


class PlaybackError(RuntimeError):
    pass


@dataclass(frozen=True)
class Player:
    title: str
    position: int
    duration: int
    seek: tuple


def player(phone, kind):
    for attempt in range(3):
        try:
            return read_player(phone, kind)
        except PlaybackError:
            if attempt == 2:
                raise
            time.sleep(.35)


def read_player(phone, kind):
    nodes = phone.nodes()
    episode = next((i for i, (label, _, _) in enumerate(nodes)
                    if re.match(r'^Episode \d+', label)), None)
    if episode is None:
        raise PlaybackError('Player or episode label is missing')
    title = next(label for label, _, _ in reversed(nodes[:episode]) if label)
    times = [(label, box) for label, box, _ in nodes[episode:]
             if re.fullmatch(r'\d+(?::[0-5]\d){1,2}', label)]
    if len(times) != 2:
        raise PlaybackError('Playback timers are unavailable')

    def seconds(clock):
        return sum(int(part) * 60**i for i, part in enumerate(reversed(clock.split(':'))))

    (elapsed, box), (total, _) = times
    duration = seconds(total)
    if duration == 0:
        raise PlaybackError('Episode duration is unavailable')
    # The Qix bar sits between the timers. The Trax bar sits above them.
    seek = (round(phone.w * .139), round((box[1] + box[3]) / 2)) if kind == 'Qix' else (
        round(phone.w * .114), box[1] - round(phone.h * .024))
    return Player(title, seconds(elapsed), duration, seek)


def pause_or_resume(phone, kind):
    phone.check()
    if kind == 'Qix':
        phone.d.click(round(phone.w * .5), round(phone.h * .5))
        return
    controls = [box for label, box, click in phone.nodes()
                if click and not label and .30 * phone.w < box[0] < .37 * phone.w
                and .60 * phone.h < box[1] < .80 * phone.h]
    if len(controls) != 1:
        raise PlaybackError('Could not identify the Trax playback button')
    phone.tap(controls[0], .3)


def review_playback(phone, kind, title, directory):
    """Return the transcript and visual samples only after verifying full playback."""
    bundled = ROOT / 'tools/scrcpy-win64-v5.1/scrcpy.exe'
    scrcpy = str(bundled) if bundled.exists() else shutil.which('scrcpy')
    if not scrcpy or not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
        raise PlaybackError('Full playback needs scrcpy, ffmpeg and ffprobe')
    directory = Path(directory)
    initial = player(phone, kind)
    if initial.title != title:
        raise PlaybackError('Episode changed before playback')
    muted = kind == 'Qix' and phone.d(description='Unmute video').exists
    if muted:
        phone.d(description='Unmute video').click()
    recording = directory / 'episode.mkv'
    args = [scrcpy, '-s', phone.serial, '--no-control', '--no-playback',
            '--audio-source=playback', '--audio-dup',
            f'--time-limit={initial.duration + 18}', f'--record={recording}']
    args += (['--max-size=880', '--max-fps=12', '--video-bit-rate=1M']
             if kind == 'Qix' else ['--no-video'])
    try:
        with (directory / 'scrcpy.log').open('wb') as output:
            with subprocess.Popen(args, stdout=output, stderr=subprocess.STDOUT,
                                  creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)) as process:
                try:
                    start, end, moved = play_to_end(phone, kind, initial, process, directory)
                    if process.wait(timeout=28) != 0:
                        raise PlaybackError('Episode recording failed')
                finally:
                    if process.poll() is None:
                        process.terminate()
                        process.wait(timeout=8)
        if moved or player(phone, kind).title != title:
            return_to_episode(phone, kind, title)
    finally:
        if muted and phone.d.app_current()['package'] in ('com.dailymattr','com.dridha.dailymattr') and phone.d(description='Mute video').exists:
            phone.d(description='Mute video').click()
    return media_context(recording, kind, initial.duration, start, end, directory)


def play_to_end(phone, kind, initial, process, directory):
    startup = time.monotonic()
    log_path = directory / 'scrcpy.log'
    while b'Recording started' not in log_path.read_bytes():
        if process.poll() is not None or time.monotonic() - startup > 12:
            raise PlaybackError('Could not start the episode recording')
        time.sleep(.25)
    recording_start = time.monotonic()
    state = player(phone, kind)
    if state.title != initial.title:
        raise PlaybackError('Episode changed before restart')
    phone.check()
    phone.d.click(*state.seek)
    started = time.monotonic()
    state = player(phone, kind)
    if state.title != initial.title or state.position > 2:
        raise PlaybackError('Could not restart the selected episode at the beginning')
    previous_position, previous_time = state.position, time.monotonic()
    toggled = False
    while process.poll() is None:
        time.sleep(.55)
        state = player(phone, kind)
        now = time.monotonic()
        changed = state.title != initial.title
        rolled_over = state.position + 3 < previous_position
        near_end = previous_position >= initial.duration - 4
        elapsed = now - started
        if changed or rolled_over:
            if near_end and elapsed >= initial.duration - 2:
                return max(0, started - recording_start - 1), now - recording_start, changed
            raise PlaybackError('Playback changed before reaching the end')
        if state.position - previous_position > now - previous_time + 3:
            raise PlaybackError('Playback skipped part of the episode')
        if state.position >= initial.duration and elapsed >= initial.duration - 2:
            return max(0, started - recording_start - 1), now - recording_start, False
        if elapsed > 2.5 and state.position <= 1 and not toggled:
            pause_or_resume(phone, kind)
            toggled = True
        previous_position, previous_time = state.position, now
    raise PlaybackError('Could not verify playback through the end')


def return_to_episode(phone, kind, title):
    if player(phone, kind).title == title:
        return
    if kind == 'Qix':
        phone.d.swipe(.47, .25, .47, .76, .28)
    else:
        next_buttons = [box for label, box, click in phone.nodes()
                        if click and not label and .64 * phone.w < box[0] < .77 * phone.w
                        and .60 * phone.h < box[1] < .80 * phone.h]
        if len(next_buttons) != 1:
            raise PlaybackError('Could not return to the reviewed episode')
        phone.tap(next_buttons[0], .3)
    time.sleep(1.0)
    if player(phone, kind).title != title:
        raise PlaybackError('Could not confirm the reviewed episode after playback')


model_lock = Lock()
speech_model = None


def transcribe(audio):
    global speech_model
    from faster_whisper import WhisperModel

    with model_lock:
        if speech_model is None:
            speech_model = WhisperModel('base', device='cpu', compute_type='int8',
                                       local_files_only=True)
    segments, _ = speech_model.transcribe(str(audio), beam_size=3, vad_filter=True)
    transcript = '\n'.join(f'{segment.start:.1f}s {segment.text.strip()}' for segment in segments)
    if not transcript.strip():
        raise PlaybackError('No speech could be transcribed from the episode')
    return transcript


def media_context(recording, kind, duration, start, end, directory):
    info = subprocess.run(['ffprobe', '-v', 'error', '-show_format', '-show_streams',
                           '-of', 'json', str(recording)], capture_output=True, check=True, timeout=30)
    info = json.loads(info.stdout)
    if float(info['format']['duration']) < duration - 2:
        raise PlaybackError('The recording is shorter than the episode')
    streams = {stream['codec_type'] for stream in info['streams']}
    if 'audio' not in streams or (kind == 'Qix' and 'video' not in streams):
        raise PlaybackError('The recording is missing required playback streams')
    trim = ['-ss', str(start), '-i', str(recording), '-t', str(end - start)]
    audio = directory / 'speech.wav'
    subprocess.run(['ffmpeg', '-v', 'error', *trim, '-vn', '-ac', '1', '-ar', '16000',
                    str(audio)], check=True, timeout=90)
    transcript = transcribe(audio)
    return transcript, frame_sheets(trim, duration, directory) if kind == 'Qix' else []


def frame_sheets(trim, duration, directory):
    # Sample frames throughout the recording. Crop out the device status bar.
    interval = max(4, duration / 36)
    pattern = directory / 'frame-%03d.jpg'
    subprocess.run(['ffmpeg', '-v', 'error', *trim, '-an', '-vf',
                    f'fps=1/{interval:.2f}:start_time=0,crop=iw:ih*0.965:0:ih*0.035,scale=270:-2',
                    str(pattern)], check=True, timeout=120)
    frames = sorted(directory.glob('frame-*.jpg'))
    if len(frames) < 2:
        raise PlaybackError('Could not review Qix frames across the episode')
    ending = directory / 'ending.jpg'
    subprocess.run(['ffmpeg', '-v', 'error', *trim, '-ss', str(max(0, duration - 2)),
                    '-an', '-vf', 'crop=iw:ih*0.965:0:ih*0.035,scale=270:-2',
                    '-frames:v', '1', str(ending)], check=True, timeout=60)
    if ending.exists():
        frames.append(ending)
    sheets = []
    for offset in range(0, len(frames), 12):
        group = frames[offset:offset+12]
        with Image.open(group[0]) as sample:
            width, height = sample.size
        sheet = Image.new('RGB', (width * 4, height * ((len(group) + 3) // 4)))
        for i, frame in enumerate(group):
            with Image.open(frame) as image:
                sheet.paste(image, ((i % 4) * width, (i // 4) * height))
        path = directory / f'frames-{offset}.jpg'
        sheet.save(path)
        sheets.append(path)
    return sheets
