import unittest
import server as s

class LiveThirtyMinutes(unittest.TestCase):
    def setUp(self):
        self.now=2000000000
        self.p=s.new_player("test",self.now)
    def action(self,name,at=0):
        return s.v2_action(self.p,{"action":"v2_live_"+name},self.now+at)
    def test_exact_limits(self):
        self.action("start")
        live=self.p["v2"]["live"]
        self.assertEqual((live["duration"],live["chat_interval"],live["chat_limit"]),(1800,60,30))
        self.action("chat",0)
        for t in (0,1,59,59.999):
            with self.assertRaises(s.GameError):self.action("chat",t)
        for i in range(1,30):
            self.action("chat",i*60)
        self.assertEqual(live["interactions"],30)
        for t in (1741,1799,1800):
            with self.assertRaises(s.GameError):self.action("chat",t)
        with self.assertRaises(s.GameError):self.action("finish",1799)
        self.action("finish",1800)
        self.assertIsNone(self.p["v2"]["live"])
        self.assertEqual(self.p["v2"]["last_live"]["seconds"],1800)
        self.assertEqual(self.p["v2"]["last_live"]["interactions"],30)
        balance=self.p["cash"]
        self.action("finish",1800)
        self.assertEqual(self.p["cash"],balance)
    def test_expiry_on_refresh_and_reopen(self):
        self.action("start")
        self.action("chat",1)
        s.refresh(self.p,self.now+1799)
        self.assertIsNotNone(self.p["v2"]["live"])
        s.refresh(self.p,self.now+1800)
        self.assertIsNone(self.p["v2"]["live"])
        balance=self.p["cash"]
        s.refresh(self.p,self.now+1900)
        self.assertEqual(self.p["cash"],balance)
    def test_existing_stream_keeps_old_duration(self):
        self.p["v2"]={"live":{"start":self.now,"interactions":0,"last":0,"base":3}}
        s.finish_v2_live(self.p,self.now+119)
        self.assertIsNotNone(self.p["v2"]["live"])
        s.finish_v2_live(self.p,self.now+120)
        self.assertIsNone(self.p["v2"]["live"])
        self.assertEqual(self.p["v2"]["last_live"]["seconds"],120)

if __name__=="__main__":unittest.main()
