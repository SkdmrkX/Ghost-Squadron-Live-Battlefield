import asyncio, os, time, math, zlib, re, secrets, logging
log=logging.getLogger("uvicorn.error")
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request, HTTPException
from fastapi.responses import FileResponse
MODE=os.getenv('MODE','demo'); HOST=os.getenv('TACVIEW_HOST',''); KEY=os.getenv('VIEW_KEY',''); PORT=int(os.getenv('TACVIEW_PORT','42674'))
class Feed:
 def __init__(self): self.units={}; self.lon=0; self.lat=0; self.status='waiting'; self.updated=0
 def line(self,line):
  if line.startswith('#'): self.updated=time.time(); return
  if line.startswith('-'): self.units.pop(line[1:].strip(),None); return
  parts=re.split(r'(?<!\\),',line); ident=parts[0]
  if not re.fullmatch('[0-9a-fA-F]+',ident): return
  props=dict(p.split('=',1) for p in parts[1:] if '=' in p)
  if ident=='0':
   for k,a in [('ReferenceLongitude','lon'),('ReferenceLatitude','lat')]:
    if k in props: setattr(self,a,float(props[k]))
   return
  u=self.units.setdefault(ident,{'id':ident,'t':[]})
  for k,v in props.items():
   if k=='T':
    for i,x in enumerate(v.split('|')):
     while len(u['t'])<=i: u['t'].append(None)
     if x: u['t'][i]=float(x)
   else: u[k]=v
 def snapshot(self):
  out=[]
  for u in self.units.values():
   t=u['t']; typ=u.get('Type','')
   if len(t)<2 or None in t[:2] or not any(x in typ for x in ('Air','Ground','Sea')): continue
   out.append(dict(id=u['id'],lon=self.lon+t[0],lat=self.lat+t[1],alt=t[2] if len(t)>2 else None,heading=t[5] if len(t)>5 else None,name=u.get('Name','Unknown'),pilot=u.get('Pilot',''),color=u.get('Color','Gray'),type=typ,speed=u.get('IAS')))
  return dict(mode=MODE,status=self.status,updated=self.updated,units=out)
feed=Feed()
INGEST_KEY=os.getenv('INGEST_KEY','')
campaign={'zones':{},'updated':0}
mission={'units':[], 'updated':0}
TELEMETRY_KEY=os.getenv('TELEMETRY_KEY','')
saved={'units':[], 'updated':0, 'received':0, 'missions':[], 'defenses':{}}
def snapshot():
 if MODE=='saved': return dict(mode='saved',status=('waiting for save' if not saved['received'] else 'saved snapshot' if time.time()-saved['received']<90 else 'forwarder offline'),**saved)
 if time.time()-mission['updated']<35: return dict(mode='live',status='receiving',**mission)
 return feed.snapshot()


def crc64(b):
 c=0
 for x in b:
  c^=x<<56
  for _ in range(8): c=((c<<1)^ (0x42F0E1EBA9EA3693 if c>>63 else 0))&0xffffffffffffffff
 return c
async def live():
 attempt=0
 while True:
  w=None
  try:
   feed.status='connecting'; feed.units.clear(); feed.updated=0; feed.lon=feed.lat=0
   log.info('Tacview: connecting to %s:%s', HOST, PORT)
   r,w=await asyncio.wait_for(asyncio.open_connection(HOST,PORT),10)
   log.info('Tacview: TCP connected; waiting for protocol handshake')
   p=os.getenv('TACVIEW_PASSWORD','').encode('utf-16le'); h=(crc64(p) if attempt%2==0 else zlib.crc32(p)) if p else 0
   w.write(f'XtraLib.Stream.0\nTacview.RealTimeTelemetry.0\nGhost Squadron\n{h:x}\0'.encode()); await w.drain()
   hello=await asyncio.wait_for(r.readuntil(b'\0'),10)
   if not hello.startswith(b'XtraLib.Stream.0\nTacview.RealTimeTelemetry.0\n'): raise ValueError('protocol')
   log.info('Tacview: handshake received')
   while True:
    line=await asyncio.wait_for(r.readline(),30)
    if not line: raise EOFError()
    try: feed.line(line.decode('utf-8',errors='replace').strip())
    except ValueError: continue
    feed.status='receiving'
  except Exception as exc:
   log.warning('Tacview connection failed: %s: %s', type(exc).__name__, str(exc))
   feed.status='disconnected'; feed.units.clear(); attempt+=1
  finally:
   if w: w.close()
  await asyncio.sleep(5)
async def demo():
 while True:
  now=time.time(); feed.status='simulation'; feed.updated=now
  for i in range(8):
   a=now/90+i; air=i<6
   feed.units[str(i+1)]={'id':str(i+1),'t':[-0.8+i*.14+(.12 if air else .02)*math.cos(a),49.25+(.1 if air else .02)*math.sin(a),1800+i*200 if air else 0,0,0,(math.degrees(-a)+360)%360], 'Name':['P-51D','Spitfire','P-47D','Bf 109','Fw 190','Bf 109','Sherman','Panzer'][i],'Pilot':f'Demo Pilot {i+1}' if air else '', 'Color':'Blue' if i in (0,1,2,6) else 'Red','Type':'Air+FixedWing' if air else 'Ground+Armor'}
  await asyncio.sleep(.5)
@asynccontextmanager
async def lifespan(app):
 if MODE not in ('demo','live','saved') or (MODE=='live' and not HOST): raise RuntimeError('Live mode requires TACVIEW_HOST')
 log.info('Battlefield startup: mode=%s; spectator password enabled=%s', MODE, bool(KEY))
 task=asyncio.create_task(demo() if MODE=='demo' else live()) if MODE!='saved' else None
 yield
 if task: task.cancel()
app=FastAPI(lifespan=lifespan)
@app.get('/config')
def config(): return {'password_required':bool(KEY)}
@app.post('/campaign')
async def update_campaign(request:Request):
 if not INGEST_KEY or not secrets.compare_digest(request.headers.get('authorization',''), 'Bearer '+INGEST_KEY): raise HTTPException(403)
 data=await request.json(); zones=data.get('zones') if isinstance(data,dict) else None
 if not isinstance(zones,dict) or len(zones)>500 or any(not isinstance(k,str) or type(v) is not int or v not in (0,1,2) for k,v in zones.items()): raise HTTPException(400,'Expected zones mapping to coalition 0, 1 or 2')
 campaign.update(zones=zones,updated=time.time()); return {'ok':True,'zones':len(zones)}

@app.get('/')
def index(): return FileResponse(os.path.join(os.path.dirname(__file__),'index.html'))
@app.get('/health')
def health(): return {'mode':MODE,'status':snapshot()['status'],'mission_updated':mission['updated'],'saved_updated':saved['updated'],'saved_received':saved['received'],'saved_units':len(saved['units']), 'saved_players':sum(bool(u.get('pilot')) for u in saved['units']), 'saved_ai_aircraft':sum('Air' in u['type'] and not u.get('pilot') for u in saved['units']), 'saved_ground':sum('Ground' in u['type'] for u in saved['units']), 'saved_ships':sum('Sea' in u['type'] for u in saved['units'])}
@app.websocket('/ws')
async def ws(s:WebSocket):
 await s.accept()
 try:
  supplied=await asyncio.wait_for(s.receive_text(),10)
  if KEY and not secrets.compare_digest(supplied,KEY): await s.close(code=1008); return
  while True:
   await s.send_json({**snapshot(), 'campaign':campaign}); await asyncio.sleep(.5)
 except (WebSocketDisconnect,RuntimeError,asyncio.TimeoutError): pass

@app.post('/telemetry')
async def telemetry(request:Request):
 if not TELEMETRY_KEY or not secrets.compare_digest(request.headers.get('authorization',''),'Bearer '+TELEMETRY_KEY): raise HTTPException(403)
 raw=await request.body()
 if len(raw)>4000000: raise HTTPException(413)
 import json
 try: data=json.loads(raw); units=data['units']; assert isinstance(units,list) and len(units)<=15000
 except (ValueError,KeyError,TypeError,AssertionError): raise HTTPException(400)
 clean=[]
 for u in units:
  if not isinstance(u,dict) or not all(isinstance(u.get(k),str) for k in ('id','name','pilot','type','color')): raise HTTPException(400)
  if not all(type(u.get(k)) in (int,float) and math.isfinite(u[k]) for k in ('lat','lon','alt','heading')): raise HTTPException(400)
  clean.append({k:u[k] for k in ('id','name','pilot','type','color','lat','lon','alt','heading')})
 mission.update(units=clean,updated=time.time())
 return {'ok':True,'units':len(clean)}

@app.post('/saved')
async def ingest_saved(request:Request):
 key=os.getenv('BATTLEFIELD_KEY','')
 if not key or not secrets.compare_digest(request.headers.get('authorization',''),'Bearer '+key): raise HTTPException(403)
 raw=await request.body()
 if len(raw)>2000000: raise HTTPException(413)
 import json
 try:
  d=json.loads(raw); zones=d['zones']; units=d['units']; stamp=d['source_updated']; missions=d['missions']; defenses=d['defenses']
  assert type(stamp) in (int,float) and math.isfinite(stamp) and 0<stamp<=time.time()+300
  assert isinstance(zones,dict) and len(zones)<=500 and all(isinstance(k,str) and type(v) is int and v in (0,1,2) for k,v in zones.items())
  assert isinstance(units,list) and len(units)<=5000
  for u in units:
   assert all(isinstance(u[k],str) for k in ('id','name','pilot','color','type'))
   assert all(type(u[k]) in (int,float) and math.isfinite(u[k]) for k in ('lat','lon','alt'))
   assert -90<=u['lat']<=90 and -180<=u['lon']<=180
   assert u['heading'] is None or (type(u['heading']) in (int,float) and math.isfinite(u['heading']))
  assert isinstance(missions,list) and all(isinstance(m,str) for m in missions) and isinstance(defenses,dict)
  assert all(isinstance(v,dict) and all(isinstance(k,str) and type(n) is int and n>=0 for k,n in v.items()) for v in defenses.values())
 except (ValueError,KeyError,TypeError,AssertionError): raise HTTPException(400)
 if stamp<saved['updated']: raise HTTPException(409)
 saved.update(units=units,updated=stamp,received=time.time(),missions=missions,defenses=defenses)
 campaign.update(zones=zones,updated=stamp)
 return {'ok':True,'units':len(units)}
