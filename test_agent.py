import unittest
from unittest.mock import patch,Mock
import tempfile
from pathlib import Path
import agent, main, playback
from datetime import date
from xml.etree import ElementTree as ET
from PIL import Image
import pix_recent

class Tests(unittest.TestCase):
 def setUp(self):
  d=tempfile.TemporaryDirectory()
  self.addCleanup(d.cleanup)
  change=patch.object(agent,'DATA',Path(d.name))
  change.start()
  self.addCleanup(change.stop)
 def log(self,a,d):
  log=agent.Log(a,d,a)
  self.addCleanup(log.db.close)
  return log
 def test_history(self):
  a=self.log('one','usb')
  b=self.log('two','wifi')
  c=self.log('one','wifi')
  self.assertEqual(a.style,c.style)
  self.assertEqual(a.topic('Pix'),c.topic('Pix'))
  self.assertNotEqual(a.topic('Pix'),b.topic('Pix'))
  a.start('Pix','A story!','Hello')
  for log in [b,c]:
   with self.assertRaises(RuntimeError):log.start('Pix','A STORY','Another comment')
  with self.assertRaises(RuntimeError):b.start('Trax','New','Hello')
 def test_devices(self):
  phones=[Mock(serial=str(i)) for i in range(3)]
  for p,s in zip(phones,['A','A','B']):p.shell.return_value=s
  with patch.object(main.adbutils.adb,'device_list',return_value=phones):
   self.assertEqual(main.devices(),{'A':'0','B':'2'})
 def test_review(self):
  with patch('builtins.print'),patch('builtins.input',side_effect=['','s','YES']):
   args=(self.log('one','usb'),'Pix','Sample','Hello',True,Mock())
   with self.assertRaises(RuntimeError):main.approve(*args)
   self.assertFalse(main.approve(*args))
   self.assertTrue(main.approve(*args))

 def test_scans_past_first_page_of_comments(self):
  self.log('earlier','USB')
  current=self.log('current','USB')
  phone=Mock()
  phone.actions.return_value=[None,'comment button',None]
  phone.d.return_value.scroll.forward.side_effect=[True,False]
  phone.nodes.side_effect=[
   [('Comments',[],False),('Another reader',[],False),('Reply',[],False)],
   [('Comments',[],False),('earlier, 4d, Good point',[],False),('Reply',[],False)],
  ]
  self.assertFalse(agent.Phone.thread_clear(phone,current,'Trax','Episode'))
  phone.d.return_value.scroll.forward.assert_called_once()
  phone.close.assert_called_once()

 def test_video_draft_requires_playback_review(self):
  from drafts import draft
  with self.assertRaisesRegex(RuntimeError,'complete episode'):
   draft(Mock(),'Qix','Curious','Episode')

 def test_playback_rejects_episode_change_before_end(self):
  phone=Mock()
  process=Mock()
  process.poll.return_value=None
  path=agent.DATA/'scrcpy.log'
  path.write_text('Recording started')
  start=playback.Player('Episode',0,60,(100,100))
  other=playback.Player('Other episode',0,60,(100,100))
  with patch.object(playback,'player',side_effect=[start,start,other]):
   with self.assertRaisesRegex(playback.PlaybackError,'before reaching the end'):
    playback.play_to_end(phone,'Trax',start,process,agent.DATA)

 def test_pix_recency_and_shared_coverage(self):
  today=date(2026,12,30)
  a=self.log('first','usb')
  b=self.log('second','wifi')
  a.start('Pix','Shared','Earlier comment',allow_shared=True)
  with a.db:
   a.db.execute("update posts set status='Posted'")
  card=lambda title,day: pix_recent.Card(title,date(2026,12,day),'Sports',Mock())
  groups=list(pix_recent.ranked_groups([card('Yesterday',29),card('Shared',30),card('Fresh',30)],b))
  self.assertEqual([c.title for _,group in groups for c in group],['Fresh','Shared','Yesterday'])
  self.assertEqual(pix_recent.app_date('31 Dec',date(2027,1,1)),date(2026,12,31))
  self.assertIsNone(pix_recent.app_date('4 hours ago',today))
  b.start('Pix','Shared','A different response',allow_shared=True,reply_to=('first','Earlier comment'))
  self.assertTrue(b.seen_here('Pix','Shared'))
  self.assertEqual(b.db.execute('select author,text from reply_targets').fetchone(),('first','Earlier comment'))
  with self.assertRaises(RuntimeError):
   b.start('Pix','Shared','A third response',allow_shared=True)

 def test_pix_skips_already_reacted_card(self):
  log=self.log('first','usb')
  log.start('Pix','Covered','An earlier response',allow_shared=True)
  phone=Mock()
  approval=Mock()
  card=pix_recent.Card('Covered',date(2026,12,30),'Sports',Mock())
  self.assertEqual(pix_recent.engage(phone,log,card,Mock(),approval,40),0)
  phone.actions.assert_not_called()
  approval.assert_not_called()

 def test_visible_reply_binds_author_text_and_control(self):
  tree=ET.fromstring('<root><node content-desc="Bharani, 4d, A useful, specific point">'
                    '<node text="Reply" bounds="[100,300][150,340]" /></node></root>')
  candidates=list(pix_recent.visible_replies(tree))
  self.assertEqual(candidates,[(('Bharani','A useful, specific point'),[100,300,150,340])])

 def test_reply_composer_checks_the_live_translation_and_author(self):
  tree=ET.fromstring('<root><node text="replying_to @Bharani" bounds="[115,1149][434,1173]"/>'
                    '<node class="android.widget.EditText" package="com.dailymattr" bounds="[104,1174][793,1284]"/>'
                    '</root>')
  phone=Mock(h=2340)
  phone.hierarchy.return_value=tree
  self.assertTrue(agent.Phone.reply_open(phone,'Bharani'))
  self.assertFalse(agent.Phone.reply_open(phone,'Sharon'))

 def test_pix_comment_only_requires_approval(self):
  log=self.log('first','usb')
  phone=Mock()
  frame=Image.new('RGB',(400,800))
  phone.d.screenshot.return_value=frame
  phone.actions.return_value=[[10,10,100,100],None,None]
  approval=Mock(return_value=False)
  card=pix_recent.Card('Fresh',date(2026,12,30),'Sports',pix_recent.signature(frame))
  with patch.object(pix_recent,'inspect_thread',return_value=(False,[])), \
       patch.object(pix_recent,'pix_slides',return_value=[]), \
       patch.object(pix_recent.random,'choices',return_value=['comment']), \
       patch.object(pix_recent,'draft',return_value=('Fresh','A proposed response')):
   self.assertEqual(pix_recent.engage(phone,log,card,frame,approval,40),0)
  approval.assert_called_once()
  phone.tap.assert_not_called()
  self.assertFalse(log.seen_here('Pix','Fresh'))
