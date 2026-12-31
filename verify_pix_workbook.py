"""Verify that the exported Pix workbook preserves the final log and screenshots."""
from pathlib import Path
from zipfile import ZipFile
import argparse
import json

from openpyxl import load_workbook

parser=argparse.ArgumentParser()
parser.add_argument('folder',type=Path)
args=parser.parse_args()
folder=args.folder.resolve()
report=json.loads((folder/'verified.json').read_text(encoding='utf8'))
name=report['name']
path=folder.parents[1]/'outputs'/f'{name.lower()}-pix-results'/f'{name}_Pix_Final.xlsx'
book=load_workbook(path)
assert book.sheetnames==['Pix']
sheet=book.active
rows=report['rows']
assert sheet.max_row==len(rows)+4
images={(im.anchor._from.row+1,im.anchor._from.col+1):im for im in sheet._images}
assert len(images)==sum(len(row['evidence']) for row in rows)
for n,row in enumerate(rows,5):
    status='Reply posted' if row['status']=='Posted' and row['parent'] else row['status']
    like='No like' if row['like']=='Skipped' else row['like']
    values=[row['date'],row['topic'],row['title'],like,status,row['comment'] or None,
            '\n'.join(row['parent']) if row['parent'] else None]
    assert [sheet.cell(n,col).value for col in range(1,8)]==values
    for role,column in [('post',8),('thread',9)]:
        if role in row['evidence']:
            assert images[n,column]._data()==Path(row['evidence'][role]).read_bytes()
with ZipFile(path) as archive:
    assert archive.testzip() is None
print(len(rows),len(images),report['summary'])
