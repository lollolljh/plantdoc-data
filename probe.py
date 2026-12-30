import urllib.request,re
for n in ('15180248','15180250'):
    for u in (f'https://www.data.go.kr/data/{n}/openapi.do',f'https://www.data.go.kr/biz/dcat/metadata/{n}.do'):
        try: h=urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=40).read().decode('utf8','replace')
        except Exception as e: print('T',u,type(e).__name__,e);continue
        print('T',n,len(h))
        seen=set()
        for m in re.finditer(r'swagger|"paths"|operationId|pestapi|oprtin|publicDataDetailPk|publicDataPk',h):
            s=h[max(0,m.start()-60):m.end()+160].replace('\n',' ')
            if s[:90] not in seen and len(seen)<22: seen.add(s[:90]);print('T   ',re.sub(r'\s+',' ',s))
