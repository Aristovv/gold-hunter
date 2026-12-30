#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
cd /var/www/gold-hunter
[[ $(id -u) == 0 ]]
service=gospodstvo.service
[[ $(systemctl show "$service" -p User --value) == gospodstvo ]]
[[ $(systemctl show "$service" -p WorkingDirectory --value) == "$PWD" ]]
[[ $(git hash-object index.html) == 0f15a2a63a3c19b368f1d46957522ced485d1ed6 ]]
base=fc7a5c967d81fb07b1dcbdd72ae91fc6880556c0
change=562fe49cd4eb2c912e1a01308682abaf5e1a1d76
ref=origin/blogger-redesign-v1
# The installer and modules are retrieved from the same verified branch head.
head=${BLOGGER_YOO_INSTALL_COMMIT:-$(git rev-parse "$ref")}
[[ $head =~ ^[0-9a-f]{40}$ ]]
git merge-base --is-ancestor "$head" "$ref"
[[ -f /etc/gold-hunter/yookassa-test.env ]]
curl -fsS --max-time 3 http://127.0.0.1:18196/health | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d.get("ok") is True and d.get("game")=="blogger"'
backup=$(mktemp -d /root/blogger-yookassa-backup.XXXXXXXX)
patchfile="$backup/changes.patch"
git diff "$base" "$change" -- server.py index.html > "$patchfile"
git apply --check "$patchfile"
files=(server.py index.html yookassa_checkout.py yookassa_sandbox.py yookassa_pricing.py)
override=/etc/systemd/system/gospodstvo.service.d/90-yookassa-test.conf
private=/var/lib/blogger-yookassa-test
for f in "${files[@]}"; do if [[ -e $f ]]; then cp -a -- "$f" "$backup/$f"; fi; done
if [[ -e $override ]]; then cp -a -- "$override" "$backup/service.conf"; fi
mkdir "$backup/stage"
for f in yookassa_checkout.py yookassa_sandbox.py yookassa_pricing.py; do git show "$head:$f" > "$backup/stage/$f"; done
python3 -m py_compile "$backup/stage/"*.py
rollback(){
  trap - ERR INT TERM
  set +e
  echo "Installation failed. Restoring previous files. Backup: $backup"
  for f in "${files[@]}"; do if [[ -e $backup/$f ]]; then cp -a -- "$backup/$f" "$f"; else rm -f -- "$f"; fi; done
  if [[ -e $backup/service.conf ]]; then cp -a -- "$backup/service.conf" "$override"; else rm -f -- "$override"; fi
  systemctl daemon-reload
  systemctl restart "$service"
  systemctl is-active "$service"
  exit 1
}
trap rollback ERR INT TERM
# Service account can read only the dedicated sandbox secret copy and own its ledger.
group=$(id -gn gospodstvo)
install -d -m 700 -o gospodstvo -g "$group" "$private"
install -m 600 -o gospodstvo -g "$group" /etc/gold-hunter/yookassa-test.env "$private/yookassa-test.env"
git apply "$patchfile"
# git apply creates replacement files under the installer umask. Restore the exact previous owner and mode.
for f in server.py index.html; do
  chown --reference="$backup/$f" "$f"
  chmod --reference="$backup/$f" "$f"
  runuser -u gospodstvo -- test -r "$f"
done
for f in yookassa_checkout.py yookassa_sandbox.py yookassa_pricing.py; do install -m 644 "$backup/stage/$f" "$f"; done
python3 -m py_compile server.py yookassa_checkout.py yookassa_sandbox.py yookassa_pricing.py
runuser -u gospodstvo -- env BLOGGER_YOOKASSA_TEST_ROOT="$private" BLOGGER_YOOKASSA_TEST=1 PYTHONDONTWRITEBYTECODE=1 python3 -c 'import yookassa_sandbox as y,yookassa_checkout as c; y.config(); d=c.open_db();d.close();print("Sandbox config and database: OK")'
install -d -m 755 "$(dirname "$override")"
printf '[Service]\nEnvironment=BLOGGER_YOOKASSA_TEST=1\nEnvironment=BLOGGER_YOOKASSA_TEST_ROOT=%s\nEnvironment=BLOGGER_YOOKASSA_TEST_DB=%s/yookassa-preview.sqlite3\nReadWritePaths=%s\n' "$private" "$private" "$private" > "$override"
chmod 644 "$override"
systemctl daemon-reload
systemctl restart "$service"
ok=0
for i in {1..15}; do
  if curl -fsS --max-time 2 http://127.0.0.1:18196/health | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d.get("ok") is True and d.get("game")=="blogger"' 2>/dev/null; then ok=1;break;fi
  sleep 1
done
[[ $ok == 1 ]]
systemctl is-active --quiet "$service"
trap - ERR INT TERM
echo "OK: YooKassa TEST ONLY enabled for authorized administrators. Backup: $backup"
