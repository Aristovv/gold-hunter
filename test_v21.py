"""Isolated synthetic-account tests for season pass and profile cosmetics."""
import hashlib
import tempfile
import unittest
from pathlib import Path
import server as s

class SeasonPassTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.old_db=s.DB
        self.config={k:getattr(s,k) for k in ("SECRET","ADMIN_IDS","ADMIN_AUTH","PAYMENT_MODE","PAYMENT_SECRET","PAYMENT_TEST_IDS")}
        self.uid="vk:990001"
        self.now=s.WINTER_START+3600
        s.DB=Path(self.temp.name)/"game.sqlite"
        s.SECRET="synthetic-launch"
        s.ADMIN_IDS=frozenset({self.uid})
        s.ADMIN_AUTH="vk"
        s.PAYMENT_MODE="live"
        s.PAYMENT_SECRET="synthetic-payment"
        s.PAYMENT_TEST_IDS=frozenset({self.uid})
        s.init_db()
        self.db=s.connect()
        p=s.new_player(self.uid,self.now)
        s.refresh(p,self.now)
        s.save_player(self.db,self.uid,p)

    def tearDown(self):
        self.db.close()
        s.DB=self.old_db
        for k,v in self.config.items():setattr(s,k,v)
        self.temp.cleanup()

    def player(self):
        p=s.load_player(self.db,self.uid,self.now);s.career_init(p);return p

    def act(self,action,**kw):
        p=self.player()
        result=s.action(self.db,self.uid,p,dict(action=action,**kw),self.now)
        s.save_player(self.db,self.uid,p)
        return result

    def callback(self,sku,price,order=1001,status="chargeable",event="order_status_change"):
        uid=self.uid[3:]
        fields=dict(notification_type=event,app_id=s.APP_ID,user_id=uid,receiver_id=uid,order_id=str(order),status=status,item=sku,item_price=str(price))
        fields["sig"]=hashlib.md5(("".join(k+"="+v for k,v in sorted(fields.items()))+s.PAYMENT_SECRET).encode()).hexdigest()
        return s.payment_callback(self.db,fields,self.now)

    def test_paid_identity_prices_ownership_refunds_and_rank(self):
        expected={"frame_fire":49,"frame_ice":59,"frame_neon":69,"frame_galaxy":89,"frame_rainbow":99,"nick_teal":29,"nick_pink":29,"nick_cosmic":49,"nick_rainbow":79}
        self.assertEqual({i["id"]:i["price"] for i in s.DONATE_CATALOG if i.get("profile_slot")},expected)
        for n,(sku,price) in enumerate(expected.items(),1100):
            with self.assertRaises(s.GameError):self.act("appearance_equip",item=sku)
            self.assertEqual(self.callback(sku,price,event="get_item")["response"]["price"],price)
            self.assertIn("error",self.callback(sku,1,n))
            receipt=self.callback(sku,price,n)
            self.assertIn("response",receipt)
            self.assertEqual(receipt,self.callback(sku,price,n))
            self.assertIn("error",self.callback(sku,price,n+100))
            self.act("appearance_equip",item=sku)
            p=self.player();slot=s.lookup(s.PROFILE_ITEMS,sku)["slot"]
            self.assertEqual(s.public_state(self.db,self.uid,p,self.now)["ranking"][0]["appearance"][slot],sku)
            self.assertEqual(s.public_appearance(p)[slot],sku)
            self.assertEqual(receipt,self.callback(sku,price,n,"refunded"))
            self.assertNotIn(slot,s.public_appearance(self.player()))
            self.assertNotIn(sku,s.appearance_owned(self.player()))
        with self.assertRaises(s.GameError):self.act("appearance_equip",item="<script>")
        self.assertEqual(self.player()["cash"],500)

    def test_progress_free_claim_cap_and_energy(self):
        self.assertEqual(s.public_pass(self.db,self.uid,self.player(),self.now)["level"],0)
        with self.assertRaises(s.GameError):self.act("pass_claim")
        self.act("winter_gift")
        self.assertEqual(s.pass_progress(self.db,self.uid),(15,0))
        for _ in range(3):s.winter_publish(self.db,self.uid,self.player(),"winter",self.now)
        self.act("winter_task")
        self.assertEqual(s.pass_progress(self.db,self.uid),(51,1))
        s.winter_credit(self.db,self.uid,99)
        self.act("winter_buy",item="tree")
        self.assertEqual(s.pass_progress(self.db,self.uid),(150,5))
        self.act("pass_claim")
        p=self.player()
        self.assertEqual(p["pass_free_claimed"],[1,2,4,5])
        self.assertEqual(p["pass_premium_claimed"],[])
        self.assertIn("frame_snow",s.appearance_owned(p))
        self.act("appearance_equip",item="frame_snow")
        self.act("appearance_reset",item="frame")
        with self.assertRaises(s.GameError):self.act("pass_claim")
        p["energy"]=90;s.save_player(self.db,self.uid,p)
        self.act("pass_claim")
        self.assertEqual(self.player()["energy"],100)
        self.assertIn(3,self.player()["pass_free_claimed"])
        s.winter_credit(self.db,self.uid,10000)
        self.assertEqual(s.pass_progress(self.db,self.uid),(900,30))
        self.assertEqual(len(s.public_pass(self.db,self.uid,self.player(),self.now)["rows"]),30)

    def test_retroactive_premium_claim_refund_retains_free_rewards(self):
        self.assertEqual(self.callback(s.PASS_SKU,149,event="get_item")["response"]["price"],149)
        s.winter_credit(self.db,self.uid,900)
        self.act("pass_claim")
        free_snapshot=self.player()
        self.assertNotIn("frame_aurora",s.appearance_owned(free_snapshot))
        self.assertIn("pass_winter_wall",free_snapshot["decor_owned"])
        self.assertIn("error",self.callback(s.PASS_SKU,1))
        receipt=self.callback(s.PASS_SKU,149)
        self.assertIn("response",receipt)
        self.act("pass_claim")
        p=self.player()
        self.assertEqual(p["pass_premium_claimed"],list(range(1,31)))
        self.assertIn("frame_aurora",s.appearance_owned(p))
        self.assertIn("pass_winter_hood",p["decor_owned"])
        self.act("appearance_equip",item="frame_aurora")
        self.act("appearance_equip",item="title_winter_legend")
        self.act("decor_equip",item="pass_winter_hood")
        self.assertEqual(self.callback(s.PASS_SKU,149),receipt)
        with self.assertRaises(s.GameError):self.act("pass_claim")
        # A late refund still rolls back only paid rewards without touching free ones.
        self.now=s.WINTER_SHOP_END+1
        s.PAYMENT_MODE="off"
        self.assertEqual(self.callback(s.PASS_SKU,149,status="refunded"),receipt)
        p=self.player()
        self.assertEqual(p["cash"],free_snapshot["cash"])
        self.assertEqual(p["pass_free_claimed"],free_snapshot["pass_free_claimed"])
        self.assertEqual(p["pass_premium_claimed"],[])
        self.assertIn("pass_winter_wall",p["decor_owned"])
        self.assertNotIn("pass_winter_hood",p["decor_owned"])
        self.assertNotIn("frame_aurora",s.appearance_owned(p))
        self.assertNotIn("frame",s.public_appearance(p))
        self.assertNotIn("title",s.public_appearance(p))
        self.assertNotIn("hood",p["decor_equipped"])
        self.assertEqual(self.callback(s.PASS_SKU,149,status="refunded"),receipt)

    def test_season_cutoff_and_test_mode(self):
        s.PAYMENT_MODE="test"
        self.assertIn("response",self.callback(s.PASS_SKU,149,event="order_status_change_test"))
        self.assertFalse(s.public_pass(self.db,self.uid,self.player(),self.now)["premium"])
        s.PAYMENT_MODE="live"
        self.now=s.WINTER_END
        self.assertIn("error",self.callback(s.PASS_SKU,149,event="get_item"))
        self.assertIn("error",self.callback(s.PASS_SKU,149,1002))
        s.winter_credit(self.db,self.uid,60)
        self.act("pass_claim")
        self.now=s.WINTER_SHOP_END
        with self.assertRaises(s.GameError):self.act("pass_claim")
        self.assertFalse(s.public_pass(self.db,self.uid,self.player(),self.now)["claim_open"])

    def test_reset_revokes_pass_and_paid_frame_without_late_refund_debit(self):
        frame=self.callback("frame_neon",69,1001)
        receipt=self.callback(s.PASS_SKU,149,1002)
        s.winter_credit(self.db,self.uid,900)
        self.act("pass_claim")
        self.act("appearance_equip",item="frame_neon")
        s.admin_reset(self.db,self.uid,dict(scope="one",target=self.uid,expected_count=1,
            reason="Synthetic reset",request_id="11111111-1111-4111-8111-111111111111",confirmation="СБРОСИТЬ "+self.uid),self.now)
        self.assertEqual(s.pass_progress(self.db,self.uid),(0,0))
        p=self.player()
        self.assertEqual(p["cash"],500);self.assertEqual(p["pass_premium_claimed"],[])
        self.assertEqual(s.appearance_owned(p),set())
        self.assertIn("response",self.callback("frame_neon",69,1003))
        self.act("appearance_equip",item="frame_neon")
        self.assertEqual(self.callback("frame_neon",69,1001,"refunded"),frame)
        self.assertEqual(self.callback(s.PASS_SKU,149,1002,"refunded"),receipt)
        self.assertEqual(self.player()["cash"],500)
        self.assertEqual(s.public_appearance(self.player())["frame"],"frame_neon")

    def test_admin_grant_separate_items_all_catalog_and_idempotency(self):
        target="vk:990002"
        p=s.new_player(target,self.now);s.refresh(p,self.now);s.save_player(self.db,target,p)
        def grant(sku,n,**kwargs):
            cmd=dict(action="admin_donation_grant",sku=sku,target=target,reason="Тестовая выдача",request_id=f"00000000-0000-0000-0000-{n:012d}")
            return s.admin_action(self.db,self.uid,dict(cmd,**kwargs),self.now)
        dashboard=grant("vip_forever",1)
        p=s.load_player(self.db,target,self.now)
        self.assertTrue(p["vip"])
        self.assertIn("vip_hood",p["decor_owned"])
        self.assertIn("vip_forever",dashboard["users"][1 if dashboard["users"][0]["id"]==self.uid else 0]["donation_owned"])
        self.assertEqual(len(dashboard["donation_catalog"]),len(s.DONATE_CATALOG))
        grant("frame_fire",2)
        self.assertIn("frame_fire",s.appearance_owned(s.load_player(self.db,target,self.now)))
        self.assertIn("уже выполнена",grant("frame_fire",2)["message"])
        with self.assertRaises(s.GameError):grant("nick_teal",2)
        with self.assertRaises(s.GameError):grant("frame_fire",3)
        grant("cash_30000",4)
        self.assertEqual(s.load_player(self.db,target,self.now)["cash"],30500)
        grant("cash_30000",4)
        self.assertEqual(s.load_player(self.db,target,self.now)["cash"],30500)
        grant("all_items",5)
        p=s.load_player(self.db,target,self.now)
        self.assertEqual(set(p["donation_owned"]),{i["id"] for i in s.DONATE_CATALOG if not i["cash"]})
        self.assertEqual(len(p["donation_owned"]),len(set(p["donation_owned"])))
        self.assertTrue(s.public_pass(self.db,target,p,self.now)["premium"])
        self.assertEqual(s.public_pass(self.db,target,p,self.now)["level"],0)
        self.assertEqual(p["cash"],30500)
        self.assertEqual(set(p["decor_owned"]),{key for i in s.DONATE_CATALOG for key in i["decor"]})
        grant("all_catalog",6)
        self.assertEqual(s.load_player(self.db,target,self.now)["cash"],135500)
        grant("all_catalog",6)
        self.assertEqual(s.load_player(self.db,target,self.now)["cash"],135500)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM donation_orders").fetchone()[0],0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM admin_log").fetchone()[0],5)
        self.assertFalse(self.player()["vip"])
        self.assertFalse(s.admin_authorized(target,None))
        with self.assertRaises(s.GameError):grant("unknown",7)
        with self.assertRaises(s.GameError):grant("cash_5000",8,reason="")
        with self.assertRaises(s.GameError):grant("cash_5000",9,target="vk:99999")
        # Reset removes gifts just like normal in-game paid benefits.
        s.admin_action(self.db,self.uid,dict(action="admin_reset",scope="one",target=target,reason="Тест сброса",request_id="00000000-0000-0000-0000-000000000010",expected_count=1,confirmation="СБРОСИТЬ "+target),self.now)
        p=s.load_player(self.db,target,self.now)
        self.assertFalse(p["vip"]);self.assertEqual(p["donation_owned"],[]);self.assertEqual(p["cash"],500)
        grant("all_catalog",6)
        self.assertEqual(s.load_player(self.db,target,self.now)["cash"],500)

    def test_admin_grant_does_not_override_real_purchase_or_expired_pass(self):
        self.callback("vip_forever",99,2222)
        data=dict(action="admin_donation_grant",target=self.uid,sku="all_items",reason="Тестовая выдача",request_id="11111111-2222-3333-4444-555555555555")
        s.admin_action(self.db,self.uid,data,s.WINTER_END+1)
        p=self.player()
        self.assertNotIn(s.PASS_SKU,p["donation_owned"])
        self.assertIn("frame_fire",p["donation_owned"])
        self.assertEqual(p["donation_owned"].count("vip_forever"),1)
        with self.assertRaises(s.GameError):
            s.admin_action(self.db,self.uid,dict(data,sku=s.PASS_SKU,request_id="11111111-2222-3333-4444-555555555556"),s.WINTER_END+1)
        self.callback("vip_forever",99,2222,"refunded")
        self.assertFalse(self.player()["vip"])
        self.assertIn("frame_fire",self.player()["donation_owned"])

if __name__=="__main__":unittest.main()
