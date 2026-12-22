"""Public cosmetic assets: catalog, format, safe path and caching checks."""
import threading, unittest, urllib.request, urllib.error
import server as s

class AnimatedFrameTest(unittest.TestCase):
    def test_portrait_and_contest_styles(self):
        html=(s.ROOT/"index.html").read_text()
        css=html.split('<style id="animated-profile-frames">',1)[1].split('</style>',1)[0]
        self.assertIn('.pf-frame.pf-animated img:not(.ct-frame-art)', css)
        self.assertIn('clip-path:circle(50% at 50% 50%)!important', css)
        self.assertIn('.ct-shell .ct-medallion > img.ct-frame-art', css)
        self.assertIn('background:transparent!important;background-image:none!important', css)
        for i in range(5):
            self.assertIn(f'frame_contest_{i}"]', css)

    def test_all_catalog_frames(self):
        srv=s.ThreadingHTTPServer(("127.0.0.1",0),s.Handler)
        t=threading.Thread(target=srv.serve_forever,daemon=True);t.start()
        base=f"http://127.0.0.1:{srv.server_address[1]}/api/blogger?frame="
        try:
            frames={i["id"] for i in s.PROFILE_ITEMS if i["slot"]=="frame"}
            self.assertEqual(len(frames),19)
            html=(s.ROOT/"index.html").read_text()
            for id in frames:
                with self.subTest(id=id), urllib.request.urlopen(base+id+"&v=2",timeout=3) as r:
                    image=r.read()
                    self.assertEqual(r.headers["Content-Type"],"image/webp")
                    self.assertIn("public",r.headers["Cache-Control"])
                    self.assertEqual(image[:4],b"RIFF")
                    self.assertEqual(image[8:12],b"WEBP")
                    self.assertIn(b"ANIM",image)
                    self.assertGreaterEqual(image.count(b"ANMF"), 24)
                    self.assertIn("&v=2",html)
                    self.assertIn("pf-"+id+"{--pf-webp:",html)
            for path,status in (("../server",404),("frame_unknown",404),("frame_fire&frame=frame_ice",400)):
                with self.assertRaises(urllib.error.HTTPError) as err:
                    urllib.request.urlopen(base+path,timeout=3)
                self.assertEqual(err.exception.code,status)
        finally:
            srv.shutdown();srv.server_close();t.join()

if __name__=="__main__":unittest.main()
