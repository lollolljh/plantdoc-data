import os,urllib.request,urllib.parse,json,collections
k=os.environ['NCPMS_KEY']; hide=lambda s:str(s).replace(k,'***')
def g(**p):
    for i in range(5):
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request('http://ncpms.rda.go.kr/npmsAPI/service?'+urllib.parse.urlencode(dict(apiKey=k,serviceType='AA003',**p)),headers={'User-Agent':'plantdoc-data'}),timeout=40).read())['service']
        except Exception as e: print('T err',type(e).__name__,hide(getattr(e,'reason',e)))
    return {}
for d,s in((50,1),(50,2),(50,51),(10,1),(10,2),(10,11),(100,1)):
    r=g(serviceCode='SVC01',sickNameKor='병',displayCount=d,startPoint=s);l=r.get('list',[]);print('T page',d,s,'echo',r.get('displayCount'),r.get('startPoint'),'total',r.get('totalCount'),'n',len(l),[x.get('sickKey') for x in l[:2]],[x.get('sickKey') for x in l[-1:]])
for c in('논벼','고추','사과','콩','국화'):
    for sv,n,kk in(('SVC01','sickNameKor','sickKey'),('SVC03','insectKorName','insectKey')):
        r=g(serviceCode=sv,cropName=c,displayCount=50,startPoint=1);l=r.get('list',[]);print('T crop',c,sv,r.get('totalCount'),len(l),collections.Counter(x.get('cropName') for x in l).most_common(6),'noimg',sum('noImg' in str(x.get('thumbImg')) for x in l))
        if c in('고추',):
            d=g(serviceCode='SVC05' if sv=='SVC01' else 'SVC07',**{kk:l[3][kk]});print('T DETAIL',sv,hide(json.dumps(d,ensure_ascii=False))[:4500])
r=g(serviceCode='SVC01',cropName='',sickNameKor='',displayCount=50,startPoint=1);print('T empty',r.get('totalCount'),len(r.get('list',[])))
