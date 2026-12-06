"""BookMind 选题预实验。Python 3.11 + NumPy，输入 Goodbooks-10k 原始四表。"""
from pathlib import Path
import argparse, csv, hashlib, json
from collections import Counter, defaultdict
import numpy as np
parser=argparse.ArgumentParser()
parser.add_argument('data',type=Path,help='包含 books.csv、ratings.csv、tags.csv、book_tags.csv 的目录')
root=parser.parse_args().data
def records(name):
    with (root/(name+'.csv')).open(encoding='utf-8-sig',newline='') as f:
        yield from csv.DictReader(f)
def emit(**kwargs):
    print(json.dumps(kwargs,ensure_ascii=False),flush=True)
for name in ['books','ratings','tags','book_tags']:
    emit(file=name,sha256=hashlib.sha256((root/(name+'.csv')).read_bytes()).hexdigest())
books=list(records('books'))
N=len(books)
gid={int(b['goodreads_book_id']):int(b['book_id'])-1 for b in books}
assert len(gid)==N and sorted(gid.values())==list(range(N))
authors=defaultdict(list)
for b in books:
    authors[b['authors'].split(',')[0].strip().lower()].append(int(b['book_id'])-1)
tags={int(t['tag_id']):t['tag_name'] for t in records('tags')}
genres='fantasy romance mystery adventure young-adult drama thriller horror classics crime history biography memoir poetry nonfiction dystopia science-fiction historical-fiction philosophy psychology children humor suspense paranormal contemporary religion science comics graphic-novels manga travel politics short-stories business self-help mythology war'.split()
aliases={'sci-fi':'science-fiction','scifi':'science-fiction','sf':'science-fiction','ya':'young-adult','non-fiction':'nonfiction'}
features=np.zeros((N,len(genres)),np.float32)
for row in records('book_tags'):
    name=tags[int(row['tag_id'])]
    name=aliases.get(name,name)
    if name in genres:
        features[gid[int(row['goodreads_book_id'])],genres.index(name)]+=max(0,int(row['count']))
features=np.log1p(features)
features/=np.maximum(np.linalg.norm(features,axis=1,keepdims=True),1e-8)
emit(books=N,tags=len(tags),genres=len(genres),covered=int((features.sum(1)>0).sum()),language=Counter(b['language_code'] for b in books))
u,i,r=np.loadtxt(root/'ratings.csv',delimiter=',',skiprows=1,dtype=np.int32,unpack=True)
u=u.copy();i=i.copy()-1;r=r.copy()
users=np.unique(u)
assert i.min()==0 and i.max()==N-1
pairs=u*N+i
dups=len(pairs)-len(np.unique(pairs))
emit(rows=len(r),users=len(users),duplicates=dups,histogram=np.bincount(r).tolist(),positives=int((r>=4).sum()))
assert dups==0
rng=np.random.default_rng(42)
order=rng.permutation(users)
tr,va,te=np.split(order,[int(len(order)*.8),int(len(order)*.9)])
positive=r>=4
is_tr=np.isin(u,tr)&positive
tu=u[is_tr];ti=i[is_tr]
def postings(keys,values,length):
    idx=np.argsort(keys,kind='stable')
    return np.split(values[idx],np.cumsum(np.bincount(keys,minlength=length))[:-1])
by_user=postings(tu,ti,int(users.max()+1))
by_item=postings(ti,tu,N)
pop=np.bincount(ti,minlength=N).astype('f')
valrows=np.isin(u,va)&positive
valbooks=postings(u[valrows],i[valrows],int(users.max()+1))
pool=[int(v) for v in va if len(valbooks[v])>=15]
sample=rng.choice(pool,size=500,replace=False)
emit(users=[len(tr),len(va),len(te)],trainpos=len(tu),train_books=int((pop>0).sum()),eligible_val=len(pool),sample=len(sample))
aid=['']*N
for a,ids in authors.items():
    for j in ids:aid[j]=a
# 只缓存验证用户用到的种子书。协同路采用二值余弦，并用共同读者数收缩。
cache={}
def scores(j):
    if j not in cache:
        readers=by_item[j]
        sim=np.zeros(N,dtype='f')
        if len(readers):
            co=np.bincount(np.concatenate([by_user[v] for v in readers]),minlength=N).astype('f')
            sim=co/np.sqrt(np.maximum(1,pop[j]*pop))*co/(co+10)
        sim[j]=0
        cnt=.75*np.einsum('ij,j->i',features,features[j])
        cnt[authors[aid[j]]]+=.25
        cnt[j]=0
        cache[j]=(sim,cnt)
    return cache[j]
discount=1/np.log2(np.arange(2,12))
agg=defaultdict(list)
exposed=defaultdict(set)
slices=defaultdict(list)
head=set(np.argsort(-pop,kind='stable')[:N//5].tolist())
cuts=np.quantile(pop,[.5,.8])
emit(support_p50_p80=cuts.tolist())
def measure(k,key,s,seen,rel,nrel):
    s=s.copy();s[seen]=-np.inf
    ids=np.argsort(-s,kind='stable')[:10]
    hit=rel[ids]
    exposed[k,key].update(ids.tolist())
    ndcg=float(hit@discount/discount[:min(nrel,10)].sum())
    agg[k,key].append([float(hit.sum()/nrel),ndcg,float(sum(j not in head for j in ids)/10)])
    if k==1:
        slices['head' if int(seen[0]) in head else 'tail',key].append(ndcg)
def norm(x,seen):
    x[seen]=0
    return x/max(1e-8,x.max())
for v in sample:
    items=rng.permutation(valbooks[v])
    rel=np.zeros(N,dtype=bool);rel[items[10:]]=True
    for k in [1,3,10]:
        seed=items[:k]
        cf,ct=np.sum([scores(b) for b in seed],axis=0)
        cf,ct=norm(cf,seed),norm(ct,seed)
        measure(k,'Pop',pop,seed,rel,len(items)-10)
        for key,w in [('Content',0),('CF',1),('Fixed50',.5),('Fixed75',.75),('Count',k/(k+3))]:
            measure(k,key,w*cf+(1-w)*ct,seed,rel,len(items)-10)
for (k,key),a in agg.items():
    emit(k=k,model=key,recall=round(float(np.mean(a,0)[0]),6),ndcg=round(float(np.mean(a,0)[1]),6),coverage=len(exposed[k,key])/N,tail_share=round(float(np.mean(a,0)[2]),6))
for (seg,key),a in slices.items():
    emit(first_book=seg,model=key,users=len(a),ndcg=round(float(np.mean(a)),6))
