import hashlib, json, os, random, re, sqlite3, time
from pathlib import Path
from xml.etree import ElementTree as ET
from datetime import datetime
import uiautomator2 as u
from PIL import ImageChops, ImageStat
from openpyxl import Workbook
from openpyxl.drawing.image import Image as Picture
import sys
sys.stdout.reconfigure(errors='replace')
from openpyxl.styles import PatternFill, Alignment, Font

ROOT=Path(__file__).resolve().parent
DATA=ROOT/'reports'
DATA.mkdir(exist_ok=True)
def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()[:16]
def require(ok,msg):
    if not ok: raise RuntimeError(msg)
def database():
    db=sqlite3.connect(DATA/'history.sqlite',timeout=20)
    db.execute('create table if not exists profiles(account primary key, style)')
    db.execute('create table if not exists display_names(account, name, primary key(account,name))')
    db.execute('create table if not exists topics(account,category,topic,primary key(account,category))')
    db.execute('create table if not exists posts(account, device, stamp, category, title, reaction, status, comment, key, primary key(account,category,key))')
    db.execute('create table if not exists reply_targets(account, category, key, author, text, primary key(account,category,key))')
    return db

class Log:
    def __init__(self,account,device,name):
        self.db=database()
        self.account,self.device,self.name=account,device,name
        with self.db:
            self.db.execute('begin immediate')
            n=self.db.execute('select count(*) from profiles').fetchone()[0]
            styles=['curious and practical, short observations or specific questions','warm, conversational, occasionally playful','concise, analytical and focused on a detail','reflective, everyday comparisons','direct, understated, occasional dry humour']
            self.db.execute('insert or ignore into profiles values (?,?)',(account,styles[n%len(styles)]))
            self.db.execute('insert or ignore into display_names values (?,?)',(account,name.strip().casefold()))
        self.style=self.db.execute('select style from profiles where account=?',(account,)).fetchone()[0]
    def seen(self,kind,title):
        return self.db.execute('select 1 from posts where category=? and key=?',(kind,key(title))).fetchone()
    def seen_here(self,kind,title):
        return self.db.execute('select 1 from posts where account=? and category=? and key=?',
                               (self.account,kind,key(title))).fetchone()
    def coverage(self,kind,title):
        return self.db.execute('select count(*) from posts where category=? and key=? and (status=? or reaction=?)',
                               (kind,key(title),'Posted','Liked')).fetchone()[0]
    def prior_author(self,labels):
        names={n for n, in self.db.execute('select name from display_names') if n}
        return next((v for v in labels if v.split(',',1)[0].strip().casefold() in names),None)
    def topic(self,kind):
        with self.db:
            self.db.execute('begin immediate')
            saved=self.db.execute('select topic from topics where account=? and category=?',(self.account,kind)).fetchone()
            if saved:return saved[0]
            choices={'Pix':['Sports','Technology','Entertainment','Lifestyle','National','International','Finance'],
                     'Qix':['Will AI take your job?','Marketing Mattrs',"Before It's Big",'Finance Explained'],
                     'Trax':['Emotionally Fluent','Made In India','Beyond Earth']}[kind]
            counts=dict(self.db.execute('select topic,count(*) from topics where category=? group by topic',(kind,)))
            pick=min(choices,key=lambda t:counts.get(t,0))
            self.db.execute('insert into topics values (?,?,?)',(self.account,kind,pick))
            return pick
    def proof(self,im,which):
        im.thumbnail((450,975))
        im.save(DATA/(digest('|'.join(self.pk))+which+'.png'))
    def start(self,kind,title,comment,*,allow_shared=False,reply_to=None):
        self.pk=(self.account,kind,key(title))
        with self.db:
            self.db.execute('begin immediate')
            previous=self.seen_here if allow_shared else self.seen
            require(not previous(kind,title),'Already reserved')
            if comment:
                require(not any(key(other)==key(comment) for other, in self.db.execute(
                    "select comment from posts where comment<>''")),'Duplicate comment')
            self.db.execute('insert into posts values (?,?,?,?,?,?,?,?,?)',(self.account,self.device,datetime.now().isoformat(timespec='seconds'),kind,title,'Skipped','Pending',comment,key(title)))
            if reply_to:
                self.db.execute('insert into reply_targets values (?,?,?,?,?)',(*self.pk,*reply_to))
    def update(self,reaction,status):
        with self.db:
            self.db.execute('update posts set reaction=?,status=? where account=? and category=? and key=?',(reaction,status,*self.pk))
        self.export()
    def export(self):
        w=Workbook()
        s=w.active
        s.title='Activity'
        s.sheet_view.showGridLines=False
        s.append(['DailyMattr   /   '+self.name+'   /   '+self.device+'   /   '+self.account[:8]])
        prefs='    /    '.join(k+'  '+v for k,v in self.db.execute('select category,topic from topics where account=? order by category',(self.account,)))
        s.append(['Preferred topics     '+prefs])
        s.append(['Logged locally','Feed','Post','Like','Comment status','Comment','Post screenshot','Thread screenshot','Reply to','Parent comment'])
        for row in self.db.execute('select stamp,category,title,reaction,status,comment from posts where account=? and device=? order by stamp',(self.account,self.device)):
            s.append([datetime.fromisoformat(row[0]),*row[1:5],row[5] if row[4]=='Posted' else ''])
            parent=self.db.execute('select author,text from reply_targets where account=? and category=? and key=?',
                                  (self.account,row[1],key(row[2]))).fetchone()
            if parent:
                s.cell(s.max_row,9,parent[0])
                s.cell(s.max_row,10,parent[1])
            for col,which in [('G','post'),('H','thread')]:
                file=DATA/(digest('|'.join((self.account,row[1],key(row[2]))))+which+'.png')
                if file.exists():
                    pic=Picture(file)
                    pic.width=165
                    pic.height=360
                    s.add_image(pic,col+str(s.max_row))
                else:s[col+str(s.max_row)]='Not captured'
        for i in [1,2]:s.merge_cells(start_row=i,start_column=1,end_row=i,end_column=10)
        for col,size in zip('ABCDEFGHIJ',[22,10,34,16,18,40,25,25,23,42]):s.column_dimensions[col].width=size
        for i,row in enumerate(s.rows,1):
            s.row_dimensions[i].height=32 if i<=3 else 276
            for c in row:
                if c.data_type=='f': c.data_type='s'
                c.fill=PatternFill('solid',fgColor=('132C48' if i==1 else '116D70' if i==3 else 'E6F3F5' if i%2==0 else 'FFFFFF'))
                c.font=Font(name='Calibri',size=15 if i==1 else 11,bold=i in (1,3),color='FFFFFF' if i in (1,3) else '163853')
                c.alignment=Alignment(vertical='center',wrap_text=True)
        s.freeze_panes='C4'
        s.auto_filter.ref='A3:J'+str(s.max_row)
        path=DATA/(self.device+'_'+self.account[:8]+'.xlsx')
        try:w.save(path)
        except PermissionError:w.save(path.with_suffix('.latest.xlsx'))

def key(title):return re.sub(r'[^\w]','',title.casefold())
def red(im,box):
    x,y,r,b=box
    if b-y>r-x:b=y+r-x
    else:r=x+(b-y)*1.5
    patch=im.crop((int(x),int(y),int(r),int(b))).resize((32,24)).convert('RGB')
    return sum(abs(a-202)<14 and abs(g-53)<14 and abs(v-59)<14 for a,g,v in patch.getdata())>110

class Phone:
    def __init__(self,serial):
        self.serial=serial
        self.d=u.connect(serial)
        self.id=self.d.shell('getprop ro.serialno').output.strip() or serial
        self.device=re.sub(r'[^a-zA-Z0-9_-]','_',self.d.shell('getprop ro.product.model').output.strip())+'_'+digest(self.id)[:6]
        self.w,self.h=self.d.window_size()
    def check(self):
        require(self.d.app_current()['package'] in ('com.dailymattr','com.dridha.dailymattr'),'Open DailyMattr')
    def nodes(self):
        return [(n.get('text') or n.get('content-desc') or '',list(map(int,re.findall(r'-?\d+',n.get('bounds')))),n.get('clickable')=='true') for n in self.hierarchy().iter('node') if n.get('package') in ('com.dailymattr','com.dridha.dailymattr')]
    def hierarchy(self):
        self.check()
        return ET.fromstring(self.d.dump_hierarchy())
    def tap(self,b,delay=.8):
        self.check()
        x,y,r,t=b
        self.d.click((x+r)//2,(y+t)//2)
        time.sleep(delay)
    def actions(self,kind):
        return [box for _,box in self.action_controls(kind)]
    def action_controls(self,kind):
        nodes=self.nodes()
        require(not any(t in ['Comments','Profile','Bottom Sheet'] for t,b,c in nodes),'Unexpected overlay')
        buttons=[(t,b) for t,b,c in nodes if c and re.fullmatch(r'[\d,.]+[kKmM]?',t) and b[1]>self.h*.36 and (b[0]>self.w*.7 if kind=='Qix' else b[1]>self.h*.65 and b[2]-b[0]>self.w*.09)]
        require(len(buttons)==3,('Cannot locate post actions',buttons))
        buttons.sort(key=lambda entry:entry[1][1 if kind=='Qix' else 0])
        return buttons
    def submit(self,comment,reply_author=None):
        d=self.d
        f=d(className='android.widget.EditText',packageName='com.dailymattr')
        if not f.exists(timeout=2):f=d(className='android.widget.EditText',packageName='com.dridha.dailymattr')
        placeholder=f.get_text() if f.exists else ''
        valid_reply=reply_author and self.reply_open(reply_author)
        require(d(text='Comments').exists and f.exists and (
            placeholder in ('','What do you think of this?') or
            (valid_reply and re.match(r'^(?:write (?:a |your )?|add (?:a |your )?)?reply\b',placeholder,re.I))
        ),'No empty comment box')
        if reply_author:
            require(valid_reply,'Could not confirm the selected reply composer')
        require(not d(text='Edit').exists,'Already commented')
        f.set_text(comment)
        time.sleep(1.3)
        for _ in range(3):
            if reply_author:
                require(self.reply_open(reply_author),'Reply composer changed')
            nodes=self.nodes()
            fields=[b for t,b,c in nodes if t==comment and c]
            require(len(fields)==1 and f.get_text()==comment,'Check draft')
            x,y,r,z=fields[0]
            if reply_author:
                # The inline cancel button sits between the text field and the send arrow.
                right=sorted(b for t,b,c in nodes if c and b[0]>=r-8 and b[1]<=(y+z)/2<=b[3]
                             and .72*self.w<b[0]<.94*self.w and b[2]<=self.w)
                target=[right[1]] if len(right)==2 and abs(right[0][2]-right[1][0])<15 else []
            else:
                target=[b for t,b,c in nodes if c and abs(b[0]-r)<15 and b[1]<=(y+z)/2<=b[3] and b[0]>.7*self.w]
            require(len(target)==1,'Missing send button')
            self.tap(target[0],1.6)
            sent=d(text=comment,className='android.widget.TextView').exists(timeout=1)
            if reply_author and not sent:
                sent=any(t.strip() in ('@'+reply_author+' '+comment,'@'+reply_author+'\n'+comment)
                         for t,_,_ in self.nodes())
            if sent and d(text='Edit').exists:return
            if not f.exists or f.get_text()!=comment or f.info['bounds']['top']==y:break
        raise RuntimeError('Check comment status manually')
    def reply_open(self,author):
        name=author.strip().casefold()
        tree=self.hierarchy()
        fields=[n for n in tree.iter('node') if n.get('class')=='android.widget.EditText'
                and n.get('package') in ('com.dailymattr','com.dridha.dailymattr')]
        if len(fields)!=1:
            return False
        field_bounds=list(map(int,re.findall(r'-?\d+',fields[0].get('bounds',''))))
        if len(field_bounds)!=4:
            return False
        for node in tree.iter('node'):
            text=(node.get('text') or node.get('content-desc') or '').strip().casefold()
            if re.fullmatch(r'reply(?:ing)?[\s_]+to\s+@?'+re.escape(name),text):
                box=list(map(int,re.findall(r'-?\d+',node.get('bounds',''))))
                if len(box)==4 and 0<=field_bounds[1]-box[3]<self.h*.05:
                    return True
        return False
    def thread_clear(self,log,kind,title):
        bubble=self.actions(kind)[1]
        self.tap(bubble,1.4)
        try:
            require(self.d(text='Comments').wait(timeout=5),'Could not verify the comments panel')
            selector=self.d(className='android.widget.ScrollView',scrollable=True)
            for _ in range(100):
                labels=[t for t,b,c in self.nodes() if t]
                thread=labels[labels.index('Comments')+1:]
                if log.prior_author(thread) or 'Edit' in thread:
                    print('Skipping',title,'because the thread contains a familiar author or an existing comment.')
                    return False
                if 'No comments yet' in thread:
                    return True
                require('Reply' in thread,'Could not verify the loaded comments')
                require(selector.exists,'Could not locate the comments list')
                if not selector.scroll.forward(steps=75):
                    # Check the final viewport even if scrolling reported the end.
                    labels=[t for t,b,c in self.nodes() if t]
                    thread=labels[labels.index('Comments')+1:]
                    require('Reply' in thread,'Could not verify the final comments')
                    return not (log.prior_author(thread) or 'Edit' in thread)
            raise RuntimeError('Could not reach the end of the comments')
        finally:
            self.close()
    def engage(self,log,kind,title,comment,like):
        heart,bubble,_=self.actions(kind)
        liked=red(self.d.screenshot(),heart)
        require(not liked,'Already liked')
        log.start(kind,title,comment)
        state='Existing' if liked else 'Skipped'
        if like and not liked:
            self.tap(heart)
            state='Liked' if red(self.d.screenshot(),heart) else 'Unconfirmed'
        log.update(state,'Pending')
        log.proof(self.d.screenshot(),'post')
        self.tap(bubble,1.2)
        if self.d(text='Edit').exists and self.d(text='Comments').exists:
            log.update(state,'Existing')
        else:
            self.submit(comment)
            log.proof(self.d.screenshot(),'thread')
            log.update(state,'Posted')
        print(title,state,flush=True)
        self.close()
    def close(self):
        nodes=self.nodes()
        if any(t=='Comments' for t,b,c in nodes):
            field=self.d(className='android.widget.EditText',packageName=self.d.app_current()['package'])
            if field.exists and field.info['bounds']['bottom']<.8*self.h:
                self.d.press('back')
                time.sleep(.6)
                nodes=self.nodes()
                if not any(t=='Comments' for t,b,c in nodes):
                    return
            self.tap(next(b for t,b,c in nodes if c and b[0]>.85*self.w and b[1]<.2*self.h and b[1]>.08*self.h),.7)
    def advance(self,kind):
        self.check()
        if kind=='Trax':
            prev=[b for t,b,c in self.nodes() if not t and c and .2*self.w<b[0]<.29*self.w and .55*self.h<b[1]<.8*self.h]
            if prev:self.tap(prev[0],1.5)
        else:
            self.d.swipe(.47,.74,.47,.19,.28)
            time.sleep(1.5)
    def tab(self,index):
        tabs=sorted([b for t,b,c in self.nodes() if c and not t and b[1]>.85*self.h and .14*self.w<b[2]-b[0]<.24*self.w])
        require(len(tabs)==5,'Go to the Home screen')
        self.tap(tabs[index],1.3)
    def profile(self):
        self.tab(0)
        nodes=self.nodes()
        require(any(t in ('Stories Read','Streak','Power Days') or t.startswith('Hi,') for t,b,c in nodes),'Need signed-in Home')
        self.tap(next(b for t,b,c in nodes if c and b[0]<self.w*.12 and b[1]<self.h*.11))
        items=[t for t,b,c in self.nodes() if t and b[1]<self.h*.18]
        num=next(t for t in items if re.fullmatch(r'[+\d -]{10,18}',t))
        name=items[items.index(num)-1]
        account=digest(re.sub(r'\D','',num)[-10:])
        self.d.press('back')
        time.sleep(.8)
        return Log(account,self.device,name)
    def title(self,kind):
        if kind=='Pix':return ''
        nodes=self.nodes()
        ep=next(i for i,(t,b,c) in enumerate(nodes) if re.match('^Episode [0-9]+',t))
        return next(t for t,b,c in reversed(nodes[:ep]) if t)
    def open_feed(self,kind,topic):
        self.tab({'Qix':1,'Trax':3,'Pix':4}[kind])
        if kind=='Pix':
            for direction in [1,-1,1]:
                for _ in range(4):
                    nodes=self.nodes()
                    tab=next((b for t,b,c in nodes if t==topic and b[1]<.1*self.h and b[2]-b[0]>.05*self.w),None)
                    if tab:
                        self.tap(tab,1.4)
                        self.actions(kind)
                        return True
                    self.d.swipe(.5,.053,.5+.38*direction,.053,.4)
                    time.sleep(.55)
            return False
        self.d.swipe(.5,.3,.5,.82,.15)
        time.sleep(1)
        previous=None
        for _ in range(12):
            nodes=self.nodes()
            require(any(t==kind for t,b,c in nodes),'Expected '+kind+' library')
            for t,b,c in nodes:
                if t==topic and b[0]<self.w*.09 and b[3]<.68*self.h:
                    cards=[a for _,a,click in nodes if click and a[0]<.12*self.w and .25*self.w<a[2]<.48*self.w and 0<=a[1]-b[3]<.09*self.h and a[3]-a[1]>.12*self.h]
                    if cards:
                        self.tap(cards[0],2)
                        self.actions(kind)
                        return True
            if previous==nodes:break
            previous=nodes
            self.d.swipe(.5,.73,.5,.36,.48)
            time.sleep(.8)
        return False
    def home(self,kind):
        if kind!='Pix':
            self.check()
            self.d.press('back')
            time.sleep(1)
        self.tab(0)

