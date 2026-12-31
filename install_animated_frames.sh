#!/usr/bin/env bash
# Install only animated avatar cosmetics into the current live game files.
set -euo pipefail
cd /var/www/gold-hunter
revision=$(git rev-parse --verify "${1:-FETCH_HEAD}^{commit}")
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
git archive "$revision" index.html server.py frames | tar -xf - -C "$stage"
python3 - "$stage" <<'PY'
import re,sys,ast
from pathlib import Path
src=Path(sys.argv[1])
h=Path("index.html").read_text()
s=Path("server.py").read_text()
nh=(src/"index.html").read_text()
ns=(src/"server.py").read_text()
def one(pattern, text):
    hits=list(re.finditer(pattern,text,re.M|re.S))
    if len(hits)!=1:
        raise SystemExit("STOP: unexpected source structure: "+pattern)
    return hits[0].group()
def replace_line(text, prefix, source):
    pat=r"^"+re.escape(prefix)+r"[^\n]*$"
    old=one(pat,text)
    new=one(pat,source)
    return text.replace(old,new,1)
css=one(r'<style id="animated-profile-frames">.*?</style>',nh)
if 'id="animated-profile-frames"' in h:
    h=h.replace(one(r'<style id="animated-profile-frames">.*?</style>',h),css,1)
else:
    if h.count("</head>")!=1: raise SystemExit("STOP: missing HTML head")
    h=h.replace("</head>",css+"\n</head>",1)
for prefix in ("function frameClass(", "const ctFrameImages=", "function ctArt("):
    h=replace_line(h,prefix,nh)
route=one(r'^        # Public, immutable cosmetic images:.*?(?=^        # Public, read-only legal pages:)',ns)
if '# Public, immutable cosmetic images:' not in s:
    # Insert before existing GET routing, only where target.path is assigned.
    start=one(r'^    def do_GET\(self\):\n.*?^        path\s*=\s*target\.path[^\n]*\n',s)
    # Use the existing reply method, without changing its signature or other responses.
    route=route.replace('self.reply(200,asset.read_bytes(),"image/webp","public, max-age=86400");return','self.send_response(200)\n                self.send_header("Content-Type","image/webp")\n                self.send_header("Cache-Control","public, max-age=86400")\n                self.send_header("X-Content-Type-Options","nosniff")\n                body=asset.read_bytes()\n                self.send_header("Content-Length",str(len(body)))\n                self.end_headers();self.wfile.write(body);return')
    s=s.replace(start,start+route,1)
ast.parse(s)
if len(list((src/"frames").glob("*.webp")))!=19: raise SystemExit("STOP: missing frames")
for path,content in ((src/"live-index.html",h),(src/"live-server.py",s)):
    path.write_text(content)
print("PATCH OK: 19 frames, current game code preserved")
PY
backup="frames-backup-$(date +%Y%m%d-%H%M%S)-$$"
mkdir "$backup"
cp -p index.html server.py "$backup/"
if [ -d frames ]; then cp -a frames "$backup/"; fi
# Do not replace unrelated files, database or credentials.
cp "$stage/live-index.html" index.html.frames-new
cp "$stage/live-server.py" server.py.frames-new
chmod --reference=index.html index.html.frames-new
chmod --reference=server.py server.py.frames-new
chown --reference=index.html index.html.frames-new
chown --reference=server.py server.py.frames-new
mkdir -p frames
cp "$stage"/frames/*.webp frames/
chmod 755 frames
chmod 644 frames/*.webp
mv index.html.frames-new index.html
mv server.py.frames-new server.py
rollback() {
    echo "Installation check failed; restoring previous code from $backup"
    cp -p "$backup/index.html" "$backup/server.py" .
    if [ -d "$backup/frames" ]; then cp -a "$backup/frames/." frames/; fi
    systemctl restart gospodstvo.service || true
    exit 1
}
systemctl restart gospodstvo.service || rollback
ok=0
for attempt in $(seq 1 12); do
    if curl -fsS -o "$stage/check.webp" 'http://127.0.0.1:18196/api/blogger?frame=frame_fire&v=2'; then
        if cmp -s "$stage/check.webp" frames/frame_fire.webp; then ok=1;break;fi
    fi
    sleep 1
done
[ "$ok" = 1 ] || rollback
for asset in frames/frame_*.webp; do
    id=$(basename "$asset" .webp)
    curl -fsS -o "$stage/check.webp" "http://127.0.0.1:18196/api/blogger?frame=$id&v=2" || rollback
    cmp -s "$stage/check.webp" "$asset" || rollback
done
systemctl is-active --quiet gospodstvo.service || rollback
echo "OK: $(find frames -maxdepth 1 -name 'frame_*.webp' | wc -l) animated frames V2 installed; service active"
echo "Backup: $backup"
