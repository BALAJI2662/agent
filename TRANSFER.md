# Continue DailyMattr on another Windows PC

Extract the whole ZIP into one folder. Keep `reports/history.sqlite` and the `reports` folder with the code. The database carries across the previous activity log, account identifiers and reply history. The report images and workbooks travel with it.

## One-time setup

1. Install Python 3.11 and run `Setup.cmd` in the extracted project. This creates a fresh `.venv` and installs `requirements.txt`.
2. Sign in to Codex on the new PC. The agent needs a signed-in Codex CLI with image support to draft comments and read dates. Open the extracted folder in Codex Desktop or ensure `codex` is on `PATH`. Set `DAILYMATTR_CODEX_CLI` to a specific executable path if you use a separate installation.
3. Connect the Android phone and authorize debugging on the new PC. For USB debugging, accept the phone’s authorization prompt. For wireless debugging, pair and connect again with the phone’s current addresses. The project includes the Windows ADB supplied with scrcpy in `tools/scrcpy-win64-v5.1`.
4. Unlock the phone, sign in to the intended DailyMattr account and leave the app on Home.

## Run the Pix agent

- Run `Continue.cmd` for direct Pix engagement. The default is 40 verified interactions for the account, starting with today’s Pix, then yesterday’s, with older posts considered if needed. The agent verifies the signed-in profile and applies the existing reaction checks. Launch this mode when you want actions posted directly.
- Run `Start.cmd` for review before each action.
- `Continue.cmd --count 40 --rescan` refreshes the full catalogue. Rerunning the default launcher on the same account and date resumes its saved count. Use `--new-run` only when you intend to start a separate batch on that day.
- A saved in-progress run from the earlier workflow can be resumed with `Continue.cmd --resume-folder reports/FOLDER`, using the run folder with `execution.json`. The launcher checks its account and date before using it.

The agent prints the path to the individual activity workbook under `reports`. It includes posted comments, reply targets and the available screenshots. Historical final workbooks are in `outputs` and `reports`. To regenerate the formatted final Pix report in Codex Desktop, open this folder and ask Codex to export the named run folder with `export_pix_batch.py`, `reports/Bharani_draft/pix_results.mjs` and `verify_pix_workbook.py`. The Node builder uses the bundled Spreadsheets runtime. Regenerate report JSON on the new PC when building from old evidence because generated JSON can carry the original PC’s absolute paths.

Qix and Trax playback also require `ffmpeg` and `ffprobe` on `PATH` and the local faster-whisper base model. The setup steps for those optional feeds are in [README.md](README.md).

## Keep the working copy together

The ZIP includes the project code, existing Excel files, source workbooks, evidence, saved catalogues and a database snapshot. Python environments, Node runtime links, duplicate ZIPs and temporary or regenerable build files are excluded. Codex credentials and Android pairing keys stay on their original machines.

The screenshots and history contain account names and activity. Transfer the archive privately. Keep one active project copy at a time, or copy the updated `reports` folder back before switching machines so the history stays current.
