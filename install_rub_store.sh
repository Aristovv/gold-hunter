#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
cd /var/www/gold-hunter
[[ $(id -u) == 0 ]]
service=gospodstvo.service
[[ $(systemctl show "$service" -p User --value) == gospodstvo ]]
[[ $(systemctl show "$service" -p WorkingDirectory --value) == "$PWD" ]]
base=25715f9a2185cb13287c468724d2a6c47df4e5fd
head=${BLOGGER_RUB_COMMIT:?Missing verified update commit}
[[ $head =~ ^[0-9a-f]{40}$ ]]
git merge-base --is-ancestor "$head" origin/blogger-redesign-v1
git merge-base --is-ancestor "$base" "$head"
health(){ curl -fsS --max-time 2 http://127.0.0.1:18196/health | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d.get("ok") is True and d.get("game")=="blogger"'; }
health
files=(server.py index.html legal_documents.py)
backup=$(mktemp -d /root/blogger-rub-backup.XXXXXXXX)
patchfile="$backup/changes.patch"
git diff "$base" "$head" -- "${files[@]}" > "$patchfile"
[[ -s $patchfile ]]
git apply --check "$patchfile"
for f in "${files[@]}"; do cp -a -- "$f" "$backup/$f"; done
rollback(){
 trap - ERR INT TERM
 set +e
 echo "Installation failed; restoring files. Backup: $backup"
 for f in "${files[@]}"; do cp -a -- "$backup/$f" "$f"; done
 systemctl restart "$service"
 systemctl is-active "$service"
 exit 1
}
trap rollback ERR INT TERM
git apply "$patchfile"
for f in "${files[@]}"; do
 chown --reference="$backup/$f" "$f"
 chmod --reference="$backup/$f" "$f"
 runuser -u gospodstvo -- test -r "$f"
done
python3 -m py_compile server.py legal_documents.py
runuser -u gospodstvo -- env BLOGGER_PAYMENT_MODE=live PYTHONDONTWRITEBYTECODE=1 python3 -c 'import server; assert server.payment_mode("vk:123")=="off"; assert all(server.yookassa_quote(i)["price_kopeks"]==400*i["price"] for i in server.DONATE_CATALOG); print("RUB prices and disabled VK payment: OK")'
systemctl restart "$service"
ok=0
for i in {1..15}; do
 if health 2>/dev/null; then ok=1;break;fi
 sleep 1
done
[[ $ok == 1 ]]
systemctl is-active --quiet "$service"
trap - ERR INT TERM
echo "OK: RUB catalogue, VK payments disabled; YooKassa TEST ONLY. Backup: $backup"
