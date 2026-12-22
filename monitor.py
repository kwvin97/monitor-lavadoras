import json, os, re, datetime, pathlib, requests
from bs4 import BeautifulSoup
from urllib.parse import urlparse
P=pathlib.Path('docs/history.json'); C=json.load(open('config.json')); now=datetime.datetime.now(datetime.timezone.utc).isoformat()
H=json.loads(P.read_text()) if P.exists() else []
def norm(s):
 import unicodedata
 return ''.join(c for c in unicodedata.normalize('NFKD',str(s).lower()) if not unicodedata.combining(c))
def objects(x):
 if isinstance(x,dict):
  yield x
  for v in x.values(): yield from objects(v)
 elif isinstance(x,list):
  for v in x: yield from objects(v)
def scan(s):
 r=requests.get(s['url'],timeout=35,headers={'User-Agent':'PriceMonitor/1.0 (personal price tracking)' }); r.raise_for_status()
 soup=BeautifulSoup(r.text,'html.parser'); body=norm(soup.get_text(' ',strip=True)); products=[]
 for script in soup.select('script[type="application/ld+json"]'):
  try: products.extend(o for o in objects(json.loads(script.string or script.get_text())) if 'Product' in ([o.get('@type')] if isinstance(o.get('@type'),str) else o.get('@type',[])))
  except (ValueError,TypeError): pass
 for p in products:
  identity=norm(' '.join(str(p.get(k,'')) for k in ('name','sku','mpn','model','description')))
  if norm(s['model']) not in identity: continue
  for o in objects(p.get('offers',[])):
   if 'price' not in o or o.get('priceCurrency')!='COP': continue
   price=int(float(o['price'])); condition=str(o.get('itemCondition',p.get('itemCondition',''))).lower(); available=str(o.get('availability','')).lower().endswith('/instock')
   bad=any(w in identity for w in ['reacondicion','refurbished','usado','exhibicion','caja abierta','open box'])
   if bad or any(w in condition for w in ['used','refurbished','damaged']): continue
   new=condition.endswith('/newcondition')
   # Only explicit offer-level geographic evidence is accepted, not a generic city mention.
   geo=norm(json.dumps({k:o.get(k) for k in ('eligibleRegion','shippingDetails','availableDeliveryMethod')},ensure_ascii=False)); bogota='bogota' in geo
   status='verified' if new and available and bogota else 'pending'
   return dict(s,time=now,price=price,status=status,reason='' if status=='verified' else 'Falta evidencia explícita de condición nueva, stock o entrega Bogotá')
 raise ValueError('Sin oferta estructurada COP de la referencia exacta')
def notify(row):
 token=os.getenv('TELEGRAM_BOT_TOKEN'); chat=os.getenv('TELEGRAM_CHAT_ID')
 if not token or not chat: return False
 msg=f"Oferta {row['model']} — {row['store']}\n${row['price']:,} COP\nNuevo; stock y región Bogotá declarados por la oferta. Confirma en carrito.\n{row['url']}"
 r=requests.post(f'https://api.telegram.org/bot{token}/sendMessage',json={'chat_id':chat,'text':msg},timeout=20); r.raise_for_status(); return True
for s in C['sources']:
 try: row=scan(s)
 except Exception as e: row=dict(s,time=now,status='error',reason=str(e)[:250],price=None)
 if row['status']=='verified' and row['price']<=C['targets'][s['model']]:
  previous=next((x for x in reversed(H) if x['url']==s['url'] and x.get('alerted')),None)
  if not previous or previous['price']>row['price'] or (datetime.datetime.fromisoformat(now)-datetime.datetime.fromisoformat(previous['time'])).total_seconds()>86400:
   try: row['alerted']=notify(row)
   except Exception: row['alerted']=False
 H.append(row)
P.parent.mkdir(exist_ok=True); P.write_text(json.dumps(H[-30000:],ensure_ascii=False,indent=1))
