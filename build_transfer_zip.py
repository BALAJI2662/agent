"""Build a Windows transfer archive without local environments or credentials."""
import os
from contextlib import closing
from pathlib import Path
import sqlite3
import stat
import tempfile
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

ROOT = Path(__file__).resolve().parent
PREFIX = 'DailyMattr_Project'
EXCLUDED = {'.venv', '.git', '.codex', '__pycache__', 'node_modules'}
REPORT_EXTENSIONS = {'.py', '.mjs', '.md', '.txt', '.json', '.xlsx', '.png', '.jpg', '.jpeg'}
STORED = {'.xlsx', '.png', '.jpg', '.jpeg'}


def ordinary(path):
    attributes = getattr(path.lstat(), 'st_file_attributes', 0)
    return not (path.is_symlink() or attributes & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 1024))


def include(relative):
    if relative.name.startswith(('~$', '.env')) or relative.suffix in {'.tmp', '.zip', '.pyc', '.ndjson'}:
        return False
    if relative.parts[0] == 'reports':
        if relative.parts[:2] == ('reports', 'Combined_Build') and relative.suffix in {'.jpg', '.png'}:
            return False
        return relative.suffix.lower() in REPORT_EXTENSIONS
    if relative.parts[0] == 'outputs':
        return relative.suffix.lower() == '.xlsx'
    return relative.parts[:2] == ('tools', 'scrcpy-win64-v5.1')


def project_files():
    for file in sorted(ROOT.iterdir()):
        if file.is_file() and ordinary(file) and (
            file.name == '.gitignore' or file.suffix.lower() in {'.py', '.cmd', '.md', '.txt', '.png'}
        ):
            yield file, Path(file.name)
    for name in ('reports', 'outputs', 'tools'):
        for base, folders, files in os.walk(ROOT / name, followlinks=False):
            basedir = Path(base)
            folders[:] = sorted(folder for folder in folders
                                if folder not in EXCLUDED and ordinary(basedir / folder))
            for filename in sorted(files):
                file = basedir / filename
                relative = file.relative_to(ROOT)
                if include(relative) and ordinary(file):
                    yield file, relative


def snapshot_database(target):
    source = ROOT / 'reports/history.sqlite'
    if not source.is_file():
        raise FileNotFoundError(source)
    with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as incoming:
        with closing(sqlite3.connect(target)) as backup:
            incoming.backup(backup)
            assert backup.execute('PRAGMA integrity_check').fetchone() == ('ok',)
            return backup.execute('select count(*) from posts').fetchone()[0]


def build():
    final = ROOT / 'outputs/DailyMattr_Complete_Project.zip'
    pending = final.with_suffix('.building')
    files = dict((relative, file) for file, relative in project_files())
    sibling = ROOT.parent / 'dailymattr app like and comments'
    for name in ('akash_30_Posts.xlsx', 'akash_Likes_Comments.xlsx'):
        file = sibling / name
        relative = Path('reports/source_workbooks') / name
        if relative not in files and file.is_file() and ordinary(file):
            files[relative] = file
    with tempfile.TemporaryDirectory() as tmp:
        backup = Path(tmp) / 'history.sqlite'
        count = snapshot_database(backup)
        files[Path('reports/history.sqlite')] = backup
        with ZipFile(pending, 'w', compression=ZIP_DEFLATED, compresslevel=4) as archive:
            for relative, file in files.items():
                archive.write(file, PREFIX + '/' + relative.as_posix(),
                              compress_type=ZIP_STORED if file.suffix.lower() in STORED else ZIP_DEFLATED)
        with ZipFile(pending) as archive:
            assert archive.testzip() is None
            assert len(archive.namelist()) == len(files)
            assert PREFIX + '/Continue.cmd' in archive.namelist()
            assert PREFIX + '/reports/history.sqlite' in archive.namelist()
            assert PREFIX + '/tools/scrcpy-win64-v5.1/adb.exe' in archive.namelist()
        pending.replace(final)
    print(final)
    print(len(files), 'files;', count, 'activity-log rows;', final.stat().st_size, 'bytes')


if __name__ == '__main__':
    build()
