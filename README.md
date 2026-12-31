# DailyMattr assistant

For a copy of the project on a new PC, start with [TRANSFER.md](TRANSFER.md). The Windows launcher **Continue.cmd** runs the current direct Pix workflow after setup. **Start.cmd** opens the interactive approval workflow.

Connect Android over USB debugging or pair and connect through Wireless debugging using ADB. Accept the device prompt. Unlock each phone and leave DailyMattr signed in on Home. Start **Start.cmd**. After a run, change accounts yourself on the phone, return to Home and type **r** to scan again. No passwords are stored.

The default run is Pix with a goal of 40 verified interactions per account. Each confirmed like, top-level comment or reply counts as one interaction. A post approved for a like and a comment can count twice. The agent uses the phone’s date to review today's posts first, yesterday's next, then older posts if needed. Within a date it gives uncovered posts priority across accounts and varies the actions and tone. Use `./Start.cmd --count 40` to set the Pix goal or `./Start.cmd --feeds Qix Trax --episode-count 5` to review episodes.

Each proposed action displays the account, phone, title, publication date when available, screenshot path, like decision and exact text. A reply also shows the existing author and comment it will answer. Type **YES** for that post only, **s** to skip or Enter to stop that phone. Leave the phone untouched during review. An expired or changed post needs a fresh review.

Before drafting, the agent restarts each Qix video or Trax episode at the beginning and verifies playback through the end. It transcribes the audio locally and samples Qix frames throughout the video. The signed-in Codex CLI receives the transcript and relevant images to draft a comment. Pix drafts use the visible post, including available slides, and use the parent comment for a threaded reply. If full playback or transcription fails, the agent skips that episode. Keep the phone on the player during playback.

The agent uses the on-screen phone number to derive a local account key. Keep the private reports folder, including history.sqlite and screenshot files, to preserve account preferences, duplicate checks and Excel evidence.

Pix scans across topics. If the current account has already reacted to a post, the agent skips that post for the account. Before drafting and again before acting, it checks the heart, activity log and comments, including replies the app makes visible. Other accounts can still participate there. A reply requires the app to confirm its destination. The activity workbook records its parent author and text. Pix posts with unverifiable publication dates are excluded from the dated run.

Qix and Trax retain their existing episode selection and duplicate checks. If eligible posts run out, the agent reports the shortfall. Pending entries need a manual check before any retry. A verified comment appears with an Edit option. Like verification checks the heart colour. App updates can change these controls.

Setup on another Windows PC requires Python 3.11, ADB, a signed-in Codex CLI with image support and a local environment created with `python -m venv .venv` and `./.venv/Scripts/python -m pip install -r requirements.txt`. Use one running copy of the agent.

For Qix and Trax, the launcher uses the workspace's scrcpy 5.1 or `scrcpy` on PATH. It also needs `ffmpeg` and `ffprobe` on PATH and the faster-whisper base model in the local cache. To cache it once on another PC, run `./.venv/Scripts/python -c "from faster_whisper.utils import download_model; download_model('base')"`.
