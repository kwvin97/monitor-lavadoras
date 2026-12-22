import json, os, re, datetime, pathlib, requests, unicodedata
from bs4 import BeautifulSoup
from urllib.parse import urlparse, quote_plus
P=pathlib.Path('docs/history.json'); C=json.load(open('config.json')); now=datetime.datetime.now(datetime.timezone.utc).isoformat(); H=json.loads(P.read_text()) if P.exists() else []
def norm(s): return ''.join(c for c in unicodedata.normalize('NFKD',str(s).lower()) if not unicodedata.combining(c))
def objects(x):
 if isinstance(x,dict):
  yield x
  for v in x.values(): yield from objects(v)
 elif isinstance(x,list):
  for v in x: yield from objects(v)
def get(url):
 r=requests.get(url,timeout=15,headers={'User-Agent':'PriceMonitor/2.0 (personal price tracking)'}); r.raise_for_status(); return BeautifulSoup(r.text,'html.parser')
def discover(store,base,model):
 # Public search results are leads, never prices or proof of availability.
 host=urlparse(base).hostname.removeprefix('www.'); soup=get('https://www.google.com/search?q='+quote_plus('site:'+host+' '+model)); out=[]
 from urllib.parse import parse_qs
 for a in soup.select('a[href]'):
  u=a['href']; u=parse_qs(urlparse(u).query).get('q',[u])[0] if u.startswith('/url?') else u
  h=urlparse(u).hostname or ''
  if u.startswith('https://') and (h==host or h.endswith('.'+host)) and model.lower() in u.lower() and u not in out: out.append(u)
 return out[:1]
def scan(s):
 soup=get(s['url']); products=[]
 for script in soup.select('script[type="application/ld+json"]'):
  try: products.extend(o for o in objects(json.loads(script.string or script.get_text())) if 'Product' in ([o.get('@type')] if isinstance(o.get('@type'),str) else o.get('@type',[])))
  except (ValueError,TypeError): pass
 for p in products:
  identity=norm(' '.join(str(p.get(k,'')) for k in ('name','sku','mpn','model','description')))
  if norm(s['model']) not in identity: continue
  for o in objects(p.get('offers',[])):
   if 'price' not in o or o.get('priceCurrency')!='COP': continue
   price=int(float(o['price'])); condition=norm(o.get('itemCondition',p.get('itemCondition',''))); available=norm(o.get('availability','')).endswith('/instock')
   if any(w in identity+' '+condition for w in ['reacondicion','refurbished','usado','exhibicion','caja abierta','open box','usedcondition','damagedcondition']): continue
   new=condition.endswith('/newcondition'); geo=norm(json.dumps({k:o.get(k) for k in ('eligibleRegion','shippingDetails')},ensure_ascii=False)); bogota='bogota' in geo
   status='verified' if new and available and bogota else 'pending'
   return dict(s,time=now,price=price,status=status,reason='Precio estructurado; confirmar condiciones de pago en carrito' if status=='verified' else 'Falta confirmar condición nueva, stock o entrega Bogotá')
 raise ValueError('Sin oferta estructurada COP de la referencia exacta')
def notify(msg):
 token=os.getenv('TELEGRAM_BOT_TOKEN'); chat=os.getenv('TELEGRAM_CHAT_ID')
 if not token or not chat: return False
 try:
  r=requests.post(f'https://api.telegram.org/bot{token}/sendMessage',json={'chat_id':chat,'text':msg[:3900]},timeout=20); return r.ok and r.json().get('ok',False)
 except Exception: return False
sources=list(C['sources']); rows=[]
from concurrent.futures import ThreadPoolExecutor
pairs=[(store,base,model) for store,base in C['stores'].items() for model in C['targets'] if not any(s['store']==store and s['model']==model for s in sources)]
def lookup(pair):
 store,base,model=pair
 try: urls=discover(store,base,model)
 except Exception: urls=[]
 return [dict(store=store,model=model,url=u) for u in urls] or [dict(store=store,model=model,url=base,time=now,status='error',price=None,reason='Sin ficha localizada por búsqueda pública')]
with ThreadPoolExecutor(max_workers=6) as pool:
 for result in pool.map(lookup,pairs):
  for s in result:
   if 'status' in s: rows.append(s)
   else: sources.append(s)
def run(s):
 try: return scan(s)
 except Exception as e: return dict(s,time=now,status='error',reason=type(e).__name__+': '+str(e)[:180],price=None)
with ThreadPoolExecutor(max_workers=6) as pool: rows.extend(pool.map(run,sources))
for row in rows:
 print(row['store'],row['model'],row['status'],row['price'],row['reason'],flush=True)
 price=row['price']; model=row['model']; previous=next((x for x in reversed(H) if x['url']==row['url'] and x['model']==model and x.get('price') is not None),None)
 baseline=C.get('baseline',{}).get(model,C['targets'][model]); target=C['targets'][model]
 if price is not None and row['status']=='verified' and (price<=target or price<baseline or (previous and price<previous['price'])):
  last=next((x for x in reversed(H) if x['url']==row['url'] and x['model']==model and x.get('alerted')),None)
  if not last or price<last['price'] or (datetime.datetime.fromisoformat(now)-datetime.datetime.fromisoformat(last['time'])).total_seconds()>86400:
   row['alerted']=notify(f"{'🔥 PRECIO OBJETIVO' if price<=target else '📉 BAJADA DE PRECIO'}\n{model} · {row['store']}\n${price:,} COP\nNuevo, stock y Bogotá declarados; confirma pago y envío en carrito.\n{row['url']}")
 H.append(row)
P.parent.mkdir(exist_ok=True); P.write_text(json.dumps(H[-30000:],ensure_ascii=False,indent=1))
local=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-5))); manual=os.getenv('GITHUB_EVENT_NAME')=='workflow_dispatch'
if manual or local.hour==8:
 valid=[r for r in rows if r['status']=='verified']; pending=[r for r in rows if r['status']=='pending']; errors=[r for r in rows if r['status']=='error']; msg=f'🟢 Radar V2 · {local:%d/%m %H:%M}\nVerificadas: {len(valid)} | Pendientes: {len(pending)} | Sin datos: {len(errors)}\n'
 for r in sorted(valid,key=lambda x:x['price'])[:5]: msg+=f"\n{r['store']} {r['model']}: ${r['price']:,}"
 msg+='\nLas pendientes no son ofertas confirmadas.\nhttps://kwvin97.github.io/monitor-lavadoras/'
 print('Telegram resumen:', 'OK' if notify(msg) else 'FALLO',flush=True)
