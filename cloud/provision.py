"""Administrator CLI; never takes passwords on command line."""
import argparse, hashlib, json, os, secrets, sys, time
from pathlib import Path
from cloud.portal import db, initialize
p=argparse.ArgumentParser();p.add_argument('--state',required=True);p.add_argument('--username',required=True);p.add_argument('--gateway-config',required=True);p.add_argument('--port',type=int,required=True);p.add_argument('--origin',required=True);p.add_argument('--invite-file',required=True);a=p.parse_args()
if not a.username.isascii() or not a.username.replace('-','').isalnum():p.error('invalid username')
if not 1024<=a.port<=65535:p.error('invalid port')
os.umask(0o077);root=Path(a.state);root.mkdir(parents=True,exist_ok=True);initialize(root/'portal.db')
cfg=json.loads(Path(a.gateway_config).read_text());cfg['connection_mode']='remote';cfg['server_host']='www.nrlptt.com';cfg['server_port']=60050
# The worker config is fixed and cannot be overwritten through browser connection fields.
secret=secrets.token_urlsafe(48);token=secrets.token_urlsafe(32);username=a.username.lower()
worker=root/'workers'/username;worker.mkdir(parents=True,exist_ok=False)
cfg['presets_file']=str(worker/'channels.json')
identity=(cfg['server_host'],cfg['callsign'],cfg['private_room']);controller=(cfg['server_host'],cfg['callsign'],cfg['controller_ssid']);device=(cfg['server_host'],cfg['callsign'],cfg['device_ssid'])
for file in (root/'workers').glob('*/config.json'):
 other=json.loads(file.read_text())['gateway']
 if identity==(other['server_host'],other['callsign'],other['private_room']) or controller==(other['server_host'],other['callsign'],other['controller_ssid']) or device==(other['server_host'],other['callsign'],other['device_ssid']):raise SystemExit('Duplicate NRL room, device or controller identity')
with db(root/'portal.db') as c:
 c.execute('INSERT INTO users(username,invite,invite_until,worker,secret) VALUES(?,?,?,?,?)',(username,hashlib.sha256(token.encode()).hexdigest(),time.time()+86400,'http://127.0.0.1:'+str(a.port),secret))
(worker/'config.json').write_text(json.dumps({'secret':secret,'gateway':cfg,'shutdown_state':str(worker/'shutdown.json')},ensure_ascii=False,indent=2))
Path(a.invite_file).write_text(a.origin+'/activate#'+token+'\n')
print('Created invited account '+username+'; invitation saved privately to '+a.invite_file)
