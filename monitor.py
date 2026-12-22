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
 r=requests.get(url,timeout=25,headers={'User-Agent':'PriceMonitor/2.0 (personal price tracking)'}); r.raise_for_status(); return BeautifulSoup(r.text,'html.parser')
def structured(s,soup):
 products=[]
 for script in soup.select('script[type="application/ld+json"]'):
  try: products.extend(o for o in objects(json.loads(script.string or script.get_text())) if 'Product' in ([o.get('@type')] if isinstance(o.get('@type'),str) else o.get('@type',[])))
  except (ValueError,TypeError): pass
 for p in products:
  identity=norm(' '.join(str(p.get(k,'')) for k in ('name','sku','mpn','model')))
  if norm(s['model']) not in identity: continue
  for o in ([p['offers']] if isinstance(p.get('offers'),dict) else p.get('offers',[])):
   if not isinstance(o,dict): continue
   if 'price' not in o or o.get('priceCurrency')!='COP': continue
   price=int(float(o['price'])); condition=norm(o.get('itemCondition',p.get('itemCondition',''))); availability=norm(o.get('availability','')); available=availability.endswith('/instock')
   if any(w in identity+' '+condition for w in ['reacondicion','refurbished','usado','exhibicion','caja abierta','open box','usedcondition','damagedcondition']): continue
   new=condition.endswith('/newcondition'); geo=norm(json.dumps({k:o.get(k) for k in ('eligibleRegion','shippingDetails')},ensure_ascii=False)); bogota='bogota' in geo
   if availability.endswith(('/outofstock','/soldout','/discontinued')):
    return dict(s,time=now,price=None,status='error',reason='Agotado según la tienda',stock='agotado')
   status='verified' if new and available and bogota else 'pending'
   return dict(s,time=now,price=price,status=status,conditions={'nuevo': 'confirmado' if new else 'sin confirmar','stock':'confirmado' if available else 'sin confirmar','bogota':'confirmado' if bogota else 'sin confirmar'},reason='Precio estructurado; confirmar condiciones de pago en carrito' if status=='verified' else 'Falta confirmar condición nueva, stock o entrega Bogotá')
 raise ValueError('Sin oferta estructurada COP de la referencia exacta')
def visible(s,soup):
 # Only accept the explicitly labelled unit price in the known Homecenter layout.
 if s['store'] != 'Homecenter':
  raise ValueError('Sin precio estructurado; extracción ambigua descartada')
 for tag in soup.select('script,style,noscript,template'): tag.decompose()
 for tag in soup.find_all(string=lambda t: t and norm(s['model']) in norm(t)):
  node=tag.parent
  for _ in range(8):
   if node is None or node.name in ('body','html'): break
   txt=' '.join(node.stripped_strings)
   if len(txt)>5000: break
   if re.search(r'reacondicion|refurbished|\busado\b|exhibicion|caja abierta',norm(txt)): break
   m=re.search(r'codigo\s+587216\s+(?:-\d+%\s+)?\$\s*([1-9]\d{0,2}(?:[.,]\d{3}){2})\s+und\b',norm(txt))
   if m and s['model']=='WM22VV26R':
    return dict(s,time=now,price=int(re.sub(r'\D','',m.group(1))),status='pending',conditions={'nuevo':'sin confirmar','stock':'sin confirmar','bogota':'sin confirmar'},reason='Precio unitario del producto; confirmar stock, condición y entrega Bogotá',evidence=txt[:700])
   node=node.parent
 raise ValueError('Sin precio unitario inequívoco')
def promotions(s,soup,base):
 if not base or s['store'] not in ('Falabella','LG Colombia','Homecenter'): return []
 results=[]
 def add(price,condition,evidence):
  if 1000000<=price<base and not any(x['price']==price and x['condition']==condition for x in results):
   results.append(dict(price=price,condition=condition,evidence=evidence[:700],status='conditional'))
 amount=r'([1-9]\d{0,2}(?:[.,]\d{3}){1,2})'
 for node in soup.find_all(string=lambda t: t and re.search(r'cmr|primera compra|cupon',norm(t))):
  parent=node.parent
  for _ in range(5):
   if parent is None or parent.name in ('html','body'): break
   txt=' '.join(parent.stripped_strings); n=norm(txt)
   if len(n)>3500: break
   # Require exact product identity in the surrounding product block.
   if norm(s['model']) in n:
    for m in re.finditer(r'\$\s*'+amount+r'\s*(?:con|pagando con|en tu)\s*(?:tarjeta\s+)?(cmr|primera compra|cupon\s+[a-z0-9]+)',n):
     context=n[max(0,m.start()-45):m.end()+30]
     if not re.search(r'garantia|cuotas|instalacion|apertura|ahorra|ahorro|desde|hasta|superiores|descuento',context):
      add(int(re.sub(r'\D','',m.group(1))),m.group(2),context)
    if s['store']=='Homecenter' and s['model']=='WM22VV26R':
     for m in re.finditer(r'por compras superiores a\s*\$\s*'+amount+r'\s+en productos de lavado,?\s*ahorra\s*\$\s*'+amount+r'\s*pagando con tu cmr',n):
      minimum,discount=[int(re.sub(r'\D','',v)) for v in m.groups()]
      if base>minimum and 0<discount<base:
       add(base-discount,'CMR: descuento calculado, sujeto a vigencia y elegibilidad',n[m.start():m.end()+70])
   parent=parent.parent
 return results

def extract(s,soup):
 try: row=structured(s,soup)
 except ValueError: row=visible(s,soup)
 row['promotions']=promotions(s,soup,row.get('price'))
 return row

def catalog_vtex(s):
 from urllib.parse import urljoin
 origin=urlparse(s['url']); endpoint=f'{origin.scheme}://{origin.netloc}/api/catalog_system/pub/products/search'
 response=requests.get(endpoint,params={'ft':s['model'],'_from':0,'_to':9},timeout=20)
 response.raise_for_status(); products=response.json()
 for product in products:
  identity=norm(str(product.get('productName',''))+' '+str(product.get('productReference','')))
  if norm(s['model']) not in identity or re.search(r'reacondicion|refurbished|usado|exhibicion|caja abierta',identity): continue
  for item in product.get('items',[]):
   for seller in item.get('sellers',[]):
    if str(seller.get('sellerId'))!='1': continue
    offer=seller.get('commertialOffer',{}); price=offer.get('Price'); stock=offer.get('AvailableQuantity',0)
    if not isinstance(price,(int,float)) or not 1000000<=price<=15000000 or stock<=0: continue
    link=urljoin(s['url'],product.get('link') or s['url'])
    if urlparse(link).netloc!=origin.netloc: continue
    return dict(s,time=now,price=int(price),status='pending',conditions={'nuevo':'sin confirmar','stock':'confirmado','bogota':'sin confirmar'},reason='Catálogo público VTEX; moneda COP inferida de tienda colombiana, confirmar carrito',promotions=[],product_url=link)
 raise ValueError('Catálogo VTEX sin oferta directa disponible de referencia exacta')

def scan(s):
 errors=[]
 try:
  soup=get(s['url'])
  return extract(s,soup)
 except Exception as e: errors.append(type(e).__name__+': '+str(e)[:120])
 if s['store'] in ('Éxito','Olímpica','Whirlpool oficial') and not any('403' in e for e in errors):
  try: return catalog_vtex(s)
  except Exception as e: errors.append(type(e).__name__+': '+str(e)[:120])
 try:
  from playwright.sync_api import sync_playwright
  with sync_playwright() as p:
   browser=p.chromium.launch(headless=True)
   page=browser.new_page(locale='es-CO')
   page.goto(s['url'],wait_until='domcontentloaded',timeout=60000)
   page.wait_for_timeout(2500)
   soup=BeautifulSoup(page.content(),'html.parser'); browser.close()
  return extract(s,soup)
 except Exception as e: errors.append(type(e).__name__+': '+str(e)[:120])
 raise ValueError(' | '.join(errors))
def label(row):
 return {'verified':'Oferta verificada','pending':'Precio detectado','error':'Sin información'}.get(row['status'],row['status']) if row.get('stock')!='agotado' else 'Agotado'
def details(row):
 c=row.get('conditions',{}); return 'Nuevo: '+c.get('nuevo','sin confirmar')+' | Stock: '+c.get('stock','sin confirmar')+' | Bogotá: '+c.get('bogota','sin confirmar')
def notify(msg):
 token=os.getenv('TELEGRAM_BOT_TOKEN'); chat=os.getenv('TELEGRAM_CHAT_ID')
 if not token or not chat: return False
 try:
  r=requests.post(f'https://api.telegram.org/bot{token}/sendMessage',json={'chat_id':chat,'text':msg[:3900]},timeout=20); print('Telegram HTTP:',r.status_code,flush=True); return r.ok and r.json().get('ok',False)
 except Exception as e:
  print("Telegram error:",type(e).__name__,flush=True); return False
# Quarantine previous heuristic prices, retaining evidence for audit.
for old in H:
 if old.get('reason','').startswith('Precio visible candidato'):
  old['discarded_price']=old.get('price'); old['price']=None; old['status']='error'; old['reason']='Precio histórico ambiguo descartado V2.2'; old['alerted']=False
sources=list(C['sources']); rows=[]
for extra in [dict(store='LG Colombia',model='WM22VV26R',url='https://www.lg.com/co/lavadoras-y-secadoras/lavadoras-carga-frontal/wm22vv26r/'),dict(store='Alkosto',model='WF22C6400AP',url='https://www.alkosto.com/lavadora-samsung-carga-frontal-22-kilos-wf22c6400ap-co/p/8806095121130')]:
 if extra['model'] in C['targets'] and not any(x['url']==extra['url'] for x in sources): sources.append(extra)
C['targets'].setdefault('WF26DG8250AVCO',3200000)
C['targets'].setdefault('7MWFW6605MW',3000000)
for store,model,url in [
 ('Éxito','WM22VV26R','https://www.exito.com/lavadora-carga-frontal-22kg48lbs-lg-carga-frontal-22-kg-48lb-wm22vv26rassecol-3221614/p'),
 ('Olímpica','WM22VV26R','https://www.olimpica.com/lavadora-lg-22kg-wm22vv26r-assecol/p'),
 ('Samsung oficial','WF26DG8250AVCO','https://www.samsung.com/co/washers-and-dryers/washing-machines/wf8000d-front-loading-ai-ecobubble-ai-control-ai-wash-26-kg-black-wf26dg8250avco/'),
 ('Whirlpool oficial','7MWFW6605MW','https://www.whirlpool.com.co/lavadora-carga-frontal-23kg-xpert-inverter-7mwfw6605mw/p')]:
 if not any(x['url']==url for x in sources): sources.append(dict(store=store,model=model,url=url))
from concurrent.futures import ThreadPoolExecutor
def run(s):
 for attempt in range(2):
  try: return scan(s)
  except Exception as e:
   if attempt==0 and any(k in str(e).lower() for k in ('timeout','429','503','502','504')):
    import time; time.sleep(4); continue
   return dict(s,time=now,status='error',reason=type(e).__name__+': '+str(e)[:180],price=None)
with ThreadPoolExecutor(max_workers=3) as pool: rows.extend(pool.map(run,sources))
for row in rows:
 if row.get('price') is None and row.get('stock')!='agotado':
  old=next((x for x in reversed(H) if x['url']==row['url'] and x['model']==row['model'] and x.get('price') is not None),None)
  if old: row['last_known_price']=old['price']; row['last_known_time']=old['time']
 print(row['store'],row['model'],row['status'],row['price'],row['reason'],flush=True)
 price=row['price']; model=row['model']; previous=next((x for x in reversed(H) if x['url']==row['url'] and x['model']==model and x.get('price') is not None),None)
 baseline=C.get('baseline',{}).get(model,C['targets'][model]); target=C['targets'][model]
 if price is not None and row['status'] in ('verified','pending') and (price<=target or price<baseline or (previous and price<previous['price'])):
  last=next((x for x in reversed(H) if x['url']==row['url'] and x['model']==model and x.get('alerted')),None)
  if not last or price<last['price'] or (datetime.datetime.fromisoformat(now)-datetime.datetime.fromisoformat(last['time'])).total_seconds()>86400:
   row['alerted']=notify(f"{'⚠️ OPORTUNIDAD PENDIENTE' if row['status']=='pending' else ('🔥 PRECIO OBJETIVO' if price<=target else '📉 BAJADA DE PRECIO')}\n{model} · {row['store']}\n${price:,} COP\nEstado: {label(row)}\n{details(row)}\n{row['url']}")
 for promo in row.get('promotions',[]):
  previous_promo=next((x for x in reversed(H) if x['url']==row['url'] and any(p.get('price')==promo['price'] and p.get('condition')==promo['condition'] and p.get('alerted') for p in x.get('promotions',[]))),None)
  if not previous_promo: promo['alerted']=notify(f"🏷️ Promoción condicionada\n{model} · {row['store']}\n${promo['price']:,} COP · {promo['condition']}\nConfirmar vigencia y entrega Bogotá\n{row['url']}")
 H.append(row)
P.parent.mkdir(exist_ok=True); P.write_text(json.dumps(H[-30000:],ensure_ascii=False,indent=1))
local=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-5))); manual=os.getenv('GITHUB_EVENT_NAME')=='workflow_dispatch'
def money(n): return '$'+format(n,',').replace(',','.')
def summary(rows,targets,local):
 current=[r for r in rows if r.get('price') is not None and r['status'] in ('verified','pending')]
 historical=[r for r in rows if r.get('price') is None and r.get('last_known_price') is not None]
 lines=[f'🛒 RADAR LAVADORAS V2.8 · {local:%d/%m %H:%M}',f'🟢 Actualizadas: {len(current)} | 🟡 Históricas: {len(historical)} | 🔴 Sin datos: {len(rows)-len(current)-len(historical)}',f'🎯 Objetivos alcanzados (precios detectados): {len(set(r["model"] for r in current if r["price"]<=targets[r["model"]]))}']
 ranked=[]
 for r in current:
  ranked.append((r['price'],r,'precio normal'))
  for promo in r.get('promotions',[]): ranked.append((promo['price'],r,promo['condition']))
 lines.extend(['','🏆 Mejores precios detectados por modelo:'])
 seen=set()
 for price,r,condition in sorted(ranked,key=lambda x:x[0]):
  if r['model'] in seen: continue
  seen.add(r['model']); lines.append(f"{r['model']} · {r['store']}: {money(price)} ({condition})")
  lines.append(r.get('product_url',r['url']))
 for model,target in targets.items():
  fresh=sorted((r for r in current if r['model']==model),key=lambda r:r['price']); old=[r for r in historical if r['model']==model]; missing=[r for r in rows if r['model']==model and r not in fresh and r not in old]
  lines.extend(['',f'🔹 {model}',f'Objetivo: {money(target)}'])
  if fresh:
   best=fresh[0]['price']; lines.append(f'Mejor precio actual: {money(best)} · '+('Objetivo alcanzado' if best<=target else f'Faltan {money(best-target)} de descuento'))
   for r in fresh: lines.append(f'  {r["store"]}: {money(r["price"])} · {label(r)}')
  else: lines.append('Sin precio actualizado')
  for r in old: lines.append(f'  🟡 {r["store"]}: {money(r["last_known_price"])} histórico ({r["last_known_time"][:10]})')
  for r in missing:
   if any(x['store']==r['store'] for x in fresh+old): continue
   lines.append(f'  🔴 {r["store"]}: '+('Agotado' if r.get('stock')=='agotado' else 'Sin datos'))
 lines.extend(['','Promociones condicionadas:'])
 for r in current:
  for p in r.get('promotions',[]): lines.append(f"{r['store']} {r['model']}: {money(p['price'])} · {p['condition']}")
 if not any(r.get('promotions') for r in current): lines.append('Ninguna detectada en esta consulta')
 lines.extend(['','Los precios detectados no garantizan entrega ni condiciones de pago.','https://kwvin97.github.io/monitor-lavadoras/'])
 return '\n'.join(lines)
if manual or local.hour==8:
 print('Telegram resumen:', 'OK' if notify(summary(rows,C['targets'],local)) else 'FALLO',flush=True)
