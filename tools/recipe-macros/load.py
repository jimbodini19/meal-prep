import json
def load_all():
    inline=json.load(open('/tmp/inline.json'))
    lib=json.load(open('/home/claude/meal-prep/seed/recipes-2026-11.json'))['recipes']
    house=json.load(open('/home/claude/meal-prep/seed/household-2026-12.json'))['recipes']
    extra=[json.load(open('/tmp/g179.json')), json.load(open('/tmp/honey.json'))]
    rf={'id':'ss019rf','meal':'dinner','servingsPerBatch':2,'name':'Maple Dijon Rockfish with Red Potatoes','ingredients':[
     {"qty":1,"unit":"lb","item":"rockfish fillets","category":"meat-seafood","prepNote":""},{"qty":2,"unit":"tbsp","item":"maple syrup","category":"condiments-spices","prepNote":""},
     {"qty":1,"unit":"tbsp","item":"smooth Dijon mustard","category":"condiments-spices","prepNote":""},{"qty":1.5,"unit":"lb","item":"red potatoes","category":"produce","prepNote":"unpeeled, cubed"},
     {"qty":12,"unit":"oz","item":"green beans","category":"produce","prepNote":""},{"qty":1,"unit":"tbsp","item":"olive oil","category":"condiments-spices","prepNote":"for roasting the potatoes"}],'steps':[]}
    extra.append(rf)
    retired=set('r101 r102 r103 r109 r110 r111 r114 r116 r121 r002 r112 r105 r118 r113 r115 d202 sc003 sc009 sc010 sc013 sc016 sc017 sc021 sc023 sc028 sb007 sb022 sb031 sp009 ss004 ss013'.split())
    allr={}
    for r in inline+lib+house+extra:
        if r['id'] in retired or r['id']=='sc003bs' and r is not extra[1]: continue
        allr[r['id']]=r
    allr['sc003bs']=extra[1]
    return [r for r in allr.values() if r.get('meal')!='breakfast']
