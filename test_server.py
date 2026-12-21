import json
import base64
import hashlib
import hmac
import os
import math
import random
import statistics
import tempfile
import time
import unittest
from pathlib import Path
from urllib.parse import urlencode

import server as s

class LegalDocumentsTest(unittest.TestCase):
    def test_public_read_only_documents(self):
        import threading
        import urllib.request
        import urllib.error
        from legal_documents import get_document
        with tempfile.TemporaryDirectory() as d:
            old=s.DB
            s.DB=Path(d)/"must-not-be-created.db"
            srv=s.ThreadingHTTPServer(("127.0.0.1",0),s.Handler)
            thread=threading.Thread(target=srv.serve_forever,daemon=True);thread.start()
            base="http://127.0.0.1:"+str(srv.server_address[1])
            try:
                for kind in ("rules","privacy"):
                    with urllib.request.urlopen(base+"/api/blogger?legal="+kind+"&format=json",timeout=3) as r:
                        self.assertEqual(r.status,200)
                        self.assertEqual(json.load(r),get_document(kind))
                        self.assertEqual(r.headers["Cache-Control"],"no-store")
                    with urllib.request.urlopen(base+"/api/blogger?legal="+kind,timeout=3) as r:
                        html=r.read().decode()
                        self.assertIn(get_document(kind)["title"],html)
                        self.assertIn("Акимов Василий Евгеньевич",html)
                        self.assertIn("https://vk.ru/blogger_game",html)
                        self.assertNotIn("<script",html)
                    with urllib.request.urlopen(base+"/"+kind,timeout=3) as r:
                        self.assertEqual(r.status,200)
                with self.assertRaises(urllib.error.HTTPError) as err:
                    urllib.request.urlopen(base+"/api/blogger?legal=unknown",timeout=3)
                self.assertEqual(err.exception.code,404)
                with self.assertRaises(urllib.error.HTTPError) as err:
                    urllib.request.urlopen(base+"/api/blogger?legal=rules&legal=privacy",timeout=3)
                self.assertEqual(err.exception.code,400)
                self.assertFalse(s.DB.exists())
            finally:srv.shutdown();srv.server_close();s.DB=old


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

    def test_v16_support_privacy_replay_and_limits(self):
        other="vk:101"
        s.save_player(self.db,other,s.new_player(other,self.now))
        req=dict(category="report",body="Проверка жалобы",target=other,request_id="00000000-0000-4000-8000-000000000001")
        self.act("support_submit",**req)
        self.act("support_submit",**req)
        self.assertEqual(len(s.public_support(self.db,self.uid)["tickets"]),1)
        self.assertEqual(s.public_support(self.db,other)["tickets"],[])
        self.assertFalse(s.public_support(self.db,"demo:abc")["enabled"])
        with self.assertRaises(s.GameError):s.support_submit(self.db,"demo:abc",req,self.now)
        with self.assertRaises(s.GameError):self.act("support_submit",**dict(req,body="Изменённый текст"))
        with self.assertRaises(s.GameError):self.act("support_submit",**dict(req,target=self.uid,request_id="00000000-0000-4000-8000-000000000002"))
        for j in (2,3):
            self.act("support_submit",**dict(req,request_id="00000000-0000-4000-8000-00000000000"+str(j)))
        with self.assertRaises(s.GameError):self.act("support_submit",**dict(req,request_id="00000000-0000-4000-8000-000000000004"))
        ticket=s.public_support(self.db,self.uid)["tickets"][0]
        self.assertEqual(s.admin_support(self.db)["open"],3)
        reply=dict(ticket_id=ticket["id"],reply="Спасибо, проверим.",request_id="00000000-0000-4000-8000-000000000005")
        s.admin_support_reply(self.db,other,reply,self.now)
        s.admin_support_reply(self.db,other,reply,self.now)
        self.assertEqual(s.admin_support(self.db)["open"],2)
        self.assertEqual(s.public_support(self.db,self.uid)["tickets"][0]["reply"],reply["reply"])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM admin_log WHERE request_id=?",(reply["request_id"],)).fetchone()[0],1)

    def test_v16_banned_users_hidden_in_rank(self):
        other="vk:101"
        q=s.new_player(other,self.now)
        q["subs"]=1000
        q["week_views"]=200
        s.save_player(self.db,other,q)
        state=s.public_state(self.db,self.uid,self.p,self.now)
        self.assertTrue(any(x["id"]==other for x in state["ranking"]))
        self.db.execute("INSERT INTO admin_bans(uid,reason,created) VALUES(?,?,?)",(other,"test",self.now))
        state=s.public_state(self.db,self.uid,self.p,self.now)
        self.assertFalse(any(x["id"]==other for x in state["ranking"]))
        self.assertEqual(state["place"],1)

    def test_v12_title_cover_validation_and_legacy_clients(self):
        for args in (dict(title="x"),dict(title="a"*65),dict(title="abc\u202e"),dict(title=42),
                     dict(title="    "),dict(title=".."),dict(cover=True),dict(cover=5),dict(cover="1"),dict(cover=None)):
            with self.assertRaises(s.GameError):self.act("publish",genre="games",format="short",**args)
        self.assertEqual(self.p["count"],0)
        self.assertEqual(self.p["energy"],100)
        self.act("publish",genre="games",format="short",title="  Мой   новый ролик 🎮  ",cover=4)
        v=self.p["posts"][0]
        self.assertEqual(v["title"],"Мой новый ролик 🎮")
        self.assertEqual(v["cover"],4)
        self.assertEqual(v["duration"],2700)
        self.assertIn("source_mix",v)
        state=s.public_state(self.db,self.uid,self.p,self.now)
        shown=state["player"]["posts"][0]
        self.assertEqual(state["cover_count"],5)
        self.assertEqual(shown["title"],v["title"])
        self.assertEqual(shown["cover"],4)
        self.assertNotIn("source_mix",shown)
        self.assertNotIn("retention_goal",shown)
        self.assertNotIn("promotion_extra",shown)
        self.assertEqual(sum(shown["analytics"]["sources"].values()),v["views"])
        self.assertEqual(shown["analytics"]["sources"]["followers"],0)
        # New server still accepts legacy publish requests without title/cover.
        self.now+=s.PUBLISH_COOLDOWN
        s.refresh(self.p,self.now)
        self.act("publish",genre="games",format="short")
        self.assertNotEqual(self.p["posts"][0]["cover"],4)
        self.assertTrue(self.p["posts"][0]["title"])

    def test_v12_source_allocation_has_no_inflation_or_backwards_counts(self):
        self.p["subs"]=6000
        self.act("publish",genre="tech",format="video")
        v=self.p["posts"][0]
        self.assertEqual(sum(v["source_mix"].values()),100)
        self.assertGreater(v["source_mix"]["followers"],0)
        prev={k:0 for k in s.SOURCE_KEYS}
        for n in range(401):
            v["views"]=n
            analytics=s.video_analytics(v)
            sources=analytics["sources"]
            self.assertEqual(sum(sources.values()),n)
            for k in prev:self.assertGreaterEqual(sources[k],prev[k])
            self.assertEqual(analytics["retention"] is None,n<15)
            prev=sources
        self.assertTrue(20<=v["retention_goal"]<=72)
        v["views"]=250_000_000
        self.assertEqual(sum(s.video_analytics(v)["sources"].values()),v["views"])
        v.pop("source_mix")
        self.assertIsNone(s.video_analytics(v))

    def test_v12_paid_promotion_separated_without_changing_original_reach(self):
        self.p.update(subs=6000,cash=10000)
        s.refresh(self.p,self.now)
        c=self.p["brand_contract"]
        self.act("brand_accept",item=c["id"])
        self.act("publish",genre=c["genre"],format="video",title="Мой обзор",cover=0)
        v=self.p["posts"][0];original=v["target"]
        snapshot=c["entries"][0].copy()
        self.now+=120
        s.refresh(self.p,self.now)
        before=s.video_analytics(v)["sources"].copy()
        self.act("promote",item=v["id"])
        self.assertGreater(v["target"],original)
        self.assertEqual(v["promotion_extra"],v["target"]-original)
        self.assertEqual(s.video_analytics(v)["sources"]["promotion"],0)
        self.assertEqual(snapshot,c["entries"][0])
        base=v["views"]
        last=before|{"promotion":0}
        for n in range(base,v["target"]+1):
            v["views"]=n
            current=s.video_analytics(v)["sources"]
            self.assertEqual(sum(current.values()),n)
            self.assertTrue(all(current[k]>=last[k] for k in last))
            last=current
        self.assertEqual(last["promotion"],v["target"]-original)
        self.assertEqual(sum(last[k] for k in s.SOURCE_KEYS),original)
        self.assertEqual(s.post_views_at(snapshot,self.now+100000),original)

    def test_v11_varied_but_bounded_reach(self):
        self.p["subs"]=450
        self.p["gear"]=2
        rng=random.Random(920)
        results=[s.make_reach(self.p,s.GENRES[0],s.FORMATS[0],False,False,rng) for _ in range(5000)]
        counts={k:sum(r[2]==k for r in results) for k in ("weak","normal","good","viral")}
        self.assertTrue(800<counts["weak"]<1400)
        self.assertTrue(20<counts["viral"]<90)
        self.assertLess(statistics.mean(r[0] for r in results),210)
        self.assertLess(statistics.median(r[0] for r in results),200)
        for pattern in s.GROWTH_CURVES:
            shares=[s.distribution(x/100,pattern) for x in range(101)]
            self.assertEqual(shares[0],0)
            self.assertEqual(shares[-1],1)
            self.assertEqual(shares,sorted(shares))
        self.assertLess(s.distribution(.35,"late"),s.distribution(.35,"burst"))

    def test_v11_hidden_outcome_and_immutable_brand_curve(self):
        self.p.update(subs=1000,cash=3000)
        s.refresh(self.p,self.now)
        c=self.p["brand_contract"]
        self.act("brand_accept",item=c["id"])
        self.act("publish",genre=c["genre"],format="short")
        v=self.p["posts"][0]
        snap=c["entries"][0]
        self.assertEqual(snap["growth_pattern"],v["growth_pattern"])
        self.assertEqual(s.post_views_at(snap,self.now+900),s.post_views_at(v,self.now+900))
        v["viral"]=True
        v["notice_viral"]=False
        state=s.public_state(self.db,self.uid,self.p,self.now)["player"]["posts"][0]
        self.assertFalse(state["viral"])
        self.assertEqual(state["momentum"],"testing")
        self.assertNotIn("quality",state)
        self.assertNotIn("growth_pattern",state)
        self.assertNotIn("unsub_planned",state)
        self.assertNotIn("fan_roster",state)
        old_reach=s.post_views_at(snap,self.now+900)
        self.act("promote",item=v["id"])
        self.assertEqual(s.post_views_at(snap,self.now+900),old_reach)

    def test_v11_unsubs_once_and_persistent_achievement(self):
        self.p["subs"]=1000
        self.act("publish",genre="games",format="short")
        v=self.p["posts"][0]
        v.update(quality="weak",unsub_planned=1,target=8,conversion=.006)
        s.refresh(self.p,self.now+2700)
        self.assertEqual(v["unsubs"],1)
        self.assertEqual(self.p["subs"],999)
        self.assertEqual(self.p["subs_peak"],1000)
        self.assertEqual(self.p["unsubs"],1)
        s.refresh(self.p,self.now+2800)
        self.assertEqual(self.p["subs"],999)
        self.assertEqual(self.p["unsubs"],1)
        s.save_player(self.db,self.uid,self.p)
        self.p=s.load_player(self.db,self.uid,self.now+2900)
        s.refresh(self.p,self.now+2900)
        self.assertEqual(self.p["unsubs"],1)
        state=s.public_state(self.db,self.uid,self.p,self.now+2900)
        self.assertTrue(next(x["earned"] for x in state["plaques"] if x["minimum"]==1000))
        self.act("milestone",item="1000")
        with self.assertRaises(s.GameError):self.act("milestone",item="1000")

    def test_v11_old_posts_not_rewritten_and_fans_stable(self):
        self.p["subs"]=150
        self.act("publish",genre="games",format="short")
        v=self.p["posts"][0]
        v["comments"]=1
        first=s.comment_entries(v)
        v["comments"]=12
        full=s.comment_entries(v)
        self.assertEqual(first,full[:1])
        self.assertEqual(len({x["text"] for x in full}),12)
        self.assertEqual(len({x["name"] for x in full}),12)
        self.assertEqual({x["name"] for x in full if x["kind"]=="fan"}&set(v["fan_roster"]),{x["name"] for x in full if x["kind"]=="fan"})
        another=dict(v,id="different",comments=12)
        real_fans={x["name"] for x in full if x["kind"]=="fan"}
        another_fans={x["name"] for x in s.comment_entries(another) if x["kind"]=="fan"}
        self.assertTrue(real_fans&another_fans)
        old=dict(v);old.pop("audience_v11");old.pop("growth_pattern")
        old["quality"]="weak";old["reputation_done"]=False
        old["target"]=old["views"]
        old_comments=s.comment_entries(old)
        self.assertTrue(all("kind" not in x for x in old_comments))
        old_subs=self.p["subs"]
        s.finish_reputation(self.p,old,self.now+2700)
        self.assertEqual(self.p["subs"],old_subs)
        self.assertEqual(s.comment_entries(old),old_comments)

    def test_v10_legacy_and_cosmetics(self):
        for key in ("series","decor_owned","decor_equipped"):self.p.pop(key)
        before=(self.p["cash"],self.p["subs"],self.p["count"])
        s.refresh(self.p,self.now)
        self.assertEqual(before,(self.p["cash"],self.p["subs"],self.p["count"]))
        self.act("decor_buy",item="hood_mint")
        self.assertEqual(self.p["cash"],before[0]-250)
        self.assertEqual(self.p["decor_equipped"]["hood"],"hood_mint")
        for key in ("hood_mint","season_games","chair_blue"):
            with self.assertRaises(s.GameError):self.act("decor_buy",item=key)
        self.act("decor_reset",item="hood")
        self.assertNotIn("hood",self.p["decor_equipped"])
        self.act("decor_equip",item="hood_mint")

    def test_v10_series_and_validation(self):
        with self.assertRaises(s.GameError):self.act("series_create",item="games")
        self.p["subs"]=100
        self.act("series_create",item="games")
        with self.assertRaises(s.GameError):self.act("series_create",item="games")
        for args in (dict(genre="life",format="short",series_id="games"),dict(genre="games",format="short",idea=[]),dict(genre="games",format="short",series_id={})):
            with self.assertRaises(s.GameError):self.act("publish",**args)
        self.assertEqual(self.p["count"],0)
        self.act("publish",genre="games",format="short",series_id="games",idea="challenge",style="dynamic")
        self.assertEqual(self.p["series"]["games"]["episodes"],1)
        self.assertEqual(self.p["posts"][0]["episode"],1)
        self.assertEqual(self.p["posts"][0]["duration"],2700)
        self.assertLessEqual(self.p["posts"][0]["conversion"],.018)

    def test_v10_season_caps_leagues_rewards(self):
        sid=s.season_id(self.now)
        self.now=sid*s.SEASON_PERIOD+3600
        theme=s.season_genre(sid)
        self.p["subs"]=100
        for _ in range(9):s.season_score(self.db,self.uid,self.p,theme,self.now)
        self.p["subs"]=100000
        s.save_player(self.db,self.uid,self.p)
        t=s.public_season(self.db,self.uid,self.p,self.now)
        self.assertEqual((t["points"],t["day_count"],t["league"],t["place"]),(10,5,"Бронзовая",1))
        cash=self.p["cash"]
        self.act("season_claim",item=f"{sid}:0")
        self.assertEqual(self.p["cash"],cash+150)
        for key in (f"{sid}:0",f"{sid}:1",f"{sid+1}:0"):
            with self.assertRaises(s.GameError):self.act("season_claim",item=key)
        # Earn a full season goal and claim after the boundary.
        for day in range(1,4):
            for _ in range(5):s.season_score(self.db,self.uid,self.p,theme,sid*s.SEASON_PERIOD+day*86400)
        after=(sid+1)*s.SEASON_PERIOD
        self.assertTrue(any(x["exclusive"] for x in s.public_season(self.db,self.uid,self.p,after)["pending"]))
        s.action(self.db,self.uid,self.p,dict(action="season_claim",item=f"{sid}:2"),after)
        self.assertIn("season_"+theme,self.p["decor_owned"])
        self.assertEqual(s.public_season(self.db,self.uid,self.p,after)["points"],0)
        self.assertEqual(self.p["subs"],100000)

    def test_v10_brand_package_fixed(self):
        self.p["subs"]=1200
        s.refresh(self.p,self.now)
        c=self.p["brand_contract"]
        pkg=c["packages"][1].copy()
        with self.assertRaises(s.GameError):self.act("brand_accept",item=c["id"],package="fake")
        self.act("brand_accept",item=c["id"],package=pkg["id"],reward=1000000000)
        self.assertEqual(c["reward"],pkg["reward"])
        self.assertEqual(c["ends"],self.now+43200)
        self.assertEqual(c["required_count"],1)

    def test_v9_notifications_plaques_and_legacy_save(self):
        # A legacy account gets already-earned plaques, but no retroactive money or unread alerts.
        self.p.pop("plaques_seen")
        self.p.pop("notices")
        self.p["subs"]=499
        cash=self.p["cash"]
        s.refresh(self.p,self.now)
        self.assertEqual(self.p["notices"],[])
        self.assertEqual(self.p["cash"],cash)
        self.assertEqual(self.p["plaques_seen"],["first100"])
        self.p["subs"]=500
        s.refresh(self.p,self.now)
        self.assertEqual(len(self.p["notices"]),1)
        self.assertEqual(self.p["notices"][0]["kind"],"award")
        self.assertEqual(self.p["cash"],cash)
        s.refresh(self.p,self.now+1)
        self.assertEqual(len(self.p["notices"]),1)
        self.act("notices_read")
        self.assertTrue(self.p["notices"][0]["read"])
        s.save_player(self.db,self.uid,self.p)
        self.p=s.load_player(self.db,self.uid,self.now)
        s.refresh(self.p,self.now+2)
        self.assertTrue(self.p["notices"][0]["read"])
        state=s.public_state(self.db,self.uid,self.p,self.now)
        self.assertEqual(state["version"],22)
        self.assertEqual(sum(a["earned"] for a in state["plaques"]),2)

    def test_v9_view_alerts_and_stable_comments(self):
        self.act("publish",genre="games",format="short")
        v=self.p["posts"][0]
        v.update(target=600,viral=True,notice_views=0,notice_viral=False,views=0,initial_share=0)
        s.refresh(self.p,self.now)
        self.assertFalse(any(n["kind"]=="viral" for n in self.p["notices"]))
        s.refresh(self.p,self.now+v["duration"])
        alerts=[n for n in self.p["notices"] if n.get("post")==v["id"]]
        self.assertEqual(len(alerts),1)
        self.assertEqual(alerts[0]["kind"],"viral")
        self.assertIn("600",alerts[0]["body"])
        s.refresh(self.p,self.now+v["duration"]+60)
        self.assertEqual(1,len([n for n in self.p["notices"] if n.get("post")==v["id"]]))
        v["comments"]=3
        first=s.comment_entries(v)
        v["comments"]=20
        more=s.comment_entries(v)
        self.assertEqual(first,more[:3])
        self.assertEqual(len(more),12)
        self.assertEqual(len({c["name"] for c in more}),12)
        self.assertEqual(len({c["text"] for c in more}),12)
        self.assertEqual(s.video_comments(v),[c["text"] for c in more[:5]])

    def test_v9_five_covers_no_recent_repeats(self):
        covers=[]
        for i in range(5):
            self.p["energy"]=100
            self.act("publish",genre="food",format="short")
            covers.append(self.p["posts"][0]["cover"])
            self.now+=s.PUBLISH_COOLDOWN
            s.refresh(self.p,self.now)
        self.assertEqual(set(covers),set(range(5)))
        self.assertEqual(s.cover_variant({"id":"legacy","cover":2}),2)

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
        self.assertGreaterEqual(self.p["cash"],first_cash)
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
        self.now+=s.PUBLISH_COOLDOWN+1
        self.act("publish",genre="food",format="live")
        self.now+=s.PUBLISH_COOLDOWN+1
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
        self.assertEqual(video["duration"],2700)
        target=video["target"]
        views=video["views"]
        self.act("promote",item=video["id"])
        self.assertEqual(video["target"],views+math.ceil((target-views)*s.PROMOTE_FACTOR))
        self.assertEqual(video["views"],views)
        s.refresh(self.p,self.now+video["duration"])
        self.assertEqual(video["views"],video["target"])
        with self.assertRaises(s.GameError):self.act("promote",item=video["id"])

    def test_legacy_migration(self):
        # Old credited statistics stay; only pending distribution moves to the slower curve.
        for key in ("login_day","login_streak","milestones"):
            self.p.pop(key,None)
        self.p["posts"]=[dict(id="legacy",genre="games",format="short",title="Old video",at=self.now-3600,duration=3600,target=300,conversion=.05,views=200,subs=10,likes=15,comments=1,revenue=32,viral=False,trending=False)]
        self.p.update(views=200,subs=10,likes=15,comments=1,revenue=32,cash=532)
        s.refresh(self.p,self.now)
        self.assertEqual(self.p["views"],200)
        self.assertEqual(self.p["subs"],10)
        self.assertEqual(self.p["cash"],532)
        self.assertEqual(self.p["login_day"],-1)
        self.assertEqual(self.p["milestones"],[])
        s.refresh(self.p,self.now+2700)
        self.assertEqual(self.p["views"],236)
        self.assertEqual(self.p["subs"],10)
        self.assertEqual(self.p["cash"],533)
        s.refresh(self.p,self.now+2701)
        self.assertEqual(self.p["cash"],533)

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
        self.now+=s.PUBLISH_COOLDOWN+1
        self.act("publish",genre="sport",format="short")
        second=self.p["posts"][0]
        self.assertNotEqual(first["title"],second["title"])
        self.assertNotEqual(first["cover"],second["cover"])
        self.assertEqual(self.p["studio_boost"],0)
        self.assertEqual(len(s.GEAR),12)
        self.assertEqual(len(s.STAGES),14)
        self.assertEqual(s.cover_variant({"id":"legacy"}),s.cover_variant({"id":"legacy"}))

    def test_slow_growth_and_weekly_reset(self):
        self.now=s.week_start(self.now)+3600
        s.refresh(self.p,self.now)
        self.p["subs"]=450
        self.p["gear"]=2
        rng=random.Random(23)
        sample=[s.make_reach(self.p,s.GENRES[0],s.FORMATS[0],False,False,rng)[0] for _ in range(500)]
        self.assertGreater(statistics.median(sample),80)
        self.assertLess(statistics.median(sample),200)
        self.act("publish",genre="games",format="short")
        v=self.p["posts"][0]
        self.assertLessEqual(v["views"],max(1,int(v["target"]*.035)))
        self.assertEqual(v["subs"],int(v["views"]*v["conversion"]))
        self.assertGreaterEqual(v["conversion"],.006)
        self.assertLessEqual(v["conversion"],.018)
        first=v["views"]
        s.refresh(self.p,self.now+600)
        self.assertGreater(v["views"],first)
        self.assertLess(v["views"],v["target"])
        s.refresh(self.p,self.now+2700)
        self.assertEqual(v["views"],v["target"])
        self.assertEqual(v["subs"],int(v["target"]*v["conversion"]))
        self.assertEqual(self.p["week_views"],v["target"])
        s.save_player(self.db,self.uid,self.p)
        state=s.public_state(self.db,self.uid,self.p,self.now+2700)
        self.assertEqual(state["weekly"][0]["views"],v["target"])
        self.assertNotIn("rpm",state["player"]["posts"][0])
        self.assertEqual(state["player"]["posts"][0]["delivery_progress"],100)
        self.now=s.week_start(self.now)+604800
        s.refresh(self.p,self.now)
        self.assertEqual(self.p["week_views"],0)
        s.save_player(self.db,self.uid,self.p)
        self.assertEqual(s.public_state(self.db,self.uid,self.p,self.now)["weekly"],[])

    def test_multiplayer_battle_and_single_reward(self):
        other=s.new_player("vk:200",self.now)
        self.p["subs"]=200
        other["subs"]=230
        s.refresh(other,self.now)
        s.save_player(self.db,self.uid,self.p)
        s.save_player(self.db,"vk:200",other)
        self.act("battle_invite",target="vk:200")
        battle=self.db.execute("SELECT id FROM battles").fetchone()[0]
        self.assertEqual(s.public_battles(self.db,"vk:200",self.now)[0]["incoming"],True)
        with self.assertRaises(s.GameError):self.act("battle_accept",item=battle)
        with self.assertRaises(s.GameError):self.act("battle_invite",target="vk:200")
        s.action(self.db,"vk:200",other,dict(action="battle_accept",item=battle),self.now)
        self.act("publish",genre="games",format="short")
        s.action(self.db,"vk:200",other,dict(action="publish",genre="tech",format="video"),self.now)
        raw=self.db.execute("SELECT post FROM battle_entries WHERE uid=?",(self.uid,)).fetchone()[0]
        self.act("promote",item=self.p["posts"][0]["id"])
        self.assertEqual(self.db.execute("SELECT post FROM battle_entries WHERE uid=?",(self.uid,)).fetchone()[0],raw)
        self.now+=s.PUBLISH_COOLDOWN+1
        self.act("publish",genre="sport",format="short")
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM battle_entries").fetchone()[0],2)
        with self.assertRaises(s.GameError):self.act("battle_claim",item=battle)
        self.now+=86400
        me=s.public_battles(self.db,self.uid,self.now)[0]
        them=s.public_battles(self.db,"vk:200",self.now)[0]
        self.assertEqual(me["status"],"finished")
        self.assertEqual(me["mine"],them["theirs"])
        self.assertIn(me["reward"]+them["reward"],(400,600))
        cash=self.p["cash"]
        self.act("battle_claim",item=battle)
        self.assertEqual(self.p["cash"],cash+me["reward"])
        self.assertEqual(self.p["battles_played"],1)
        self.assertEqual(self.p["battle_wins"],int(me["reward"]==500))
        with self.assertRaises(s.GameError):self.act("battle_claim",item=battle)
        s.action(self.db,"vk:200",other,dict(action="battle_claim",item=battle),self.now)
        self.assertEqual(other["battles_played"],1)

    def test_battle_requires_both_entries_and_similar_channels(self):
        other=s.new_player("vk:200",self.now)
        self.p["subs"]=100
        s.save_player(self.db,self.uid,self.p)
        other["subs"]=301
        s.save_player(self.db,"vk:200",other)
        with self.assertRaises(s.GameError):self.act("battle_invite",target="vk:200")
        other["subs"]=200
        s.refresh(other,self.now)
        s.save_player(self.db,"vk:200",other)
        self.act("battle_invite",target="vk:200")
        battle=self.db.execute("SELECT id FROM battles").fetchone()[0]
        s.action(self.db,"vk:200",other,dict(action="battle_accept",item=battle),self.now)
        self.act("publish",genre="games",format="short")
        self.now+=86401
        self.assertEqual(s.public_battles(self.db,self.uid,self.now)[0]["reward"],0)
        self.act("battle_claim",item=battle)
        self.assertEqual(self.p["battles_played"],0)

    def test_specialty_and_reputation_are_persistent_and_capped(self):
        self.p["genre_xp"]["games"]=2
        old=self.p["reputation"]
        self.act("publish",genre="games",format="short")
        v=self.p["posts"][0]
        self.assertEqual(self.p["genre_xp"]["games"],3)
        self.assertEqual(s.specialty(self.p,"games")["bonus"],3)
        self.assertEqual(self.p["reputation"],old)
        self.assertNotIn("quality",s.public_state(self.db,self.uid,self.p,self.now)["player"]["posts"][0])
        v["quality"]="weak"
        s.refresh(self.p,self.now+2700)
        self.assertEqual(self.p["reputation"],old-2)
        self.assertEqual(v["reputation_change"],-2)
        s.refresh(self.p,self.now+2701)
        self.assertEqual(self.p["reputation"],old-2)
        self.assertEqual(s.public_state(self.db,self.uid,self.p,self.now+2701)["player"]["posts"][0]["quality"],"weak")
        self.p["genre_xp"]["games"]=10000
        self.assertEqual(s.specialty(self.p,"games")["bonus"],15)

    def test_career_migration_counts_existing_posts_without_changing_rep(self):
        self.act("publish",genre="games",format="short")
        v=self.p["posts"][0]
        v.pop("quality",None)
        v.pop("reputation_done",None)
        for k in ("genre_xp","reputation","team","studio_theme","brand_contract","brand_day","tournament_medals"):
            self.p.pop(k,None)
        self.p.update(gear=2,cash=900,subs=450)
        s.refresh(self.p,self.now+1)
        self.assertEqual(self.p["genre_xp"]["games"],1)
        self.assertEqual(self.p["reputation"],50)
        self.assertEqual(self.p["gear"],2)
        self.assertEqual(self.p["cash"],900)
        self.assertIsNotNone(self.p["brand_contract"])
        s.refresh(self.p,self.now+2700)
        self.assertEqual(self.p["reputation"],50)
        self.assertEqual(self.p["genre_xp"]["games"],1)

    def test_staff_hire_and_studio_themes(self):
        with self.assertRaises(s.GameError):self.act("hire",item="editor")
        with self.assertRaises(s.GameError):self.act("studio_theme",item="neon")
        self.p.update(cash=20000,subs=6000,gear=4)
        self.act("hire",item="editor")
        self.assertEqual(self.p["cash"],19300)
        with self.assertRaises(s.GameError):self.act("hire",item="editor")
        for role in ("writer","manager","producer"):self.act("hire",item=role)
        self.assertEqual(len(self.p["team"]),4)
        self.act("studio_theme",item="warm")
        self.assertEqual(self.p["studio_theme"],"warm")
        with self.assertRaises(s.GameError):self.act("studio_theme",item="panorama")
        self.act("publish",genre="tech",format="short")
        self.assertEqual(self.p["energy"],91)
        self.assertEqual(s.public_state(self.db,self.uid,self.p,self.now)["formats"][0]["energy"],9)
        self.assertLessEqual(self.p["posts"][0]["conversion"],.018)

    def test_brand_contract_progress_organic_only_and_single_reward(self):
        self.p.update(subs=450,cash=1000)
        s.refresh(self.p,self.now)
        c=self.p["brand_contract"]
        oldcash=self.p["cash"]
        self.assertEqual(c["status"],"offered")
        with self.assertRaises(s.GameError):self.act("brand_claim",item=c["id"])
        self.act("brand_accept",item=c["id"])
        # Deterministic threshold for this test: exercise a completed contract reliably.
        c["required_views"]=1
        self.act("publish",genre=c["genre"],format="short")
        self.assertEqual(len(c["entries"]),1)
        self.assertEqual(c["status"],"complete")
        raw=dict(c["entries"][0])
        self.act("promote",item=self.p["posts"][0]["id"])
        self.assertEqual(c["entries"][0],raw)
        self.assertNotIn("brand_contract",s.public_state(self.db,self.uid,self.p,self.now)["player"])
        self.assertNotIn("entries",s.public_brand(self.p,self.now))
        cash_before_claim=self.p["cash"]
        self.act("brand_claim",item=c["id"])
        self.assertEqual(self.p["cash"],cash_before_claim+c["reward"])
        self.assertEqual(self.p["brands_done"],1)
        with self.assertRaises(s.GameError):self.act("brand_claim",item=c["id"])

    def test_brand_offline_deadline_and_offer_expiry(self):
        self.p.update(subs=450,cash=1000)
        s.refresh(self.p,self.now)
        c=self.p["brand_contract"]
        self.act("brand_accept",item=c["id"])
        ends=c["ends"]
        # Publish one minute before expiry. All later views must be excluded.
        self.now=ends-60
        s.refresh(self.p,self.now)
        self.act("publish",genre=c["genre"],format="video")
        snapshot=c["entries"][0]
        count,deadline_views=s.brand_progress(c,ends)
        c["required_views"]=deadline_views+1
        s.refresh(self.p,ends+36000)
        self.assertEqual(c["status"],"expired")
        self.assertEqual(s.brand_progress(c,ends+36000),(count,deadline_views))
        self.assertGreater(s.post_views_at(snapshot,ends+36000),deadline_views)
        with self.assertRaises(s.GameError):s.brand_action(self.p,dict(action="brand_claim",item=c["id"]),ends+36000)

    def test_tournament_results_include_offline_and_are_scoped_and_atomic(self):
        week=s.week_start(self.now)
        self.now=week+604800-120
        s.refresh(self.p,self.now)
        s.finalize_tournaments(self.db,self.now)
        self.p.update(subs=450,week_views=0,week_league="bronze",week_subs=450)
        self.act("publish",genre="games",format="video")
        v=self.p["posts"][0]
        expected=s.post_views_at(v,week+604800)
        s.save_player(self.db,self.uid,self.p)
        for uid,score in (("vk:200",expected+100),("vk:300",1),("demo:abc",expected+10000)):
            q=s.new_player(uid,self.now);q["subs"]=350;s.refresh(q,self.now)
            q["week_views"]=score
            s.save_player(self.db,uid,q)
        next_week=week+604800
        s.finalize_tournaments(self.db,next_week)
        result=s.public_tournament(self.db,self.uid,next_week)
        self.assertEqual(result["pending"][0]["place"],2)
        self.assertEqual(result["pending"][0]["score"],expected)
        self.assertEqual(result["winners"][0]["name"],"Мой канал")
        self.assertEqual(len(result["winners"]),3)
        self.assertEqual(len(s.public_tournament(self.db,"demo:abc",next_week)["winners"]),1)
        cash=self.p["cash"]
        s.refresh(self.p,next_week)
        cash=self.p["cash"]
        s.tournament_claim(self.db,self.uid,self.p,dict(item=str(week)),next_week)
        self.assertEqual(self.p["cash"],cash+900)
        self.assertEqual(self.p["tournament_medals"]["2"],1)
        with self.assertRaises(s.GameError):s.tournament_claim(self.db,self.uid,self.p,dict(item=str(week)),next_week)
        s.finalize_tournaments(self.db,next_week+100)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM tournament_results").fetchone()[0],4)

    def test_league_lock_and_scoped_rank(self):
        week=s.week_start(self.now)
        entries=[("vk:201",990,300),("vk:202",1000,900),("demo:abc",990,1000)]
        for uid,subs,score in entries:
            q=s.new_player(uid,self.now)
            q["subs"]=subs
            s.refresh(q,self.now)
            q["week_views"]=score
            s.save_player(self.db,uid,q)
        uid="vk:201"
        q=s.load_player(self.db,uid,self.now)
        self.assertEqual(q["week_league"],"bronze")
        q["subs"]=1100
        s.refresh(q,self.now+1)
        s.save_player(self.db,uid,q)
        self.assertEqual(q["week_league"],"bronze")
        state=s.public_state(self.db,uid,q,self.now+1)
        self.assertEqual(state["week_place"],1)
        self.assertEqual([x["id"] for x in state["weekly"]],[uid])
        self.assertEqual(state["tournament"]["league_subs"],990)
        s.refresh(q,week+604800)
        self.assertEqual(q["week_league"],"silver")
        self.assertEqual(q["week_subs"],1100)

    def test_prizes_and_past_goals_per_league(self):
        wk=s.week_start(self.now)
        s.finalize_tournaments(self.db,self.now)
        for uid,subs,score in [(self.uid,500,1300),("vk:201",10000,30000),("vk:202",600,1000)]:
            q=s.new_player(uid,self.now)
            q["subs"]=subs
            s.refresh(q,self.now)
            q["week_views"]=score
            s.save_player(self.db,uid,q)
        # Legacy earned reward must remain immutable.
        self.db.execute("INSERT INTO tournament_results(week,uid,scope,place,name,score,reward) VALUES(?,?,?,?,?,?,?)",(wk-604800,self.uid,"vk",1,"Старый",500,1500))
        later=wk+604800
        s.finalize_tournaments(self.db,later)
        rows=self.db.execute("SELECT uid,reward,league FROM tournament_results WHERE week=? ORDER BY uid",(wk,)).fetchall()
        self.assertEqual([tuple(r) for r in rows],[(self.uid,1500,"bronze"),("vk:201",18000,"gold"),("vk:202",900,"bronze")])
        q=s.load_player(self.db,self.uid,later)
        s.refresh(q,later)
        g=s.public_weekly_goal(self.db,self.uid,q,later)
        self.assertEqual(g["pending"][0]["reward"],300)
        cash=q["cash"]
        s.weekly_goal_claim(self.db,self.uid,q,{"item":str(wk)},later)
        self.assertEqual(q["cash"],cash+300)
        with self.assertRaises(s.GameError):s.weekly_goal_claim(self.db,self.uid,q,{"item":str(wk)},later)
        with self.assertRaises(s.GameError):s.weekly_goal_claim(self.db,"vk:202",q,{"item":str(wk)},later)
        cash=q["cash"]
        s.tournament_claim(self.db,self.uid,q,{"item":str(wk-604800)},later)
        self.assertEqual(q["cash"],cash+1500)
        s.finalize_tournaments(self.db,later+1)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM tournament_results").fetchone()[0],4)

    def test_current_goal_and_daily_scale(self):
        q=s.new_player("vk:901",self.now)
        q["subs"]=10000
        s.refresh(q,self.now)
        self.assertEqual(q["daily_reward"],800)
        g=s.public_weekly_goal(self.db,"vk:901",q,self.now)
        self.assertEqual((g["target"],g["reward"]),(18120,3600))
        with self.assertRaises(s.GameError):s.weekly_goal_claim(self.db,"vk:901",q,{"item":str(g["week"])},self.now)
        q["week_views"]=g["target"]
        q["subs"]=30000
        s.refresh(q,self.now+1)
        self.assertEqual(q["daily_reward"],800)
        cash=q["cash"]
        s.weekly_goal_claim(self.db,"vk:901",q,{"item":str(g["week"])},self.now+1)
        self.assertEqual(q["cash"],cash+3600)
        q["daily_count"]=3
        cash=q["cash"]
        s.action(self.db,"vk:901",q,{"action":"daily"},self.now+1)
        self.assertEqual(q["cash"],cash+800)
        s.refresh(q,self.now+86400)
        self.assertEqual(q["daily_reward"],1600)

    def test_battle_reward_snapshot_and_wins(self):
        other=s.new_player("vk:200",self.now)
        self.p["subs"]=30000
        other["subs"]=15000
        s.refresh(other,self.now)
        s.save_player(self.db,self.uid,self.p)
        s.save_player(self.db,"vk:200",other)
        self.act("battle_invite",target="vk:200")
        b=s.public_battles(self.db,self.uid,self.now)[0]
        self.assertEqual((b["prize_win"],b["prize_draw"],b["prize_loss"],b["prize_subs"]),(4500,1800,900,15000))
        self.p["subs"]=100000
        other["subs"]=110000
        s.save_player(self.db,self.uid,self.p)
        s.save_player(self.db,"vk:200",other)
        s.battle_action(self.db,"vk:200",other,{"action":"battle_accept","item":b["id"]},self.now)
        self.act("publish",genre="games",format="short")
        s.action(self.db,"vk:200",other,dict(action="publish",genre="tech",format="video"),self.now)
        self.now+=86401
        result=s.public_battles(self.db,self.uid,self.now)[0]
        self.assertIn(result["reward"],(4500,1800,900))
        self.assertEqual(result["prize_win"],4500)
        cash=self.p["cash"]
        self.act("battle_claim",item=b["id"])
        self.assertEqual(self.p["cash"],cash+result["reward"])
        self.assertEqual(self.p["battle_wins"],int(result["mine"]>result["theirs"]))
        with self.assertRaises(s.GameError):self.act("battle_claim",item=b["id"])
        self.db.execute("INSERT INTO battles(id,sender,receiver,created,status) VALUES(?,?,?,?,?)",("legacy","vk:300","vk:400",self.now,"pending"))
        self.assertEqual(tuple(self.db.execute("SELECT prize_win,prize_draw,prize_loss FROM battles WHERE id='legacy'").fetchone()),(500,200,100))

    def test_v6_schema_migration_preserves_data(self):
        import json
        old_db=s.DB
        s.DB=Path(self.temp.name)/"v6.db"
        try:
            q=s.new_player("vk:600",self.now)
            q.update(subs=12500,cash=123456,week_views=7654)
            with s.connect() as db:
                db.execute("CREATE TABLE creators(uid TEXT PRIMARY KEY,data TEXT NOT NULL,subscribers INTEGER NOT NULL DEFAULT 0,week_start INTEGER NOT NULL DEFAULT -1,week_views INTEGER NOT NULL DEFAULT 0)")
                db.execute("INSERT INTO creators VALUES(?,?,?,?,?)",("vk:600",json.dumps(q),q["subs"],q["week_start"],q["week_views"]))
                db.execute("CREATE TABLE tournament_results(week INTEGER NOT NULL,uid TEXT NOT NULL,scope TEXT NOT NULL,place INTEGER NOT NULL,name TEXT NOT NULL,score INTEGER NOT NULL,reward INTEGER NOT NULL,claimed INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(week,uid))")
                db.execute("INSERT INTO tournament_results VALUES(?,?,?,?,?,?,?,?)",(q["week_start"]-604800,"vk:600","vk",1,"Старый",1000,1500,0))
                db.execute("CREATE TABLE battles(id TEXT PRIMARY KEY,sender TEXT NOT NULL,receiver TEXT NOT NULL,created REAL NOT NULL,status TEXT NOT NULL,started REAL,ends REAL)")
                db.execute("INSERT INTO battles VALUES(?,?,?,?,?,?,?)",("v6","vk:600","vk:601",self.now,"pending",None,None))
            s.init_db()
            s.init_db()
            with s.connect() as db:
                r=s.load_player(db,"vk:600",self.now)
                self.assertEqual((r["week_league"],r["week_subs"],r["cash"],r["week_views"]),("gold",12500,123456,7654))
                self.assertEqual(tuple(db.execute("SELECT league,reward,claimed FROM tournament_results").fetchone()),("legacy",1500,0))
                self.assertEqual(tuple(db.execute("SELECT prize_win,prize_draw,prize_loss FROM battles").fetchone()),(500,200,100))
        finally:s.DB=old_db



class PaymentAdminTest(unittest.TestCase):
    def setUp(self):
        GameTest.setUp(self)
        self.config={k:getattr(s,k) for k in ("SECRET","ADMIN_IDS","ADMIN_KEY","ADMIN_AUTH","PAYMENT_MODE","PAYMENT_SECRET","PAYMENT_TEST_IDS")}
        s.SECRET="launch-test-secret";s.ADMIN_IDS=frozenset({self.uid});s.ADMIN_KEY="admin-test-key-at-least-20";s.ADMIN_AUTH="key";s.PAYMENT_MODE="live";s.PAYMENT_SECRET="payment-secret-test";s.PAYMENT_TEST_IDS=frozenset({self.uid})

    def tearDown(self):
        for k,v in self.config.items():setattr(s,k,v)
        GameTest.tearDown(self)

    def callback(self,**params):
        fields=dict(notification_type="order_status_change",app_id=s.APP_ID,user_id="100",receiver_id="100",order_id="123",status="chargeable",item="cash_5000",item_price="29",**{})
        fields.update(params)
        fields["sig"]=hashlib.md5(("".join(k+"="+v for k,v in sorted(fields.items()))+s.PAYMENT_SECRET).encode()).hexdigest()
        return s.payment_callback(self.db,fields,self.now)

    def test_vk_only_admin_requires_signed_allowlisted_identity(self):
        s.ADMIN_AUTH="vk";s.ADMIN_KEY=""
        fields={"vk_app_id":s.APP_ID,"vk_user_id":"100","vk_ts":str(self.now)}
        signature=base64.urlsafe_b64encode(hmac.new(s.SECRET.encode(),urlencode(sorted(fields.items())).encode(),hashlib.sha256).digest()).decode().rstrip("=")
        raw=urlencode(dict(fields,sign=signature))
        uid=s.vk_identity(raw,self.now)
        self.assertEqual(uid,self.uid)
        self.assertTrue(s.admin_authorized(uid,None))
        self.assertFalse(s.admin_authorized("vk:101",None))
        self.assertFalse(s.admin_authorized("demo:100",None))
        self.assertIsNone(s.vk_identity(raw.replace("vk_user_id=100","vk_user_id=101"),self.now))
        self.assertIsNone(s.vk_identity(raw,self.now+86401))
        state=s.public_state(self.db,self.uid,self.p,self.now)
        self.assertTrue(state["admin"]);self.assertEqual(state["admin_auth"],"vk")
        s.ADMIN_AUTH="key"
        self.assertFalse(s.admin_authorized(self.uid,None))
        s.ADMIN_AUTH="invalid"
        self.assertFalse(s.admin_authorized(self.uid,None))

    def test_orders_replay_refund_and_debt(self):
        quote=self.callback(notification_type="get_item")
        self.assertEqual(quote["response"]["price"],29)
        self.assertIn("error",self.callback(item_price="1"))
        receipt=self.callback()
        self.assertIn("response",receipt)
        self.assertEqual(self.callback(),receipt)
        player=s.load_player(self.db,self.uid,self.now)
        self.assertEqual(player["cash"],5500)
        player["cash"]=30;s.save_player(self.db,self.uid,player)
        s.PAYMENT_MODE="off"
        self.assertEqual(self.callback(status="refunded"),receipt)
        player=s.load_player(self.db,self.uid,self.now)
        self.assertEqual((player["cash"],player["donation_debt"]),(0,4970))
        self.assertEqual(self.callback(status="refunded"),receipt)
        self.assertIn("error",self.callback())
        player["cash"]=100;s.collect_debt(player)
        self.assertEqual((player["cash"],player["donation_debt"]),(0,4870))
        self.assertIn("error",self.callback(order_id="124"))

    def test_v20_reprice_preserves_legacy_receipts_and_entitlements(self):
        # Create actual v19 receipts using the old prices, then switch to v20.
        price_map={"cash_5000":(10,29),"vip_forever":(15,99),"winter_studio":(19,79)}
        items={sku:s.lookup(s.DONATE_CATALOG,sku) for sku in price_map}
        receipts={}
        try:
            for n,(sku,(old,new)) in enumerate(price_map.items(),start=401):
                items[sku]["price"]=old
                receipts[sku]=self.callback(item=sku,item_price=str(old),order_id=str(n))
                self.assertIn("response",receipts[sku])
        finally:
            for sku,(old,new) in price_map.items():items[sku]["price"]=new
        player=s.load_player(self.db,self.uid,self.now)
        self.assertEqual(player["cash"],5500)
        self.assertTrue(player["vip"])
        self.assertIn("winter_studio",player["donation_owned"])
        catalog=s.public_donation(self.db,self.uid,player)
        owned={i["id"]:i for i in catalog["catalog"]}
        self.assertTrue(owned["vip_forever"]["owned"])
        self.assertTrue(owned["winter_studio"]["owned"])
        self.assertEqual(owned["vip_forever"]["price"],99)
        self.assertEqual({r["sku"]:r["price"] for r in catalog["orders"]},{k:v[0] for k,v in price_map.items()})
        for n,(sku,(old,new)) in enumerate(price_map.items(),start=401):
            self.assertEqual(self.callback(item=sku,item_price=str(old),order_id=str(n)),receipts[sku])
            self.assertIn("error",self.callback(item=sku,item_price=str(new),order_id=str(n)))
            self.assertIn("error",self.callback(item=sku,item_price=str(old),order_id=str(n+100)))
        s.PAYMENT_MODE="off"
        for n,(sku,(old,new)) in enumerate(price_map.items(),start=401):
            self.assertEqual(self.callback(item=sku,item_price=str(old),order_id=str(n),status="refunded"),receipts[sku])
        player=s.load_player(self.db,self.uid,self.now)
        self.assertEqual(player["cash"],500)
        self.assertFalse(player["vip"])
        self.assertEqual(player["donation_owned"],[])
        s.PAYMENT_MODE="live"
        for n,(sku,(old,new)) in enumerate(price_map.items(),start=601):
            quote=self.callback(notification_type="get_item",item=sku)
            self.assertEqual(quote["response"]["price"],new)
            self.assertIn("error",self.callback(item=sku,item_price=str(old),order_id=str(n)))
            self.assertIn("response",self.callback(item=sku,item_price=str(new),order_id=str(n)))

    def test_vip_and_cosmetics(self):
        receipt=self.callback(item="vip_forever",item_price="99")
        self.assertIn("response",receipt)
        p=s.load_player(self.db,self.uid,self.now)
        self.assertTrue(p["vip"])
        self.assertIn("vip_hood",p["decor_owned"])
        self.assertIn("error",self.callback(order_id="124",item="vip_forever",item_price="99"))
        s.action(self.db,self.uid,p,dict(action="decor_equip",item="vip_hood"),self.now)
        s.save_player(self.db,self.uid,p)
        self.assertEqual(self.callback(item="vip_forever",item_price="99",status="refunded"),receipt)
        p=s.load_player(self.db,self.uid,self.now)
        self.assertFalse(p["vip"]);self.assertNotIn("vip_hood",p["decor_owned"]);self.assertNotIn("hood",p["decor_equipped"])
        with self.assertRaises(s.GameError):s.action(self.db,self.uid,p,dict(action="decor_buy",item="vip_hood"),self.now)

    def test_test_mode_no_live_grant(self):
        s.PAYMENT_MODE="test"
        self.assertIn("error",self.callback())
        receipt=self.callback(notification_type="order_status_change_test")
        self.assertIn("response",receipt)
        self.assertEqual(s.load_player(self.db,self.uid,self.now)["cash"],500)
        s.PAYMENT_MODE="live"
        self.assertNotEqual(self.callback(),receipt)
        self.assertEqual(s.load_player(self.db,self.uid,self.now)["cash"],5500)
        self.assertEqual(self.callback(notification_type="order_status_change_test",status="refunded"),receipt)
        self.assertEqual(s.load_player(self.db,self.uid,self.now)["cash"],5500)

    def test_authentication_and_mismatches(self):
        self.assertFalse(s.admin_authorized("demo:100",s.ADMIN_KEY))
        self.assertFalse(s.admin_authorized("vk:101",s.ADMIN_KEY))
        self.assertFalse(s.admin_authorized(self.uid,"bad"))
        self.assertTrue(s.admin_authorized(self.uid,s.ADMIN_KEY))
        self.assertIn("error",s.payment_callback(self.db,{"sig":"неверная"},self.now))
        self.assertIn("error",self.callback(receiver_id="101"))
        self.assertIn("error",self.callback(app_id="1"))
        self.assertIn("error",self.callback(item="unknown"))
        self.assertIn("error",self.callback(user_id="101",receiver_id="101"))

    def test_admin_adjust_ban_audit_and_search(self):
        uid="vk:101";p=s.new_player(uid,self.now);p["name"]="Русский канал";s.refresh(p,self.now);s.save_player(self.db,uid,p)
        self.assertEqual(s.admin_action(self.db,self.uid,dict(action="admin_dashboard",query="РУССКИЙ"),self.now)["total"],1)
        cmd=dict(action="admin_adjust",target=uid,field="cash",delta=500,reason="Компенсация",request_id="11111111-1111-1111-1111-111111111111")
        s.admin_action(self.db,self.uid,cmd,self.now);s.admin_action(self.db,self.uid,cmd,self.now)
        self.assertEqual(s.load_player(self.db,uid,self.now)["cash"],1000)
        with self.assertRaises(s.GameError):s.admin_action(self.db,self.uid,dict(cmd,delta=501),self.now)
        with self.assertRaises(s.GameError):s.admin_action(self.db,self.uid,dict(cmd,request_id="22222222-2222-2222-2222-222222222222",delta=-1001),self.now)
        s.admin_action(self.db,self.uid,dict(action="admin_ban",target=uid,reason="Нарушение",request_id="33333333-3333-3333-3333-333333333333"),self.now)
        self.assertTrue(s.banned(self.db,uid))
        self.assertIn("error",self.callback(user_id="101",receiver_id="101"))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM admin_log").fetchone()[0],2)
        s.admin_action(self.db,self.uid,dict(action="admin_unban",target=uid,reason="Проверено",request_id="44444444-4444-4444-4444-444444444444"),self.now)
        self.assertFalse(s.banned(self.db,uid))

    def test_currency_bonus_prices_and_refund(self):
        catalog={i["id"]:i["price"] for i in s.DONATE_CATALOG if not i.get("profile_slot") and not i.get("season_pass")}
        self.assertEqual(catalog,{"vip_forever":99,"neon_studio":39,"ice_studio":29,"cash_5000":29,"cash_20000":89,"cash_30000":119,"cash_50000":179,"creator_studio":99,"winter_studio":79})
        for sku,price,amount,bonus,order in (("cash_30000","119",30000,5000,"201"),("cash_50000","179",50000,10000,"202")):
            before=s.load_player(self.db,self.uid,self.now)["cash"]
            item=s.lookup(s.DONATE_CATALOG,sku)
            self.assertEqual((item["cash"],item["bonus_cash"]),(amount,bonus))
            quote=self.callback(notification_type="get_item",item=sku)
            self.assertEqual(quote["response"]["price"],int(price))
            self.assertIn("error",self.callback(item=sku,item_price="1",order_id=order))
            receipt=self.callback(item=sku,item_price=price,order_id=order)
            self.assertIn("response",receipt)
            self.assertEqual(s.load_player(self.db,self.uid,self.now)["cash"],before+amount)
            self.assertEqual(receipt,self.callback(item=sku,item_price=price,order_id=order))
            self.assertEqual(s.load_player(self.db,self.uid,self.now)["cash"],before+amount)
            self.assertEqual(receipt,self.callback(item=sku,item_price=price,order_id=order,status="refunded"))
            self.assertEqual(s.load_player(self.db,self.uid,self.now)["cash"],before)

    def test_v19_collections_paid_only_unique_equippable_and_refundable(self):
        for sku,price,order in (("creator_studio","99","203"),("winter_studio","79","204")):
            product=s.lookup(s.DONATE_CATALOG,sku)
            self.assertEqual(len(product["decor"]),4)
            self.assertEqual({s.lookup(s.DECOR,key)["slot"] for key in product["decor"]},{"hood","chair","light","wall"})
            p=s.load_player(self.db,self.uid,self.now);s.career_init(p)
            for key in product["decor"]:
                with self.assertRaises(s.GameError):s.action(self.db,self.uid,p,dict(action="decor_buy",item=key),self.now)
            receipt=self.callback(item=sku,item_price=price,order_id=order)
            self.assertIn("response",receipt)
            self.assertEqual(receipt,self.callback(item=sku,item_price=price,order_id=order))
            self.assertIn("error",self.callback(item=sku,item_price=price,order_id=order+"0"))
            p=s.load_player(self.db,self.uid,self.now)
            for key in product["decor"]:
                self.assertIn(key,p["decor_owned"])
                s.action(self.db,self.uid,p,dict(action="decor_equip",item=key),self.now)
            s.save_player(self.db,self.uid,p)
            self.assertEqual(len(p["decor_equipped"]),4)
            self.assertEqual(receipt,self.callback(item=sku,item_price=price,order_id=order,status="refunded"))
            p=s.load_player(self.db,self.uid,self.now)
            self.assertTrue(set(product["decor"]).isdisjoint(p["decor_owned"]))
            self.assertTrue(set(product["decor"]).isdisjoint(p["decor_equipped"].values()))
        self.assertEqual(len({i["id"] for i in s.DECOR}),len(s.DECOR))

    def test_v19_new_sets_test_mode_and_full_reset(self):
        s.PAYMENT_MODE="test"
        self.assertIn("response",self.callback(notification_type="order_status_change_test",item="winter_studio",item_price="79",order_id="205"))
        self.assertNotIn("winter_studio",s.load_player(self.db,self.uid,self.now)["donation_owned"])
        s.PAYMENT_MODE="live"
        self.assertIn("response",self.callback(item="winter_studio",item_price="79",order_id="205"))
        self.assertIn("response",self.callback(item="cash_50000",item_price="179",order_id="206"))
        s.admin_action(self.db,self.uid,self.reset_command(),self.now)
        p=s.load_player(self.db,self.uid,self.now)
        self.assertEqual(p["cash"],500)
        self.assertEqual(p["donation_owned"],[])
        self.assertEqual(p["decor_owned"],[])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM donation_orders").fetchone()[0],3)

    def reset_command(self,scope="one",target=None,count=1,rid="77777777-7777-7777-7777-777777777777"):
        if target is None:target=self.uid if scope=="one" else ""
        return dict(action="admin_reset",scope=scope,target=target,expected_count=count,reason="Проверка сброса",request_id=rid,
                    confirmation="СБРОСИТЬ ВСЕХ" if scope=="all" else "СБРОСИТЬ "+target)

    def test_full_reset_one_and_paid_entitlements(self):
        old_cash_order=self.callback()
        old_vip_order=self.callback(order_id="124",item="vip_forever",item_price="99")
        p=s.load_player(self.db,self.uid,self.now)
        p.update(name="Канал",subs=12500,views=200000,likes=1200,gear=4,count=5,energy=18,
                 posts=[{"id":"old"}],milestones=[100],vk_profile={"id":"100","first_name":"Тест","last_name":"Игрок","photo_200":""})
        s.save_player(self.db,self.uid,p)
        other="vk:101";q=s.new_player(other,self.now);q["subs"]=42;s.save_player(self.db,other,q)
        self.db.execute("INSERT INTO winter_progress(uid,snow,score,owned,equipped) VALUES(?,100,200,7,3)",(self.uid,))
        self.db.execute("INSERT INTO season_scores VALUES(?,12,'rookie',1,2,20,1)",(self.uid,))
        self.db.execute("INSERT INTO campaign_claims VALUES(1,?,100,0,0,?)",(self.uid,self.now))
        before=s.load_player(self.db,self.uid,self.now)
        req=self.reset_command()
        for invalid in (dict(req,confirmation="СБРОСИТЬ ВСЕХ"),dict(req,expected_count=2),dict(req,reason=""),dict(req,target="demo:100")):
            with self.assertRaises(s.GameError):s.admin_action(self.db,self.uid,invalid,self.now)
        self.assertEqual(s.load_player(self.db,self.uid,self.now),before)
        result=s.admin_action(self.db,self.uid,req,self.now)
        self.assertTrue(result["reset_available"])
        p=s.load_player(self.db,self.uid,self.now)
        self.assertEqual((p["name"],p["cash"],p["energy"],p["subs"],p["views"],p["likes"],p["count"],p["gear"]),("Мой канал",500,100,0,0,0,0,0))
        self.assertEqual(p["posts"],[]);self.assertEqual(p["milestones"],[])
        self.assertFalse(p["vip"]);self.assertEqual(p["donation_owned"],[]);self.assertEqual(p["decor_owned"],[])
        self.assertEqual(p["vk_profile"],before["vk_profile"])
        self.assertEqual(s.load_player(self.db,other,self.now)["subs"],42)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM donation_orders").fetchone()[0],2)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM campaign_claims").fetchone()[0],1)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM winter_progress").fetchone()[0],0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM season_scores").fetchone()[0],0)
        snap=json.loads(self.db.execute("SELECT snapshot FROM admin_reset_backups").fetchone()[0])
        self.assertEqual(json.loads(snap["creator"]["data"])["subs"],12500)
        self.assertEqual(snap["winter_progress"][0]["snow"],100)
        p["subs"]=12;p["cash"]=700;s.save_player(self.db,self.uid,p)
        self.assertEqual(s.admin_action(self.db,self.uid,req,self.now)["message"],"Сброс уже выполнен.")
        self.assertEqual(s.load_player(self.db,self.uid,self.now)["subs"],12)
        self.assertEqual(self.callback(),old_cash_order)
        self.assertEqual(self.callback(status="refunded"),old_cash_order)
        self.assertEqual(s.load_player(self.db,self.uid,self.now)["cash"],700)
        self.assertIn("response",self.callback(order_id="125",item="vip_forever",item_price="99"))
        self.assertEqual(self.callback(order_id="124",item="vip_forever",item_price="99",status="refunded"),old_vip_order)
        self.assertTrue(s.load_player(self.db,self.uid,self.now)["vip"])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM admin_log").fetchone()[0],1)

    def test_full_reset_all_ignores_search_and_page(self):
        for i in range(101,125):
            uid="vk:"+str(i);p=s.new_player(uid,self.now);p["subs"]=i;p["cash"]=5000;s.save_player(self.db,uid,p)
        demo=s.new_player("demo:abc",self.now);demo["subs"]=123;s.save_player(self.db,"demo:abc",demo)
        self.db.execute("INSERT INTO admin_bans VALUES('vk:124','test',?)",(self.now,))
        req=self.reset_command("all",count=25)
        with self.assertRaises(s.GameError):s.admin_action(self.db,self.uid,dict(req,expected_count=24),self.now)
        self.assertEqual(self.db.execute("SELECT subscribers FROM creators WHERE uid='vk:124'").fetchone()[0],124)
        result=s.admin_action(self.db,self.uid,dict(req,query="no match",page=3),self.now)
        self.assertEqual(result["players"],25);self.assertEqual(result["total"],0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM creators WHERE uid LIKE 'vk:%' AND subscribers=0").fetchone()[0],25)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM admin_reset_backups").fetchone()[0],25)
        self.assertEqual(s.load_player(self.db,"demo:abc",self.now)["subs"],123)
        self.assertTrue(s.banned(self.db,"vk:124"))

    def test_full_reset_cancels_battles_and_preserves_opponent_reward(self):
        other="vk:101";s.save_player(self.db,other,s.new_player(other,self.now))
        self.db.execute("INSERT INTO battles(id,sender,receiver,created,status,started,ends) VALUES('ongoing',?,?,?,'active',?,?)",(self.uid,other,self.now-100,self.now-100,self.now+100))
        self.db.execute("INSERT INTO battles(id,sender,receiver,created,status,started,ends) VALUES('finished',?,?,?,'active',?,?)",(self.uid,other,self.now-1000,self.now-1000,self.now-1))
        s.admin_action(self.db,self.uid,self.reset_command(),self.now)
        self.assertEqual(self.db.execute("SELECT status FROM battles WHERE id='ongoing'").fetchone()[0],"cancelled")
        self.assertEqual(s.public_battles(self.db,self.uid,self.now),[])
        self.assertEqual(s.public_battles(self.db,other,self.now)[0]["id"],"finished")
        with self.assertRaises(s.GameError):s.battle_action(self.db,self.uid,s.load_player(self.db,self.uid,self.now),dict(action="battle_claim",item="finished"),self.now)
        self.assertIn("Батл не состоялся",s.battle_action(self.db,other,s.load_player(self.db,other,self.now),dict(action="battle_claim",item="finished"),self.now))

class CampaignTest(unittest.TestCase):
    def setUp(self):
        GameTest.setUp(self)
        self.serial=0

    def tearDown(self):
        GameTest.tearDown(self)

    def request_id(self):
        self.serial+=1
        return f"00000000-0000-0000-0000-{self.serial:012d}"

    def create(self,kind="promo",**extra):
        data=dict(action="admin_campaign_create",kind=kind,code="START2026",title="Старт",body="Подарок игрокам",hours=24,cash=400,energy=0,scaled=True,max_claims=2,audience="existing",request_id=self.request_id())
        data.update(extra)
        s.admin_action(self.db,self.uid,data,self.now)
        return self.db.execute("SELECT * FROM campaigns ORDER BY id DESC LIMIT 1").fetchone(),data

    def redeem(self,uid=None,p=None,code="START2026",now=None):
        return s.action(self.db,uid or self.uid,p if p is not None else self.p,dict(action="promo_redeem",code=code),self.now if now is None else now)

    def player(self,uid,subs=0,joined=None):
        p=s.new_player(uid,self.now if joined is None else joined);p["subs"]=subs;s.refresh(p,self.now);s.save_player(self.db,uid,p);return p

    def test_promo_scaled_cash_limit_and_single_claim(self):
        row,_=self.create()
        self.p["subs"]=2500
        self.assertIn("Награда получена",self.redeem(code=" start2026 "))
        self.assertEqual(self.p["cash"],1000)
        self.assertIn("уже получена",self.redeem())
        self.assertEqual(self.p["cash"],1000)
        u="vk:200";p=self.player(u,50)
        self.assertIn("Награда получена",self.redeem(u,p))
        self.assertEqual(p["cash"],902)
        u2="vk:201";p2=self.player(u2)
        self.assertIn("акция завершена",self.redeem(u2,p2))
        self.assertEqual(p2["cash"],500)
        self.assertEqual(self.db.execute("SELECT claims FROM campaigns WHERE id=?",(row["id"],)).fetchone()[0],2)

    def test_gift_audience_energy_and_debt(self):
        row,_=self.create(kind="gift",cash=100,energy=25,max_claims=0)
        self.p["energy"]=90;self.p["donation_debt"]=70
        self.p["cash"]=0
        self.assertEqual(s.public_campaigns(self.db,self.uid,self.p,self.now)["gifts"][0]["cash"],100)
        future=self.player("vk:300",joined=self.now+1)
        self.assertEqual(s.public_campaigns(self.db,"vk:300",future,self.now+1)["gifts"],[])
        with self.assertRaises(s.GameError):s.action(self.db,"vk:300",future,dict(action="gift_claim",campaign_id=row["id"]),self.now+1)
        self.assertIn("Награда получена",s.action(self.db,self.uid,self.p,dict(action="gift_claim",campaign_id=row["id"]),self.now))
        self.assertEqual((self.p["cash"],self.p["energy"],self.p["donation_debt"]),(30,100,0))
        c=s.public_campaigns(self.db,self.uid,self.p,self.now)
        self.assertEqual(c["gifts"],[])
        self.assertEqual((c["history"][0]["cash"],c["history"][0]["energy"],c["history"][0]["debt_paid"]),(100,10,70))
        with self.assertRaises(s.GameError):s.action(self.db,self.uid,self.p,dict(action="gift_claim",campaign_id=row["id"]),self.now)
        row,_=self.create(kind="gift",cash=0,energy=10,audience="all")
        with self.assertRaises(s.GameError):s.action(self.db,self.uid,self.p,dict(action="gift_claim",campaign_id=row["id"]),self.now)
        self.p["energy"]=70
        s.action(self.db,self.uid,self.p,dict(action="gift_claim",campaign_id=row["id"]),self.now)
        self.assertEqual(self.p["energy"],80)

    def test_admin_idempotency_stop_and_expiry(self):
        row,data=self.create()
        s.admin_action(self.db,self.uid,data,self.now)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM campaigns").fetchone()[0],1)
        with self.assertRaises(s.GameError):s.admin_action(self.db,self.uid,dict(data,cash=500),self.now)
        stop=dict(action="admin_campaign_stop",request_id=self.request_id(),campaign_id=row["id"])
        s.admin_action(self.db,self.uid,stop,self.now);s.admin_action(self.db,self.uid,stop,self.now)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM admin_log").fetchone()[0],2)
        self.assertIn("недействителен",self.redeem())
        with self.assertRaises(s.GameError):self.create(code="START2026")
        row,_=self.create(code="EXPIRY",hours=1)
        self.assertIn("недействителен",self.redeem(code="EXPIRY",now=self.now+3600))
        self.assertEqual(self.p["cash"],500)

    def test_news_and_promo_private_and_demo_isolation(self):
        self.create()
        self.create(kind="news",title="Обновление",body="Новая версия")
        c=s.public_campaigns(self.db,self.uid,self.p,self.now)
        self.assertEqual(c["news"][0]["title"],"Обновление")
        self.assertNotIn("START2026",json.dumps(c,ensure_ascii=False))
        self.assertEqual(s.public_campaigns(self.db,self.uid,self.p,self.now+86400)["news"],[])
        self.assertFalse(s.public_campaigns(self.db,"demo:test",self.p,self.now)["enabled"])
        with self.assertRaises(s.GameError):self.redeem(uid="demo:test")
        self.assertIn("START2026",json.dumps(s.admin_campaigns(self.db,self.now),ensure_ascii=False))

    def test_promo_rate_limit_and_validation(self):
        self.create()
        for i in range(s.PROMO_ATTEMPTS):self.assertIn("недействителен",self.redeem(code="FAKE"))
        self.assertIn("много попыток",self.redeem())
        self.assertEqual(self.p["cash"],500)
        self.assertIn("Награда получена",self.redeem(now=self.now+s.PROMO_WINDOW))
        for bad in [dict(code="x"),dict(cash=-1),dict(energy=101),dict(cash=True),dict(hours=0),dict(max_claims=-1),dict(scaled="false"),dict(title="<"*61)]:
            with self.assertRaises(s.GameError):self.create(**dict({"code":"OTHER"},**bad))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM campaigns").fetchone()[0],1)

    def test_gift_and_promo_types_do_not_cross(self):
        row,_=self.create()
        with self.assertRaises(s.GameError):s.action(self.db,self.uid,self.p,dict(action="gift_claim",campaign_id=row["id"]),self.now)
        self.assertEqual(self.p["cash"],500)
        row,_=self.create(kind="news",cash=999999,energy=100)
        self.assertEqual(row["cash"],0)
        self.assertEqual(row["energy"],0)
        with self.assertRaises(s.GameError):s.action(self.db,self.uid,self.p,dict(action="gift_claim",campaign_id=row["id"]),self.now)


if __name__=="__main__":unittest.main()

class WinterTest(unittest.TestCase):
    def setUp(self):
        GameTest.setUp(self)
        self.now=s.WINTER_START+3600
        self.p=s.new_player(self.uid,self.now)
        s.refresh(self.p,self.now)
        s.save_player(self.db,self.uid,self.p)

    def tearDown(self):
        GameTest.tearDown(self)

    def act(self,cmd,**kw):
        return s.action(self.db,self.uid,self.p,dict(action=cmd,**kw),self.now)

    def state(self):
        return s.public_winter(self.db,self.uid,self.p,self.now)

    def test_calendar_publish_shop_and_permanent_rewards(self):
        self.assertEqual(len(self.state()["calendar"]),21)
        before=self.p["cash"]
        self.act("winter_gift")
        self.assertEqual(self.p["cash"],before+120)
        self.assertEqual(self.state()["snow"],15)
        with self.assertRaises(s.GameError):self.act("winter_gift")
        with self.assertRaises(s.GameError):self.act("winter_task")
        for i in range(9):
            self.p["energy"]=100
            self.now+=s.PUBLISH_COOLDOWN+1
            self.act("publish",genre="games",format="short",idea="winter")
        self.assertEqual(self.p["count"],9)
        self.assertEqual(self.state()["pubs"],8)
        self.assertEqual(self.state()["snow"],79)
        self.act("winter_task")
        self.assertEqual(self.state()["score"],91)
        self.act("winter_buy",item="tree")
        self.assertEqual(self.state()["snow"],26)
        self.assertEqual(self.state()["score"],91)
        self.assertTrue(self.state()["items"][0]["equipped"])
        with self.assertRaises(s.GameError):self.act("winter_buy",item="tree")
        self.now=s.WINTER_START+86400
        self.assertEqual(self.state()["calendar"][:2],["claimed","today"])
        self.assertEqual(self.state()["pubs"],0)
        self.act("winter_gift")
        self.now=s.WINTER_END
        self.assertFalse(self.state()["active"])
        with self.assertRaises(s.GameError):self.act("winter_gift")
        with self.assertRaises(s.GameError):self.act("publish",genre="games",format="short",idea="winter")
        self.now=s.WINTER_SHOP_END
        with self.assertRaises(s.GameError):self.act("winter_buy",item="lights")
        self.act("winter_equip",item="tree")
        self.assertFalse(self.state()["items"][0]["equipped"])
        self.assertTrue(self.state()["items"][0]["owned"])

    def test_promo_and_frozen_scope_ranking(self):
        self.p["subs"]=2500
        s.save_player(self.db,self.uid,self.p)
        before=self.p["cash"]
        self.assertIn("Награда получена",self.act("promo_redeem",code="NEWYEAR2027"))
        self.assertEqual(self.p["cash"],before+1100)
        self.assertIn("уже получена",self.act("promo_redeem",code="NEWYEAR2027"))
        for uid,score in [(self.uid,80),("vk:101",90),("demo:xy",500),("vk:102",200)]:
            if uid!=self.uid:s.save_player(self.db,uid,s.new_player(uid,self.now))
            s.winter_credit(self.db,uid,score)
        self.db.execute("INSERT INTO admin_bans(uid,reason,created) VALUES('vk:102','test',?)",(self.now,))
        self.assertEqual(self.state()["place"],2)
        self.assertEqual([x["score"] for x in self.state()["ranking"]],[90,80])
        self.now=s.WINTER_END
        s.finalize_winter(self.db,self.now)
        result=self.state()["result"]
        self.assertEqual(result["place"],2)
        self.assertEqual(result["reward"],1050)
        self.assertEqual(self.state()["ranking"][0]["score"],90)
        before=self.p["cash"]
        self.act("winter_rank_claim")
        self.assertEqual(self.p["cash"],before+1050)
        with self.assertRaises(s.GameError):self.act("winter_rank_claim")
        s.finalize_winter(self.db,self.now+1000)
        self.assertEqual(self.state()["result"]["claimed"],1)
        self.assertFalse(s.winter_ideas(self.now)==s.winter_ideas(self.now-1))
        self.assertIsNone(self.state()["promo_code"])
