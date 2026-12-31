"""Collect Pix proposals without executing any of them."""
import argparse
from datetime import date, datetime
import json
from pathlib import Path
import random
import subprocess

import adbutils
from PIL import Image

from agent import DATA, Phone, digest, key
from pix_recent import Card, catalogue, distance, draft_plan, engage, ranked_groups, rewind, signature, swipe, verify_and_like


def write_json(path, data):
    pending = path.with_suffix('.tmp')
    pending.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf8')
    pending.replace(path)


def persist_catalogue(cards,folder):
    for index, card in enumerate(cards):
        card.image.save(folder / f'catalogue-{index}.png')
    write_json(folder/'catalogue.json', [
        dict(title=c.title, date=c.published.isoformat(), topic=c.topic, file=f'catalogue-{i}.png')
        for i,c in enumerate(cards)
    ])
    print('Catalogue',len(cards),'dated posts',flush=True)
    return cards


def save_catalogue(phone, log, today, folder, depth):
    return persist_catalogue(catalogue(phone, log, 40, today, scan_depth=depth),folder)


def read_catalogue(folder):
    return [
        Card(r['title'],date.fromisoformat(r['date']),r['topic'],Image.open(folder/r['file']).copy())
        for r in json.loads((folder/'catalogue.json').read_text(encoding='utf8'))
    ]


def prepare(phone, log, folder, today, target, cards):
    manifest = folder/'proposals.json'
    rows=json.loads(manifest.read_text(encoding='utf8')) if manifest.exists() else []
    done=sum(int(row['like'])+int(bool(row['comment'])) for row in rows)
    selected={key(r['title']) for r in rows}
    old_comments={key(r['comment']) for r in rows if r['comment']}
    old_comments.update(key(c) for c, in log.db.execute('select comment from posts') if c)
    for topic,group in ranked_groups([c for c in cards if key(c.title) not in selected],log):
        if done>=target:
            break
        if not phone.open_feed('Pix',topic):
            continue
        rewind(phone)
        pending=list(group)
        last=None
        for _ in range(88):
            frame=phone.d.screenshot()
            current=signature(frame)
            if last is not None and distance(last,current)<1:
                break
            last=current
            diff,_,card=min((distance(item.image,current),i,item) for i,item in enumerate(pending))
            if diff<6:
                pending.remove(card)
                try:
                    plan=draft_plan(phone,log,card,frame,target-done)
                except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as err:
                    plan=None
                    print('Skipped',card.title,str(err)[:180],flush=True)
                if plan and (not plan.comment or key(plan.comment) not in old_comments):
                    ident=f'P{len(rows)+1:02}'
                    image_path=ident+'.png'
                    frame.thumbnail((450,975))
                    frame.save(folder/image_path)
                    rows.append(dict(id=ident,title=card.title,date=card.published.isoformat(),
                                     series=card.topic,path=image_path,like=plan.like,
                                     comment=plan.comment,parent=plan.parent))
                    old_comments.add(key(plan.comment))
                    done+=int(plan.like)+int(bool(plan.comment))
                    write_json(manifest,rows)
                    print('Draft',ident,card.published,done,'actions',card.title,
                          'reply' if plan.parent else '',flush=True)
            if done>=target or not pending:
                break
            swipe(phone)
    phone.tab(0)
    print(log.name,done,'proposed interactions',len(rows),'Pix',flush=True)


def direct(phone,log,folder,target,cards,depth,*,reply_only=False,fast=False):
    """Act on the verified account, and count only confirmed actions."""
    execution=folder/'execution.json'
    state=(json.loads(execution.read_text(encoding='utf8')) if execution.exists() else {
        'account':log.account,'name':log.name,'device':log.device,
        'started':datetime.now().isoformat(timespec='seconds'),'cards':{},
    })
    if state['account']!=log.account:
        raise RuntimeError('Execution file belongs to a different account')
    write_json(execution,state)

    def total():
        return sum(int(reaction=='Liked')+int(status=='Posted') for reaction,status in log.db.execute(
            "select reaction,status from posts where account=? and device=? and category='Pix' and stamp>=?",
            (log.account,log.device,state['started'])))

    done=total()
    eligible=[c for c in cards if not log.seen_here('Pix',c.title)]
    if reply_only:
        # Prior posted comments supply visible threads worth checking for replies.
        eligible=[c for c in eligible if log.db.execute(
            "select 1 from posts where category='Pix' and key=? and status='Posted'",(key(c.title),)).fetchone()
        ]
    for topic,group in ranked_groups(eligible,log,fewer_switches=fast):
        if done>=target:
            break
        if not phone.open_feed('Pix',topic):
            continue
        print('Checking',group[0].published,topic,len(group),'candidates',flush=True)
        rewind(phone,4 if fast else min(depth+2,20))
        pending=list(group)
        last=None
        # The catalogue only includes a bounded set of cards per topic. A short
        # allowance covers new cards without scrolling into unrelated older days.
        for _ in range(depth+12):
            frame=phone.d.screenshot()
            current=signature(frame)
            if last is not None and distance(last,current)<1:
                break
            last=current
            diff,_,card=min((distance(item.image,current),i,item) for i,item in enumerate(pending))
            if diff<6:
                pending.remove(card)
                ident=key(card.title)
                state['cards'][ident]=dict(date=card.published.isoformat(),topic=card.topic)
                write_json(execution,state)
                try:
                    if fast and not reply_only and random.random()<.56:
                        verify_and_like(phone,log,card,frame)
                    else:
                        engage(phone,log,card,frame,lambda *_:True,target-done,reply_only=reply_only)
                except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as err:
                    print('Skipped or interrupted:',card.title,str(err)[:180],flush=True)
                    phone.check()
                    if phone.d(text='Comments').exists:
                        phone.close()
                now=total()
                if now!=done:
                    print('Verified',now,'of',target,card.published,card.title,flush=True)
                done=now
            if done>=target or not pending:
                break
            swipe(phone)
    phone.tab(0)
    print(log.name,done,'verified Pix interactions',flush=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('account')
    parser.add_argument('--depth',type=int,default=12)
    parser.add_argument('--count',type=int,default=40)
    parser.add_argument('--reuse',action='store_true')
    parser.add_argument('--refresh',action='store_true',help='Refresh the top recent Pix before reusing the saved catalogue')
    parser.add_argument('--apply',action='store_true',help='Execute when direct engagement has been authorized')
    parser.add_argument('--replies-only',action='store_true',help='Only consider in-app threads with a reply destination')
    parser.add_argument('--fast',action='store_true',help='Group by topic and prefer shorter verified like-only actions')
    args=parser.parse_args()
    phone=Phone(adbutils.adb.device_list()[0].serial)
    log=phone.profile()
    if log.account != args.account:
        raise RuntimeError('The signed-in account changed')
    today=date.fromisoformat(phone.d.shell('date +%Y-%m-%d').output.strip())
    name=''.join(ch for ch in log.name if ch.isalnum() or ch in '-_')
    folder=DATA/(name+'_pix_draft')
    folder.mkdir(exist_ok=True)
    cards=read_catalogue(folder) if args.reuse else save_catalogue(phone,log,today,folder,args.depth)
    if args.refresh:
        fresh=catalogue(phone,log,args.count,today,scan_depth=6,topics=('For You','Top Stories'),rewind_limit=12)
        pool={key(c.title):c for c in fresh}
        for card in cards:
            pool.setdefault(key(card.title),card)
        cards=persist_catalogue(list(pool.values()),folder)
    if args.apply:
        direct(phone,log,folder,args.count,cards,args.depth,reply_only=args.replies_only,fast=args.fast)
    else:
        prepare(phone,log,folder,today,args.count,cards)


if __name__=='__main__':
    main()
