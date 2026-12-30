"""Owner-only payment preview, no production fulfillment and no real payments."""
import os, sqlite3, uuid, time
from pathlib import Path
from yookassa_sandbox import config, api, checkout_url, SHOP, RETURN, ROOT
from yookassa_pricing import quote

DB_PATH = Path(os.environ.get('BLOGGER_YOOKASSA_TEST_DB', str(ROOT / 'yookassa-preview.sqlite3')))

def enabled():
    return os.environ.get('BLOGGER_YOOKASSA_TEST') == '1'

def open_db():
    # Outside the web root, separate from game data. Fail closed if unsafe.
    if DB_PATH.parent.stat().st_mode & 0o077:
        raise ValueError('Unsafe sandbox directory')
    if not DB_PATH.exists():
        try:
            fd=os.open(DB_PATH,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);os.close(fd)
        except FileExistsError:pass
    if DB_PATH.stat().st_mode & 0o077:raise ValueError('Unsafe sandbox database')
    db=sqlite3.connect(DB_PATH,timeout=10)
    db.row_factory=sqlite3.Row
    db.execute('CREATE TABLE IF NOT EXISTS orders (token TEXT PRIMARY KEY, uid TEXT NOT NULL, sku TEXT NOT NULL, name TEXT NOT NULL, amount TEXT NOT NULL, payment_id TEXT UNIQUE, created INTEGER NOT NULL, fulfilled INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT \'pending\')')
    db.commit()
    return db

def verify(payment, row):
    if payment.get('test') is not True or payment.get('amount') != {'value':row['amount'],'currency':'RUB'}:
        raise ValueError('Payment type or amount mismatch')
    if str(payment.get('recipient',{}).get('account_id')) != SHOP or payment.get('metadata',{}).get('sandbox_order') != row['token']:
        raise ValueError('Shop or order mismatch')
    pid=str(uuid.UUID(payment['id']))
    if row['payment_id'] and pid != row['payment_id']:raise ValueError('Payment ID mismatch')
    return pid

def process(uid, command, token, item=None, sale=False):
    if not enabled() or not uid.startswith('vk:'):raise ValueError('Sandbox unavailable')
    token=str(uuid.UUID(token))
    key=config()
    with open_db() as db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT * FROM orders WHERE token=?',(token,)).fetchone()
        if row is not None and row['uid'] != uid:raise ValueError('Unknown order')
        if row is None:
            if command!='create' or not item:raise ValueError('Unknown order')
            if db.execute('SELECT COUNT(*) FROM orders WHERE uid=? AND created>?',(uid,int(time.time())-86400)).fetchone()[0]>=20:raise ValueError('Daily sandbox limit')
            amount=quote(item,sale)['amount']['value']
            db.execute('INSERT INTO orders(token,uid,sku,name,amount,created) VALUES (?,?,?,?,?,?)',(token,uid,item['id'],item['name'],amount,int(time.time())))
            row=db.execute('SELECT * FROM orders WHERE token=?',(token,)).fetchone()
        elif command=='create' and (not item or item['id']!=row['sku']):raise ValueError('Order SKU mismatch')
        db.commit()
        if row['payment_id']:
            pay=api(key,payment_id=row['payment_id'])
        else:
            if command!='create':raise ValueError('Retry creation first')
            # Never reuse an expired provider idempotency key.
            if time.time()-row['created']>=23*3600:raise ValueError('Expired creation attempt')
            payload={'amount':{'value':row['amount'],'currency':'RUB'},'capture':True,'confirmation':{'type':'redirect','return_url':RETURN},'description':('TEST ONLY: '+row['name'])[:128],'metadata':{'sandbox_order':token}}
            pay=api(key,payload=payload,idem=token)
        pid=verify(pay,row)
        status=pay.get('status')
        if status not in ('pending','succeeded','canceled'):raise ValueError('Unknown payment status')
        if status=='succeeded' and pay.get('paid') is not True:raise ValueError('Unconfirmed payment')
        url=checkout_url(pay) if status=='pending' else None
        db.execute('BEGIN IMMEDIATE')
        current=db.execute('SELECT * FROM orders WHERE token=?',(token,)).fetchone()
        if current['payment_id'] and current['payment_id']!=pid:raise ValueError('Payment ID mismatch')
        # Terminal results cannot regress due to parallel or delayed status reads.
        if current['status'] in ('succeeded','canceled'):
            status=current['status'];url=None
        db.execute('UPDATE orders SET payment_id=?,status=?,fulfilled=CASE WHEN ?=\'succeeded\' THEN 1 ELSE fulfilled END WHERE token=?',(pid,status,status,token))
        fulfilled=db.execute('SELECT fulfilled FROM orders WHERE token=?',(token,)).fetchone()[0]
        db.commit()
        return {'token':token,'sku':row['sku'],'name':row['name'],'amount':row['amount'],'status':status,'checkout_url':url,'simulated_fulfillment':bool(fulfilled),'test':True}
