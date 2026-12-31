from agent import *
from openpyxl import load_workbook
db=database()
source=ROOT/'reports/source_workbooks'
if not source.exists():
 source=ROOT.parent/'dailymattr app like and comments'
with db:
 for f in source.glob('akash*.xlsx'):
  for sheet in list(load_workbook(f,read_only=True))[1:]:
   for row in list(sheet.values)[4:]:
    if not isinstance(row[0],int):continue
    t=re.sub(r' \(Episode \d+\)$','',row[1])
    db.execute('insert or ignore into posts values (?,?,?,?,?,?,?,?,?)',('archive','archive','2026-12-28',sheet.title,t,row[4],row[5],row[2],key(t)))
print(db.execute('select category,count(*) from posts where account="archive" group by category').fetchall())
