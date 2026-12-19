import base64
import hashlib
import hmac
import os
import tempfile
import time
import unittest
from pathlib import Path
from urllib.parse import urlencode

import server as s

class GameTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.old_db=s.DB
        s.DB=Path(self.temp.name)/"test.db"
        s.init_db()
        self.db=s.connect()
        self.now=1_800_000_000
        self.uid="vk:100"
        self.p=s.new_player(self.uid,self.now)
        s.refresh(self.p,self.now)
        s.save_player(self.db,self.uid,self.p)

    def tearDown(self):
        self.db.close()
        s.DB=self.old_db
        self.temp.cleanup()

    def act(self,action,**kw):
        return s.action(self.db,self.uid,self.p,dict(action=action,**kw),self.now)

    def test_signed_launch(self):
        old=s.SECRET
        s.SECRET="test-only-secret"
        try:
            fields={"vk_app_id":s.APP_ID,"vk_user_id":"123","vk_ts":str(self.now),"vk_platform":"mobile_web"}
            sig=base64.urlsafe_b64encode(hmac.new(s.SECRET.encode(),urlencode(sorted(fields.items())).encode(),hashlib.sha256).digest()).decode().rstrip("=")
            raw=urlencode(dict(fields,sign=sig))
            self.assertEqual(s.vk_identity(raw,self.now),"vk:123")
            self.assertIsNone(s.vk_identity(raw.replace("123","124"),self.now))
            self.assertIsNone(s.vk_identity(raw+"&vk_user_id=123",self.now))
            self.assertIsNone(s.vk_identity(raw,self.now+86401))
        finally:s.SECRET=old

    def test_publish_income_refresh_and_persistence(self):
        self.act("publish",genre="games",format="short")
        self.assertEqual(self.p["energy"],90)
        self.assertEqual(self.p["count"],1)
        self.assertGreater(self.p["views"],0)
        first_views=self.p["views"]
        first_cash=self.p["cash"]
        s.refresh(self.p,self.now+3600)
        self.assertGreater(self.p["views"],first_views)
        self.assertGreater(self.p["cash"],first_cash)
        self.assertEqual(self.p["energy"],100)
        earned=self.p["cash"]
        s.refresh(self.p,self.now+3601)
        self.assertEqual(self.p["cash"],earned)
        s.save_player(self.db,self.uid,self.p)
        self.db.commit()
        self.assertEqual(s.load_player(self.db,self.uid,self.now)["cash"],earned)

    def test_purchase_rejected_and_sequential(self):
        with self.assertRaises(s.GameError):self.act("buy",item="camera")
        self.assertEqual(self.p["cash"],500)
        self.act("buy",item="mic")
        self.assertEqual(self.p["cash"],150)
        with self.assertRaises(s.GameError):self.act("buy",item="light")
        self.assertEqual(self.p["gear"],1)

    def test_energy_and_cooldown(self):
        self.act("publish",genre="food",format="live")
        with self.assertRaises(s.GameError):self.act("publish",genre="food",format="live")
        self.now+=9
        self.act("publish",genre="food",format="live")
        self.now+=9
        with self.assertRaises(s.GameError):self.act("publish",genre="food",format="live")
        self.assertEqual(self.p["energy"],20)

    def test_rewards_only_once(self):
        self.p["daily_count"]=3
        self.act("daily")
        with self.assertRaises(s.GameError):self.act("daily")
        self.p["subs"]=100
        self.act("ad",item="starter")
        with self.assertRaises(s.GameError):self.act("ad",item="starter")
        self.assertEqual(self.p["cash"],1200)
        s.refresh(self.p,self.now+86400)
        self.assertFalse(self.p["daily_claimed"])
        self.assertEqual(self.p["ads"],[])

    def test_collab_requires_acceptance(self):
        other=s.new_player("vk:200",self.now)
        self.p["subs"]=100
        other["subs"]=100
        s.save_player(self.db,"vk:200",other)
        s.save_player(self.db,self.uid,self.p)
        self.act("invite",target="vk:200")
        self.assertEqual(self.p["boost"],0)
        invitation=self.db.execute("SELECT id FROM collabs").fetchone()[0]
        with self.assertRaises(s.GameError):self.act("accept",item=invitation)
        s.action(self.db,"vk:200",other,dict(action="accept",item=invitation),self.now)
        self.assertEqual(other["boost"],1)
        self.assertEqual(s.load_player(self.db,self.uid,self.now)["boost"],1)
        with self.assertRaises(s.GameError):s.action(self.db,"vk:200",other,dict(action="accept",item=invitation),self.now)

    def test_private_post_targets_and_demo_separation(self):
        self.act("publish",genre="life",format="short")
        demo=s.new_player("demo:abc",self.now)
        demo["subs"]=9999
        s.save_player(self.db,"demo:abc",demo)
        s.save_player(self.db,self.uid,self.p)
        state=s.public_state(self.db,self.uid,self.p,self.now)
        self.assertNotIn("target",state["player"]["posts"][0])
        self.assertNotIn("conversion",state["player"]["posts"][0])
        self.assertEqual(len(state["ranking"]),1)
        self.assertIsNone(s.identity({"demo":"not-a-valid-token"}))

    def test_vk_profile_sync_and_rank(self):
        photo="https://sun9-12.userapi.com/avatar.jpg?x=1&y=2"
        s.sync_vk_profile(self.uid,self.p,dict(id=100,first_name=" Иван ",last_name="Иванов",photo_200=photo))
        self.assertEqual(self.p["vk_profile"]["first_name"],"Иван")
        self.assertEqual(self.p["vk_profile"]["photo_200"],photo)
        s.save_player(self.db,self.uid,self.p)
        other=s.new_player("vk:200",self.now)
        s.save_player(self.db,"vk:200",other)
        state=s.public_state(self.db,"vk:200",other,self.now)
        row=next(x for x in state["ranking"] if x["id"]==self.uid)
        self.assertEqual(row["vk_profile"]["last_name"],"Иванов")
        self.assertEqual(row["name"],"Мой канал")
        self.assertIsNone(next(x for x in state["ranking"] if x["id"]=="vk:200")["vk_profile"])
        s.sync_vk_profile(self.uid,self.p,dict(id=200,first_name="Подмена",last_name="Имени",photo_200=photo))
        self.assertEqual(self.p["vk_profile"]["first_name"],"Иван")
        s.sync_vk_profile(self.uid,self.p,None)
        self.assertEqual(self.p["vk_profile"]["first_name"],"Иван")
        s.sync_vk_profile(self.uid,self.p,dict(id=100,first_name="Новое",last_name="Имя",photo_100=photo))
        self.assertEqual(self.p["vk_profile"]["first_name"],"Новое")
        self.assertEqual(self.p["vk_profile"]["photo_200"],photo)

    def test_vk_profile_rejects_untrusted_urls_and_demo(self):
        for url in ("javascript:alert(1)","http://userapi.com/a","https://userapi.com.evil.test/a","https://userapi.com@evil.test/a","https://evil.test@userapi.com/a","https://userapi.com:9090/a","https://userapi.com/\\evil.test","https://userapi.com/a\n"):
            self.assertEqual(s.safe_avatar_url(url),"",url)
        raw=dict(id=100,first_name="A",last_name="B",photo_200="https://evil.test/p",photo_100="https://sun1-1.vkuserphoto.ru/p")
        self.assertEqual(s.vk_profile(self.uid,raw)["photo_200"],raw["photo_100"])
        self.assertIsNone(s.vk_profile("demo:abc",raw))
        self.assertIsNone(s.vk_profile("vk:200",raw))
        self.assertIsNone(s.vk_profile(self.uid,dict(id=100,first_name="",last_name="X")))

    def test_v2_login_streak_milestone_and_promotion(self):
        self.act("login")
        self.assertEqual(self.p["cash"],650)
        with self.assertRaises(s.GameError):self.act("login")
        self.now+=86400
        s.refresh(self.p,self.now)
        self.act("login")
        self.assertEqual(self.p["login_streak"],2)
        self.assertEqual(self.p["cash"],850)
        self.p["subs"]=10
        self.act("milestone",item="10")
        self.assertEqual(self.p["cash"],950)
        with self.assertRaises(s.GameError):self.act("milestone",item="10")
        self.act("publish",genre="games",format="short")
        video=self.p["posts"][0]
        self.assertEqual(video["duration"],180)
        target=video["target"]
        views=video["views"]
        self.act("promote",item=video["id"])
        self.assertEqual(video["target"],target*165//100)
        self.assertGreater(video["views"],views)
        with self.assertRaises(s.GameError):self.act("promote",item=video["id"])

    def test_legacy_migration(self):
        # v1 player and post survive migration; old progress retains original curve.
        for key in ("login_day","login_streak","milestones"):
            self.p.pop(key,None)
        self.p["posts"]=[dict(id="legacy",genre="games",format="short",title="Old video",at=self.now-3600,duration=3600,target=300,conversion=.05,views=200,subs=10,likes=15,comments=1,revenue=32,viral=False,trending=False)]
        self.p.update(views=200,subs=10,likes=15,comments=1,revenue=32,cash=532)
        s.refresh(self.p,self.now)
        self.assertEqual(self.p["views"],300)
        self.assertEqual(self.p["subs"],15)
        self.assertEqual(self.p["cash"],548)
        self.assertEqual(self.p["login_day"],-1)
        self.assertEqual(self.p["milestones"],[])
        s.refresh(self.p,self.now+30)
        self.assertEqual(self.p["cash"],548)

    def test_studio_events_fixed_rewards_and_no_double_claim(self):
        self.p["count"]=2
        s.refresh(self.p,self.now)
        e=s.public_event(self.p)
        self.assertIsNotNone(e)
        option=e["options"][0]
        oldcash=self.p["cash"]
        oldenergy=self.p["energy"]
        self.act("event",item=e["id"],option=option["id"])
        self.assertEqual(self.p["cash"],oldcash+option["cash"])
        self.assertEqual(self.p["energy"],oldenergy-option["energy"])
        self.assertEqual(self.p["studio_boost"],option["boost"])
        self.assertEqual(self.p["events_done"],1)
        with self.assertRaises(s.GameError):self.act("event",item=e["id"],option=option["id"])
        s.refresh(self.p,self.now+5)
        self.assertIsNone(self.p["studio_event"])
        self.p["count"]+=3
        s.refresh(self.p,self.now+6)
        next_event=s.public_event(self.p)
        self.assertIsNotNone(next_event)
        self.assertNotEqual(next_event["id"],e["id"])
        self.act("skip_event",item=next_event["id"])
        s.refresh(self.p,self.now+7)
        self.assertIsNone(self.p["studio_event"])

    def test_studio_events_reject_forgery_and_low_energy(self):
        self.p["count"]=2
        s.refresh(self.p,self.now)
        e=s.public_event(self.p)
        option=e["options"][0]
        self.p["energy"]=0
        with self.assertRaises(s.GameError):self.act("event",item=e["id"],option=option["id"])
        with self.assertRaises(s.GameError):self.act("event",item=e["id"],option="forged")
        self.assertEqual(self.p["cash"],500)
        self.assertEqual(self.p["events_done"],0)

    def test_varied_cover_and_title_and_studio_boost(self):
        self.p["studio_boost"]=2
        self.act("publish",genre="sport",format="short")
        first=self.p["posts"][0]
        self.assertEqual(self.p["studio_boost"],1)
        self.now+=6
        self.act("publish",genre="sport",format="short")
        second=self.p["posts"][0]
        self.assertNotEqual(first["title"],second["title"])
        self.assertNotEqual(first["cover"],second["cover"])
        self.assertEqual(self.p["studio_boost"],0)
        self.assertEqual(len(s.GEAR),12)
        self.assertEqual(len(s.STAGES),14)
        self.assertEqual(s.cover_variant({"id":"legacy"}),s.cover_variant({"id":"legacy"}))

if __name__=="__main__":unittest.main()
