import json, re, sys, copy
sys.path.insert(0,'/tmp')
import load
from adjust import adjust, step_replacements, bulk_up, ing_changes, nice, num
from nutri import macros

F=json.load(open('/tmp/final.json'))
house={r['id']:r for r in F['recipes']}
CARRY={'h004':{'Jimmy':'up','Lindsay':'up'},'h050':{'Jimmy':'up','Lindsay':'up'},'h100':{'Jimmy':'up','Lindsay':'up'}}
for k,v in CARRY.items(): house[k]['ratings']=dict(v)
# serving fixes for doc recipes written for 1 or 2
SERVFIX={'h009':2,'h010':2,'h011':2,'h098':1,'h124':1}
for k,s in SERVFIX.items():
    r=house[k]; f=4/s
    for i in r['ingredients']:
        if num(i): i['qty']=nice(num(i)*f, i['unit'])
    r['steps']=[re.sub(r'(?i)between two (bowls|plates)|between 2 (bowls|plates)','among 4 portions',x) for x in r['steps']]
    r['notes']=(r.get('notes','')+' Scaled up from '+str(s)+' serving'+('s' if s>1 else '')+' in your original to 4.').strip()

# library: everything from load_all that isn't household
lib=[r for r in load.load_all() if not r['id'].startswith('h')]
allr=list(lib)+[r for r in house.values() if r['meal']!='breakfast']
PATCH={}; report=[]
for r in allr:
    before,_=macros(r)
    c=adjust(r)
    after=c.mac()
    steps=r.get('steps') or []
    rep=step_replacements(c, steps + (r.get('stepsShort') or []))
    bu=bulk_up(c, after)
    chg=[]
    for k,oq,nq in ing_changes(c):
        i=c.ings[k]; nm=re.sub(r'(?i)boneless,? ?|skinless,? ?','',i['item']).split(',')[0].strip(); chg.append(f"{nm} {('%g'%oq)} to {('%g'%nq)} {i['unit']}")
    for k in range(len(r.get('ingredients') or []), len(c.ings)):
        i=c.ings[k]; chg.append(f"added {('%g'%num(i))} {i['unit']} {i['item'].split(',')[0]}")
    for x in c.changes:
        if not x.startswith('added '): chg.append(x)
    note=('Adjusted Dec 2026 to hit 50g protein, 8g fiber and 500 to 700 calories per portion'+(': '+'; '.join(dict.fromkeys(chg))+'.' if chg else '.'))
    mac=dict(after); mac['estimated']=True
    PATCH[r['id']]={'ingredients':c.ings,'macrosPerServing':mac,'stepReplace':rep,'stepAppend':list(dict.fromkeys(c.added_steps)),'noteAppend':note,'bulkUp':bu}
    report.append((r['id'],r['name'][:42],before['calories'],before['protein_g'],before['fiber_g'],after['calories'],after['protein_g'],after['fiber_g'],len(chg)))
json.dump(PATCH,open('/tmp/patch.json','w'),ensure_ascii=False)
json.dump(house,open('/tmp/house_v2_base.json','w'),ensure_ascii=False)
bad=[x for x in report if not (x[6]>=50 and x[7]>=8 and 500<=x[5]<=700)]
print('total',len(report),'failing',len(bad))
for b in bad: print(b)
import statistics
print('cal median',statistics.median(x[5] for x in report),'P median',statistics.median(x[6] for x in report),'F median',statistics.median(x[7] for x in report))

# ---------- finalize: manual overrides, qty-change specs, seed + patch files ----------
import re as _re
from adjust import q_variants, fmtq, UNIT_NAMES
MAN=json.load(open('/tmp/manual.json'))
MAN['sp012']['ingredients'][4]['qty']=1.25
MAN['sp012']['mac']=macros({'ingredients':MAN['sp012']['ingredients'],'servingsPerBatch':2})[0]
MANSTEPS={'sp011':["Heat the oven to 425F. Pat the pork tenderloin dry and rub it with the smoked paprika, salt and pepper. Roast 20 to 25 minutes, until it reaches 145F, brushing it with half the BBQ sauce for the last 5 minutes. Rest 5 minutes, then slice.",
 "While the pork roasts, boil the chickpea elbows 7 to 8 minutes, drain, and return them to the pot over low heat with the milk and cheddar. Stir until creamy.",
 "Steam the green beans 5 to 6 minutes.","Serve the sliced pork with the rest of the BBQ sauce, the mac and cheese and the green beans."],
 'sp012':["Heat the oven to 350F. Split the rolls, layer in the ham and Swiss, and brush the tops with the Dijon.","Cover with foil and bake 15 minutes.",
 "Meanwhile, blend the white beans with a ladle of the soup until smooth, then heat it with the rest of the soup.","Steam the green beans 5 to 6 minutes and serve alongside."]}
MANNOTE={'sp011':'Adjusted Dec 2026 to hit 50g protein, 8g fiber and 500 to 700 calories per portion: ribs could not fit those numbers, so this is now BBQ pork tenderloin, with chickpea-pasta mac and cheese and green beans.',
 'sp012':'Adjusted Dec 2026 to hit 50g protein, 8g fiber and 500 to 700 calories per portion: fewer rolls and less cheese, no butter, white beans blended into the soup, and green beans on the side.'}
SPEC={}
from adjust import Ctx
for r in allr:
    c=adjust(r)
    qc=[]
    for k,oq,nq in ing_changes(c):
        i=c.ings[k]; u=(i['unit'] or '').lower(); u={'lbs':'lb','cups':'cup','cloves':'clove','cans':'can'}.get(u,u)
        words=[w for w in _re.sub(r'[^a-z ]',' ',c.orig_item.get(k,i['item']).lower()).split() if len(w)>3 and w not in ('fresh','large','medium','small','boneless','skinless','lean','like','banza','chickpea','extra')][:3]
        if words and u in UNIT_NAMES: qc.append({'words':words,'unit':u,'old':oq,'new':nq})
    SPEC[r['id']]=qc
for k in ('sp011','sp012'):
    PATCH[k]={'ingredients':MAN[k]['ingredients'],'macrosPerServing':dict(MAN[k]['mac'],estimated=True),'stepsAll':MANSTEPS[k],'noteAppend':MANNOTE[k],'stepAppend':[],
              'bulkUp':'Bigger portion for Jimmy: '+('cook an extra 2 oz of chickpea elbows for his mac and cheese (about +190 cal, +11g protein); or roast an extra 4 oz of pork tenderloin (about +140 cal, +24g protein).' if k=='sp011' else 'add a third slider and an extra slice of Swiss (about +160 cal); or a second bowl of the soup (about +110 cal, +6g protein).')}
    if k=='sp011': PATCH[k]['name']=MAN[k]['name']
    SPEC[k]=[]
for k,p in PATCH.items():
    p['qtyChanges']=SPEC.get(k,[]); p.pop('stepReplace',None)
UN={'lb':r'(?:lb|lbs|pounds?)','cup':r'(?:cups?)','oz':r'(?:oz|ounces?)','tbsp':r'(?:tbsp|tablespoons?)','tsp':r'(?:tsp|teaspoons?)','can':r'(?:cans?)','whole':r'','clove':r'(?:cloves?)','jar':r'(?:jars?)','bunch':r'(?:bunch(?:es)?)'}
def apply_qty(steps, qcs):
    out=[]
    for s in steps:
        for q in qcs:
            un=UN.get(q['unit'],None)
            if un is None: continue
            for v in q_variants(q['old']):
                pat=r'(?<![\d/.])'+_re.escape(v)+(r'(\s*'+un+r')' if un else r'(\s+)')+r'(?=[^.;]{0,40}\b(?:'+'|'.join(map(_re.escape,q['words']))+r'))'
                s2=_re.sub(pat, lambda m: fmtq(q['new'],q['unit'])+m.group(1), s)
                if s2!=s: s=s2; break
        out.append(s)
    return out
def apply_patch(r,p):
    r=copy.deepcopy(r)
    r['ingredients']=p['ingredients']; r['macrosPerServing']=p['macrosPerServing']
    if p.get('name'): r['name']=p['name']
    if p.get('stepsAll'): r['steps']=p['stepsAll']
    else: r['steps']=apply_qty(r.get('steps') or [],p['qtyChanges'])+p['stepAppend']
    if r.get('stepsShort'): r['stepsShort']=apply_qty(r['stepsShort'],p['qtyChanges'])
    r['notes']=((r.get('notes') or '')+' '+p['noteAppend']).strip()
    if p.get('bulkUp'): r['bulkUp']=p['bulkUp']
    r['macroRev']=1
    return r
# household seed v2
H=json.load(open('/tmp/house_v2_base.json'))
seed=[]
for k,r in H.items():
    seed.append(apply_patch(r,PATCH[k]) if k in PATCH else dict(r, macroRev=1))
json.dump({'recipes':seed},open('/home/claude/meal-prep/seed/household-2026-12.json','w'),ensure_ascii=False,indent=1)
lib_patch={k:p for k,p in PATCH.items() if not k.startswith('h')}
json.dump({'rev':1,'patches':lib_patch|{k:p for k,p in PATCH.items() if k.startswith('h')}},open('/home/claude/meal-prep/seed/macro-fix-2026-12.json','w'),ensure_ascii=False)
# final verification on the applied versions
fails=[]
for r in seed+[apply_patch(r,PATCH[r['id']]) for r in lib]:
    if r.get('meal')=='breakfast': continue
    m=macros(r)[0]
    if not (m['protein_g']>=50 and m['fiber_g']>=8 and 500<=m['calories']<=700): fails.append((r['id'],m))
print('FINAL FAILS',fails)
print('bulkUp coverage', sum(1 for p in PATCH.values() if p.get('bulkUp')), 'of', len(PATCH))
