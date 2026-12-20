# VK Donut: бот /инфа

Дополнительный сервис для официальной беседы сообщества vk.ru/blogger_game.
Ирис продолжает модерировать чат. Бот не меняет игровые платежи, не создаёт
аккаунты, не начисляет деньги и не меняет игровой прогресс.

## Доступ

- Команда /инфа без аргументов показывает только игровой аккаунт отправителя.
  Ответ виден участникам официального чата: игрок отправляет команду
  самостоятельно, чтобы поделиться своей статистикой.
- VK API groups.getMembers с filter=donut проверяет действующую подписку
  на сообщество при каждом запросе, без кэша. При сбое доступ закрыт.
  Настройте **один** платный уровень VK Donut за 99 ₽/месяц.
  Метод проверяет наличие подписки, а не размер платежа или конкретный уровень.
  При добавлении других уровней необходимо пересмотреть проверку.
- Бот читает SQLite в режиме mode=ro и query_only, берёт аккаунт по vk:ID,
  вычисляет начислившийся к моменту запроса рост в памяти.
- Сведения о чужих аккаунтах, приватных ключах и платежах не выдаются.
- 20 секунд между запросами одного игрока. В других беседах и личных
  сообщениях бот не отвечает.
- Владелец один раз отправляет /привязать из собственного VK-профиля в
  официальной беседе. Идентификатор сохраняется отдельно от базы игры.

## ВКонтакте

1. В сообществе включите сообщения; сообщество уже должно быть участником
   официального чата с правом читать сообщения.
2. В «Управление → Работа с API» создайте ключ **сообщества** с правом
   доступа к сообщениям. Для проверки Донут может требоваться доступ
   к управлению сообществом/спискам участников; сначала попробуйте минимальные
   права и выполните проверку ниже. Не используйте ключ приложения или пароль
   аккаунта. Не передавайте ключ в чат или GitHub.
3. Включите Bots Long Poll, версия 5.199, тип события «Входящее сообщение»
   (message_new). Не отключайте имеющиеся нужные события.
4. Создайте один платный уровень VK Donut стоимостью 99 ₽/месяц.
   Не обещайте игровую валюту, VIP или другие внутриигровые вещи за эту подписку.

## Установка на VPS

Выполните как администратор VPS. Никакого git checkout/reset и перезапуска
gospodstvo.service не требуется. В папке игры уже должны находиться актуальные
server.py и legal_documents.py. Команды не заменяют эти файлы.

```bash
cd /var/www/gold-hunter
git fetch origin blogger-vk
git show origin/blogger-vk:vk_chat_bot.py > /tmp/blogger-chat-new.py
python3 -m py_compile /tmp/blogger-chat-new.py
install -m 644 /tmp/blogger-chat-new.py /var/www/gold-hunter/vk_chat_bot.py
rm -f /tmp/blogger-chat-new.py
```

Создайте конфигурацию отдельно, вводя ключ скрыто. Из настроек API сообщества
возьмите числовой ID сообщества (положительное число). ID владельца по умолчанию
523218982. Введите ключ только в терминал VPS:

```bash
bash <<'SETUP'
set -eu
umask 077
read -r -p 'Числовой ID сообщества: ' group </dev/tty
[[ "$group" =~ ^[1-9][0-9]*$ ]] || exit 1
read -r -s -p 'Ключ API сообщества: ' token </dev/tty
printf '\n'
[[ "$token" =~ ^[A-Za-z0-9_.-]+$ ]] || exit 1
install -d -m 700 /etc/blogger-chat
printf 'BLOGGER_CHAT_GROUP_ID=%s\nBLOGGER_CHAT_OWNER_ID=523218982\nBLOGGER_CHAT_TOKEN=%s\nBLOGGER_DB=/var/lib/gospodstvo/blogger.db\n' "$group" "$token" > /etc/blogger-chat/bot.env
chmod 600 /etc/blogger-chat/bot.env
unset token
SETUP
```

Проверить API и игру без отправки сообщений (ключ загружается systemd,
не выводится на экран):

```bash
systemd-run --wait --pipe --collect \
  -p EnvironmentFile=/etc/blogger-chat/bot.env \
  -p WorkingDirectory=/var/www/gold-hunter \
  /usr/bin/python3 /var/www/gold-hunter/vk_chat_bot.py --check
```

Если проверка успешна, установите службу от имени того же пользователя,
что и игра. Если игровая служба использует нестандартный путь к БД,
исправьте BLOGGER_DB в закрытом файле конфигурации.

```bash
bash <<'SETUP'
set -eu
game_user=$(systemctl show gospodstvo.service -p User --value)
game_user=${game_user:-root}
cat > /etc/systemd/system/blogger-chat.service <<EOF
[Unit]
Description=Blogger VK community chat statistics bot
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$game_user
WorkingDirectory=/var/www/gold-hunter
EnvironmentFile=/etc/blogger-chat/bot.env
ExecStart=/usr/bin/python3 /var/www/gold-hunter/vk_chat_bot.py
Restart=on-failure
RestartSec=5
StateDirectory=blogger-chat
StateDirectoryMode=0700
UMask=0077
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now blogger-chat.service
systemctl is-active blogger-chat.service
SETUP
```

Отправьте /привязать от VK ID владельца в официальном чате. Проверьте /инфа
с аккаунта без подписки и с аккаунта с оплаченной подпиской. До проверки
обоих сценариев не рекламируйте подписку. Проверка --check не доказывает
работу платного доступа или доставки сообщений в конкретной беседе.

Проверка логов: journalctl -u blogger-chat.service -n 30 --no-pager
(код не пишет ключи, ответы VK или игровую статистику в журнал).
Остановка: systemctl disable --now blogger-chat.service
(игра и Ирис продолжат работать).
Для перепривязки остановите службу, удалите только
/var/lib/blogger-chat/peer, запустите службу и повторите /привязать.
