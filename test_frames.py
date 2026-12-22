"""Public cosmetic assets: catalog, format, safe path and caching checks."""
import threading, unittest, urllib.request, urllib.error
import server as s

class AnimatedFrameTest(unittest.TestCase):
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
