import hashlib,tempfile,unittest
from pathlib import Path
import server as s

class WeekendEvents(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.old=s.DB,s.PAYMENT_SECRET,s.PAYMENT_MODE
        s.DB=Path(self.temp.name)/"test.db"
        s.PAYMENT_SECRET="test-secret"
        s.PAYMENT_MODE="live"
        s.init_db()
        self.db=s.connect()
        self.db.execute("CREATE TABLE IF NOT EXISTS referral_links(invited TEXT PRIMARY KEY,inviter TEXT,created INTEGER)")
        self.db.execute("CREATE TABLE IF NOT EXISTS referral_rewards(uid TEXT,reward_key TEXT,amount INTEGER,created INTEGER,PRIMARY KEY(uid,reward_key))")
        self.start=s.BLACK_FRIDAY_START
        self.uid="vk:101"
        self.p=s.new_player(self.uid,self.start-1000)
        s.refresh(self.p,self.start-1000)
        s.save_player(self.db,self.uid,self.p)
    def tearDown(self):
        self.db.close()
        s.DB,s.PAYMENT_SECRET,s.PAYMENT_MODE=self.old
        self.temp.cleanup()
    def test_all_prices_and_windows(self):
        from datetime import datetime, timezone, timedelta
        msk=timezone(timedelta(hours=3))
        self.assertEqual(datetime.fromtimestamp(s.BLACK_FRIDAY_START,msk),datetime(2026,12,25,tzinfo=msk))
        self.assertEqual(datetime.fromtimestamp(s.JUDGMENT_START,msk),datetime(2026,12,27,tzinfo=msk))
        self.assertEqual(s.BLACK_FRIDAY_END-s.BLACK_FRIDAY_START,86400)
        self.assertEqual(s.JUDGMENT_END-s.JUDGMENT_START,86400)
        for item in s.DONATE_CATALOG+s.GEAR+s.DECOR+s.TEAM+s.WINTER_ITEMS:
            price=item["price"]
            if price:
                self.assertEqual(s.weekend_price(item,self.start),max(1,price//2))
                self.assertEqual(s.weekend_price(item,s.BLACK_FRIDAY_END),price)
        self.assertEqual(len(s.weekend_events_public(self.start-1)["events"]),2)
        self.assertEqual(s.weekend_events_public(self.start)["active"],"black_friday")
        self.assertEqual(s.weekend_events_public(s.JUDGMENT_START)["active"],"judgment")
        self.assertEqual(s.weekend_events_public(s.JUDGMENT_END)["active"],None)
        for i in range(1,105):
            friday=s.BLACK_FRIDAY_START+i*s.WEEKEND_WEEK
            sunday=s.JUDGMENT_START+i*s.WEEKEND_WEEK
            self.assertFalse(s.black_friday(friday-1))
            self.assertTrue(s.black_friday(friday))
            self.assertFalse(s.black_friday(friday+s.WEEKEND_DAY))
            self.assertTrue(s.judgment_day(sunday))
            self.assertFalse(s.judgment_day(sunday+s.WEEKEND_DAY))
            w=s.weekend_events_public(friday)
            self.assertEqual(w["active"],"black_friday")
            self.assertEqual(w["events"][0]["start"],friday)
            self.assertEqual(w["events"][1]["start"],sunday)
            w=s.weekend_events_public(friday+s.WEEKEND_DAY)
            self.assertEqual(w["events"][0]["start"],friday+s.WEEKEND_WEEK)
            self.assertEqual(w["events"][1]["start"],sunday)

    def test_calendar_and_energy(self):
        self.assertFalse(s.black_friday(self.start-1))
        self.assertTrue(s.black_friday(self.start))
        self.assertFalse(s.black_friday(s.BLACK_FRIDAY_END))
        start=s.JUDGMENT_START
        self.assertTrue(s.judgment_day(start))
        self.assertFalse(s.judgment_day(s.JUDGMENT_END))
        self.assertEqual(s.weekend_energy_elapsed(start-30,start+30),90)
        self.assertEqual(s.weekend_energy_advance(start-30,60),start+15)
        self.assertEqual(s.weekend_energy_advance(s.JUDGMENT_END-15,60),s.JUDGMENT_END+30)
        p=self.p;p["energy"]=0;p["energy_at"]=start
        s.refresh(p,start+60)
        self.assertEqual(p["energy"],2)
    def test_energy_over_many_weeks(self):
        for start in (s.JUDGMENT_START-300,s.JUDGMENT_START,s.JUDGMENT_END-30,s.JUDGMENT_END+100):
            for units in (1,60,120,100000,s.WEEKEND_WEEK*5+99):
                end=s.weekend_energy_advance(start,units)
                self.assertAlmostEqual(s.weekend_energy_elapsed(start,end),units)
        self.assertEqual(s.weekend_energy_elapsed(s.JUDGMENT_START,s.JUDGMENT_START+5*s.WEEKEND_WEEK),5*(s.WEEKEND_WEEK+s.WEEKEND_DAY))

    def test_referral_bonus_only_once(self):
        friend=s.new_player("vk:102",self.start)
        s.referral_register(self.db,"vk:102",{"referral":"101"},self.start)
        s.referral_update(self.db,"vk:102",friend,self.start)
        s.referral_update(self.db,"vk:102",friend,self.start+1)
        p=s.load_player(self.db,self.uid,self.start)
        self.assertEqual(p["subs"],2)
        self.assertGreaterEqual(p["cash"],1000)
        s.referral_register(self.db,"vk:103",{"referral":"101"},s.BLACK_FRIDAY_END)
        s.referral_update(self.db,"vk:103",friend,s.BLACK_FRIDAY_END)
        self.assertEqual(s.load_player(self.db,self.uid,self.start)["subs"],2)
        next_friday=self.start+s.WEEKEND_WEEK
        s.referral_update(self.db,"vk:102",friend,next_friday)
        self.assertEqual(s.load_player(self.db,self.uid,next_friday)["subs"],2)
        s.referral_register(self.db,"vk:104",{"referral":"101"},next_friday)
        s.referral_update(self.db,"vk:104",friend,next_friday)
        self.assertEqual(s.load_player(self.db,self.uid,next_friday)["subs"],4)
    def callback(self,now,notification_type,**extra):
        f={"app_id":s.APP_ID,"user_id":"101","receiver_id":"101","item":"frame_fire","notification_type":notification_type,**extra}
        f["sig"]=hashlib.md5(("".join(k+"="+v for k,v in sorted(f.items()))+s.PAYMENT_SECRET).encode()).hexdigest()
        return s.payment_callback(self.db,f,now)
    def test_price_and_delayed_receipt(self):
        old=s.lookup(s.DONATE_CATALOG,"frame_fire")["price"]
        price=s.weekend_price(s.lookup(s.DONATE_CATALOG,"frame_fire"),self.start)
        self.assertEqual(price,old//2)
        self.assertIn("error",self.callback(self.start,"order_status_change",order_id="1",status="chargeable",item_price=str(price)))
        quote=self.callback(self.start,"get_item")
        self.assertEqual(quote["response"]["price"],price)
        self.assertEqual(self.callback(s.BLACK_FRIDAY_END,"get_item")["response"]["price"],old)
        self.assertIn("response",self.callback(s.BLACK_FRIDAY_END+20,"order_status_change",order_id="1",status="chargeable",item_price=str(price)))
        self.assertIn("frame_fire",s.load_player(self.db,self.uid,self.start)["donation_owned"])
        self.assertIn("response",self.callback(s.BLACK_FRIDAY_END+30,"order_status_change",order_id="1",status="refunded",item_price=str(price)))
        self.assertNotIn("frame_fire",s.load_player(self.db,self.uid,self.start)["donation_owned"])
    def test_week_two_payment(self):
        friday=self.start+s.WEEKEND_WEEK
        price=s.weekend_price(s.lookup(s.DONATE_CATALOG,"frame_fire"),friday)
        self.assertEqual(self.callback(friday,"get_item")["response"]["price"],price)
        self.assertIn("response",self.callback(friday+s.WEEKEND_DAY+1,"order_status_change",order_id="2",status="chargeable",item_price=str(price)))

    def test_score_bonus_is_separate_and_persists(self):
        now=s.JUDGMENT_START
        before={"views":0,"subs":0,"count":0}
        self.p.update(views=1000,subs=100,count=1)
        s.contest_tick(self.db,self.uid,self.p,before,now)
        a=self.db.execute("SELECT score,event_bonus,views,subs,pubs FROM contest_scores WHERE uid=?",(self.uid,)).fetchone()
        self.assertEqual(tuple(a),(210,105,1000,100,1))
        s.contest_refs(self.db,self.uid,s.JUDGMENT_END)
        self.assertEqual(self.db.execute("SELECT score FROM contest_scores WHERE uid=?",(self.uid,)).fetchone()[0],210)

if __name__=="__main__":unittest.main()
