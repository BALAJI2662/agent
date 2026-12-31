"""Resume the Pix workflow on one connected phone."""
import argparse
from datetime import date, datetime
import json
from pathlib import Path

import adbutils

from agent import DATA, Phone, key, require
from drafts import find_codex
from pix_recent import catalogue
from prepare_pix_batch import direct, persist_catalogue, prepare, read_catalogue


def get_catalogue(phone, log, today, folder, depth, rescan):
    if (folder / 'catalogue.json').exists() and not rescan:
        return read_catalogue(folder)
    recent = []
    if not rescan:
        cached = sorted(DATA.glob('*/catalogue.json'), key=lambda p: p.stat().st_mtime, reverse=True)
        for entry in cached:
            try:
                rows = json.loads(entry.read_text(encoding='utf8'))
                if any(row['date'] == today.isoformat() for row in rows):
                    recent = read_catalogue(entry.parent)
                    break
            except (OSError, ValueError, KeyError):
                continue
    if not recent:
        return persist_catalogue(catalogue(phone, log, 40, today, scan_depth=depth), folder)

    fresh = catalogue(phone, log, 40, today, scan_depth=6,
                      topics=('For You', 'Top Stories'), rewind_limit=12)
    merged = {key(card.title): card for card in fresh}
    for card in recent:
        merged.setdefault(key(card.title), card)
    return persist_catalogue(list(merged.values()), folder)


def run(args):
    find_codex()
    devices = adbutils.adb.device_list()
    require(len(devices) == 1, 'Connect one unlocked Android phone and open DailyMattr Home.')
    phone = Phone(devices[0].serial)
    log = phone.profile()
    today = date.fromisoformat(phone.d.shell('date +%Y-%m-%d').output.strip())
    print(f'Signed in as {log.name} on {log.device}', flush=True)
    label = ''.join(ch for ch in log.name if ch.isalnum() or ch in '-_') or 'Account'
    folder = DATA / f'{label}_{log.account[:8]}_{today}_pix'
    if args.new_run:
        folder = folder.with_name(folder.name + '_' + datetime.now().strftime('%H%M%S%f'))
    if args.resume_folder:
        folder = Path(args.resume_folder).resolve()
        require(folder.parent == DATA.resolve(), 'The resume folder must sit directly inside reports.')
        state_file = folder / 'execution.json'
        require(state_file.is_file(), 'The resume folder has no saved execution.')
        state = json.loads(state_file.read_text(encoding='utf8'))
        require(state['account'] == log.account, 'The resume folder belongs to a different account.')
        require(state['started'][:10] == today.isoformat(), 'Start a current-day run instead.')
    folder.mkdir(exist_ok=True)
    cards = get_catalogue(phone, log, today, folder, args.depth, args.rescan)
    if args.apply:
        direct(phone, log, folder, args.count, cards, args.depth, fast=True)
        export = DATA / f'{log.device}_{log.account[:8]}.xlsx'
        if export.exists():
            print('Individual activity workbook', export)
        print('Run folder', folder)
    else:
        prepare(phone, log, folder, today, args.count, cards)
        print('Draft folder', folder)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Carry out direct engagement')
    parser.add_argument('--count', type=int, default=40)
    parser.add_argument('--depth', type=int, default=12)
    parser.add_argument('--rescan', action='store_true')
    location = parser.add_mutually_exclusive_group()
    location.add_argument('--new-run', action='store_true')
    location.add_argument('--resume-folder')
    options = parser.parse_args()
    require(options.count>0 and options.depth>0, 'Use positive counts.')
    run(options)
