import json,urllib.request,os,hashlib,collections
x=json.load(open('d/index.json'));os.makedirs('pics');ty=collections.Counter()
L=[v[4] for v in x['items'] if v[3] in('고추','벼','콩','사과') and v[4]][:70]
for c in x['crops']:
    if c['n'] in('고추','벼'):
        for d in json.load(open('d/'+c['f']))[:14]: L+=[p['u'] for p in d['pics'][:3]]
sz=[]
for u in dict.fromkeys(L):
    for s in('https','http'):
        try:
            r=urllib.request.urlopen(urllib.request.Request(s+u[4:] if u.startswith('http:') else u,headers={'User-Agent':'Dalvik/2.1.0'}),timeout=40);b=r.read();ty[(s,r.status,r.headers.get('Content-Type'),b[:3].hex())]+=1;sz.append(len(b));open('pics/'+hashlib.sha1(u.encode()).hexdigest()+'.jpg','wb').write(b);break
        except Exception as e: ty[(s,type(e).__name__,str(e)[:40])]+=1
print('T',ty);sz.sort();print('T n',len(sz),'중간크기',sz[len(sz)//2],'최대',sz[-1],'최소',sz[0])
