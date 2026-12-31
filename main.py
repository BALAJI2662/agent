"""Run from a terminal. Approval applies only to the displayed post."""
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
import argparse
from drafts import *
import adbutils
from PIL import Image
from playback import PlaybackError, review_playback
from pix_recent import run_recent_pix

review=Lock()

def devices():
    result={}
    for d in adbutils.adb.device_list():
        try:
            serial=d.shell('getprop ro.serialno').strip() or d.serial
            result.setdefault(serial,d.serial)
        except Exception as err:print('Connection error',err)
    return result

def pix_crop(image):
    w,h=image.size
    return image.crop((0,int(h*.66),int(.93*w),int(h*.8))).convert('L').resize((192,64))

def unchanged(before,after):
    return ImageStat.Stat(ImageChops.difference(pix_crop(before),pix_crop(after))).mean[0]<4

def approve(log,kind,title,comment,like,image,parent=None,published=None):
    with review:
        path=DATA/(log.device+'-draft.png')
        image.save(path)
        print(f'\n{log.name} / {log.device} / {kind}\n{path}\n{title}')
        if published:
            print('Published',published.isoformat())
        print('Like', 'Yes' if like else 'No')
        if parent:
            print(f'Reply to {parent[0]}: {parent[1]}')
        if comment:
            print(('Reply' if parent else 'Comment')+': '+comment)
        answer=input('Type YES to approve these exact actions, s to skip or Enter to stop this phone: ').strip()
        if answer=='s':return False
        require(answer=='YES','Stopped before taking action')
        return True

def session(serial,pix_count,feeds,episode_count=5):
    p=Phone(serial)
    log=p.profile()
    print('Connected',p.device,log.name,log.style)
    for kind in feeds:
        if kind=='Pix':
            run_recent_pix(p,log,pix_count,approve)
            continue
        done=0
        count=episode_count
        seen=set()
        choices={'Qix':['Will AI take your job?','Marketing Mattrs',"India's Biggest Scams","Before It's Big",'Finance Explained'],
                 'Trax':['Emotionally Fluent','Made In India','Beyond Earth']}[kind]
        random.shuffle(choices)
        for topic in dict.fromkeys([log.topic(kind),*choices]):
            if not p.open_feed(kind,topic):
                p.tab(0)
                continue
            for _ in range(max(25,count*6)):
                heart=p.actions(kind)[0]
                title=p.title(kind)
                frame=p.d.screenshot()
                candidate=key(title) if title else digest(pix_crop(frame).tobytes().hex())
                if candidate in seen:break
                seen.add(candidate)
                if (not red(frame,heart) and (not title or not log.seen(kind,title))
                    and p.thread_clear(log,kind,title or 'Pix post')):
                    review_episode=None
                    if kind in ('Qix','Trax'):
                        print(f'Reviewing {title} through the end.',flush=True)
                        def review_episode(directory):
                            return review_playback(p,kind,title,directory)
                    try:
                        title,comment=draft(frame,kind,log.style,title,review_episode)
                    except (PlaybackError, subprocess.SubprocessError, ImportError) as err:
                        print(f'Skipping {title or kind}. Review could not be completed. {err}',flush=True)
                        if kind!='Pix' and p.title(kind)!=title:
                            break
                        p.advance(kind)
                        continue
                    if title and comment and not log.seen(kind,title):
                        like=random.random()<.7
                        if approve(log,kind,title,comment,like,frame):
                            require(unchanged(frame,p.d.screenshot()) if kind=='Pix' else p.title(kind)==title,'Post changed. Run again for fresh approval.')
                            if not log.seen(kind,title) and p.thread_clear(log,kind,title):
                                require(unchanged(frame,p.d.screenshot()) if kind=='Pix' else p.title(kind)==title,'Post changed while checking the thread.')
                                p.engage(log,kind,title,comment,like)
                                if log.db.execute('select status from posts where account=? and category=? and key=?',log.pk).fetchone()[0]=='Posted':
                                    done+=1
                if done>=count:break
                p.advance(kind)
            p.home(kind)
            if done>=count:break
        print(log.name,kind,done,'of',count,'verified')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--count',type=int,default=40,help='Pix interaction goal per account')
    parser.add_argument('--episode-count',type=int,default=5,help='Qix or Trax posts per account')
    parser.add_argument('--feeds',nargs='+',choices=['Pix','Qix','Trax'],default=['Pix'])
    args=parser.parse_args()
    require(args.count>0 and args.episode_count>0,'Use positive counts')
    while True:
        phones=devices()
        with ThreadPoolExecutor(max_workers=max(1,len(phones))) as pool:
            tasks=[pool.submit(session,s,args.count,args.feeds,args.episode_count) for s in phones.values()]
            for task in tasks:
                try:task.result()
                except Exception as e:print('Session stopped',repr(e))
        if input('Sign in on Home for another account or connect phones. Enter r to rescan, Enter to finish: ')!='r':break
if __name__=='__main__':main()
