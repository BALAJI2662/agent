from agent import *
from PIL import Image
folder=DATA/'Prasanth_draft'
folder.mkdir(exist_ok=True)
def save(p,k,i):
 p.check()
 im=p.d.screenshot()
 im.thumbnail((540,1170))
 im.save(folder/f'{k}{i}.png')
 if k!='Pix': print(i,p.title(k),red(im,[102,990,189,1018] if k=='Trax' else [467,656,503,723]),flush=True)
def prev(p):
 p.check()
 p.d.click(300,1680)
 time.sleep(1.6)
def back(p):
 p.check()
 p.d.press('back')
 time.sleep(1)
def grid(k,start,end):
 out=Image.new('RGB',(245*5,530*((end-start)//5+1)),'white')
 for j in range(start,end+1):
  path=folder/f'{k}{j}.png'
  if path.exists():out.paste(Image.open(path).resize((245,530)),(((j-start)%5)*245,((j-start)//5)*530))
 out.save(k+'.png')
