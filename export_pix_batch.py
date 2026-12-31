"""Prepare the verified Pix activity and screenshots for the Excel report."""
import argparse
import json
from pathlib import Path

from agent import DATA, database, digest

parser=argparse.ArgumentParser()
parser.add_argument('folder',type=Path)
args=parser.parse_args()
folder=args.folder.resolve()
state=json.loads((folder/'execution.json').read_text(encoding='utf8'))
db=database()
rows=[]
for post_key,stamp,title,like,status,comment in db.execute(
    """select key,stamp,title,reaction,status,comment from posts
       where account=? and device=? and category='Pix' and stamp>=?
       order by stamp,rowid""",(state['account'],state['device'],state['started'])):
    if post_key not in state['cards'] or not (like=='Liked' or status=='Posted'):
        continue
    evidence={}
    for role in ('post','thread'):
        file=DATA/(digest('|'.join((state['account'],'Pix',post_key)))+role+'.png')
        if file.exists():
            evidence[role]=str(file)
    parent=db.execute('select author,text from reply_targets where account=? and category=? and key=?',
                      (state['account'],'Pix',post_key)).fetchone()
    if status=='Posted':
        assert comment and 'thread' in evidence
    if like=='Liked':
        assert 'post' in evidence
    rows.append(dict(title=title,stamp=stamp,like=like,status=status,comment=comment if status=='Posted' else '',
                     parent=parent if status=='Posted' else None,evidence=evidence,**state['cards'][post_key]))
summary=dict(likes=sum(r['like']=='Liked' for r in rows),
             comments=sum(r['status']=='Posted' and not r['parent'] for r in rows),
             replies=sum(r['status']=='Posted' and bool(r['parent']) for r in rows))
summary['interactions']=sum(summary.values())
(folder/'verified.json').write_text(json.dumps(dict(name=state['name'],device=state['device'],rows=rows,summary=summary),
                                                   ensure_ascii=False,indent=2),encoding='utf8')
print(summary)
