import json,re,glob,sys
sys.path.insert(0,'/tmp'); import nutri
A=json.load(open('/tmp/fmt/all.json'))
pilot=json.load(open('/tmp/fmt/pilot_rev1.json'))['patches']
SEA=re.compile(r'(?i)shrimp|salmon|cod\b|fish|tilapia|halibut|crab|scallop|tuna|clam|seafood')
def mins(s):
    s=s.strip(); m=re.fullmatch(r'(?:(\d+)h)?(?:(\d+)m?)?',s)
    h=int(m.group(1) or 0); mm=int(m.group(2) or 0) if m.group(2) else 0
    return h*60+mm
def idxs(spec):
    out=[]
    for part in spec.split(','):
        part=part.strip()
        if '-' in part: a,b=part.split('-'); out+=range(int(a),int(b)+1)
        else: out.append(int(part))
    return out
def auto_ing(i):
    i=dict(i); it=i['item'].strip(); i['item']=it
    if i.get('qty') in (0,'0'):
        m=re.match(r'(?i)optional:?\s*(.*)',it)
        if m: i['item']=m.group(1); i['optional']=True
        it=i['item']
        m=re.match(r'(?i)^(salt\s*(?:&|and)\s*(?:black )?pepper)\s*(?:to taste|\(to taste\))?$',it)
        if m: i['item']='salt and pepper'; i['prepNote']='to taste'
        m=re.match(r'(?i)pinch(?: of)?\s+(.*)',it)
        if m: i['item']=m.group(1); i['prepNote']='pinch'
        if re.search(r'(?i)\bto taste$',i['item']): i['item']=re.sub(r'(?i)\s*to taste$','',i['item']); i['prepNote']='to taste'
    m=re.match(r'(.*?)\s*\+\s*(\d+ tbsp (?:cold )?water)$',i['item'])
    if m: i['item']=m.group(1); i['prepNote']='mixed with '+m.group(2)
    return i
blocks={}
for f in sorted(glob.glob('/tmp/fmt/dsl/*.txt')):
    cur=None
    for line in open(f):
        line=line.rstrip('\n')
        if not line.strip(): continue
        if line.startswith('@'):
            parts=line[1:].split(' eq=')
            head=parts[0].split(); cur={'id':head[0],'eq':parts[1] if len(parts)>1 else '', 'steps':[],'tips':[],'g':[],'x':[],'add':[]}
            for h in head[1:]:
                k,v=h.split('='); cur[k]=v
            assert cur['id'] not in blocks, cur['id']; blocks[cur['id']]=cur; continue
        m=re.match(r'^(tip|store|note|g|x|\+):\s?(.*)$',line)
        if m:
            k,v=m.groups()
            if k=='tip': cur['tips'].append(v)
            elif k=='store': cur['store']=v
            elif k=='note': cur['note']=v
            elif k=='g': cur['g'].append(v)
            elif k=='x': cur['x'].append(v)
            elif k=='+': cur['add'].append(v)
        else: cur['steps'].append(line)
missing=[k for k in A if k not in blocks]; extra=[k for k in blocks if k not in A]
print('missing',missing,'extra',extra)
def default_store(r):
    meal=r.get('meal','prep'); sea=SEA.search(r['name']+' '+' '.join(r.get('tags',[])))
    if meal=='dinner': return 'Best fresh. Leftovers keep 2 days in the fridge.' if sea else 'Best fresh. Leftovers keep 3 days in the fridge; reheat in a skillet or microwave.'
    if sea: return 'Fridge up to 3 days; eat these first. Reheat gently.'
    return 'Fridge up to 4 days. Microwave about 2 min with a splash of water.'
def auto_note(k,r):
    n=r.get('notes','') or ''
    adj=('Adjusted Dec 2026' in n) or bool(r.get('noteAppend'))
    n=re.sub(r'\s*Adjusted Dec 2026.*$','',n)
    sents=re.split(r'(?<=[.!])\s+',n.strip()) if n.strip() else []
    keep=[];changes=[]
    for s in sents:
        if s.startswith('Merged with'): keep.append(s)
        elif s.startswith('Changes from your original:'): changes.append(s.split(':',1)[1].strip().rstrip('.'))
        elif re.match(r'Scaled (up )?from (\d+) servings? in your original to 4',s): changes.append('4 servings instead of '+re.search(r'from (\d+)',s).group(1))
        elif not k.startswith('h') and s and not s.startswith('Claude starter'): keep.append(s)
    out=' '.join(keep)
    if changes: out+=(' ' if out else '')+'Changed from your original: '+'; '.join(changes)+'.'
    if adj: out+=(' ' if out else '')+'Adjusted for 50g protein and 8g fiber.'
    return out.strip()
P={}; recalc=[]
for k,b in blocks.items():
    r=A[k]; p={}
    p['steps']=b['steps']
    if b['tips']: p['tips']=b['tips']
    else: p['tips']=[]
    p['storage']=b.get('store') or default_store(r)
    if b['eq']: p['equipment']=b['eq']
    if 't' in b: p['minutes']=mins(b['t'])
    if 'p' in b: p['prepMinutes']=mins(b['p'])
    p['notes']=b['note'] if 'note' in b else auto_note(k,r)
    tags=list(r.get('tags',[]))
    nm=r['name'].lower()
    for kw,t in [('shrimp','shrimp'),('salmon','salmon'),('cod','fish'),('tilapia','fish'),('halibut','fish'),('fish','fish'),('scallop','seafood'),('crab','seafood'),('tuna','fish'),('clam','seafood')]:
        if re.search(r'\b'+kw+r'\b',nm) and t not in tags: tags.append(t)
    p['tags']=tags
    if k.startswith('h'):
        ing=[auto_ing(i) for i in r['ingredients']]
        for g in b['g']:
            name,spec=g.rsplit(' ',1)
            for ix in idxs(spec): ing[ix]['group']=name
        dels=set()
        for x in b['x']:
            ix,rest=x.split(' ',1); ix=int(ix)
            if rest.strip()=='DEL': dels.add(ix); continue
            f=rest.split('|')
            if f[0]!='-': ing[ix]['item']=f[0]
            if len(f)>1 and f[1]!='-': ing[ix]['prepNote']=f[1]
            if len(f)>2 and f[2]=='opt': ing[ix]['optional']=True
            if len(f)>4: ing[ix]['qty']=float(f[3]); ing[ix]['unit']=f[4]
        ing=[i for j,i in enumerate(ing) if j not in dels]
        if b['add']:
            before=nutri.macros({'ingredients':ing,'servingsPerBatch':4})[0]
            for a in b['add']:
                q,u,it,note,cat,grp=a.split('|')
                d={'qty':float(q),'unit':u,'item':it,'prepNote':note,'category':cat}
                if grp: d['group']=grp
                ing.append(d)
            after=nutri.macros({'ingredients':ing,'servingsPerBatch':4})[0]
            mp=dict(r.get('macrosPerServing',{}))
            for kk in ['calories','protein_g','carbs_g','fat_g','fiber_g']: mp[kk]=mp.get(kk,0)+after[kk]-before[kk]
            p['macrosPerServing']=mp; recalc.append((k,mp))
        # groups: order so grouped items stay together in first-appearance order
        if any(i.get('group') for i in ing):
            for i in ing:
                if not i.get('group'): i['group']='Other'
        p['ingredients']=ing
    P[k]=p
P.update(pilot)
# validation
bad=0
for k,p in P.items():
    for s in p['steps']:
        if not re.match(r'^[^:]{2,28}: \S',s): print('NOTITLE',k,s); bad+=1
    txt=json.dumps(p,ensure_ascii=False)
    if '—' in txt: print('EMDASH',k); bad+=1
    if re.search(r'\d+F\b',' '.join(p['steps'])): print('FDEG',k)
    if re.search(r'(?i)than (salmon|sweet|regular)',txt): print('CMP',k)
    if not re.search(r'(?i)^(serve|pack|finish|cool and pack|plate)',p['steps'][-1]): print('END',k,p['steps'][-1][:40])
print('bad',bad,'n',len(P),'recalc',recalc)
json.dump({'rev':2,'note':'Dec 2026 step reformat: short titled steps, optional detail, grouped ingredients, tips, storage.','patches':P},open('/home/claude/meal-prep/seed/format-2026-12.json','w'),ensure_ascii=False,indent=0)
