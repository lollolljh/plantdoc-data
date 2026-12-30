import json,urllib.request
x=json.load(open('d/index.json'));n=0
for v in x['items'][::max(1,len(x['items'])//12)]:
    if not v[4]: continue
    for u in (v[4],v[4].replace('http://','https://')):
        try:
            r=urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Dalvik/2.1.0'}),timeout=30);b=r.read();print('T',v[2],u[:5],r.status,r.headers.get('Content-Type'),len(b),b[:4])
        except Exception as e: print('T',v[2],u[:5],type(e).__name__,e if 'HTTP' in str(e) else getattr(e,'reason',''))
