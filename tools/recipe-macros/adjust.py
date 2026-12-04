import json, re, copy, sys
sys.path.insert(0, '/tmp')
from nutri import match, grams, macros

P_MIN, P_AIM = 50, 53
F_MIN, F_AIM = 8, 9
C_MIN, C_MAX, C_AIM_HI = 500, 700, 640

FAT_RX = re.compile(r'(?i)\b(olive oil|oil|butter|heavy cream|cream\b|sour cream|cheese|cheddar|mozzarella|parmesan|feta|jack|provolone|swiss|mayo|aioli|dressing|ranch|caesar|pesto|alfredo|coconut milk|bacon|tahini|avocado|guacamole|cream cheese|ricotta|tartar|remoulade|mayonnaise|puff pastry)')
CARB_RX = re.compile(r'(?i)\b(rice|pasta|spaghetti|penne|ziti|rotini|linguine|fettuccine|angel hair|macaroni|pappardelle|ditalini|orzo|noodles|lo mein|udon|ramen|gnocchi|potato|potatoes|tortilla|tortillas|bread|buns?|rolls?|naan|pita|flatbread|wraps?|barley|couscous|spaetzle|pierogi|biscuit|puff pastry|hash browns?|sweet potato)')
FIBER_STARCH = re.compile(r'(?i)\b(beans?|lentils|chickpeas|split peas|edamame|black soybeans)\b')
VEG_RX = re.compile(r'(?i)\b(broccoli|brussels|green beans|snap peas|peas\b|spinach|kale|cabbage|slaw|carrots?|zucchini|cauliflower|asparagus|bell peppers?|mushrooms|bok choy|squash)')
PASTA_SWAP_RX = re.compile(r'(?i)\b(spaghetti|penne|ziti|rotini|linguine|fettuccine|angel hair|elbow macaroni|macaroni|pappardelle|rigatoni|pasta|protein pasta|high-protein pasta|whole wheat spaghetti|whole-wheat penne)\b')
NO_SWAP_RX = re.compile(r'(?i)chickpea|banza|lentil pasta|lasagna|egg noodles|lo mein|udon|ramen|gnocchi|orzo|ditalini|acini|rice noodles|spaetzle|cooked high-protein')
LEAN_SWAP = [(r'(?i)80/20 ground beef|85/15 ground beef|90/10 ground beef', '93/7 lean ground beef'),
             (r'(?i)\bground pork\b', 'lean ground pork (or 93/7 ground beef)'),
             (r'(?i)mild italian sausage|italian sausage', 'mild chicken Italian sausage'),
             (r'(?i)thick-cut bacon|^bacon$', 'center-cut bacon'),
             (r'(?i)bratwurst|kielbasa|smoked sausage', 'fully cooked chicken sausage'),
             (r'(?i)ribeye( steaks?)?|ny strip steaks?|strip steaks?', 'top sirloin steak'),
             (r'(?i)precooked pulled pork|pulled pork', 'pork tenderloin (slow-cooked and shredded)'),
             (r'(?i)coleslaw dressing', 'light coleslaw dressing (or Greek yogurt slaw dressing)'),
             (r'(?i)precooked carnitas or pork shoulder|pork shoulder', 'pork tenderloin (cooked low and slow, then shredded)'),
             (r'(?i)heavy cream', 'half-and-half'),
             (r'(?i)^(skinless )?salmon (fillets?|filets?)|^salmon$|^salmon fillet', 'wild salmon fillets (sockeye or coho)'),
             (r'(?i)^corned beef brisket', 'corned beef brisket (flat cut, fat trimmed)'),
             (r'(?i)^sour cream$', 'nonfat Greek yogurt'),
             (r'(?i)\bmayonnaise\b|^mayo$', 'light mayonnaise'),
             (r'(?i)^(small |large |extra-large )?flour tortillas?', 'Mission Carb Balance tortillas (same size)'),
             (r'(?i)^(brioche buns?|hamburger buns?)', 'whole wheat buns'),
             (r'(?i)^(hoagie rolls?|sub rolls?|hawaiian rolls?|slider buns?|french rolls?)', lambda m: 'whole wheat ' + m.group(1)),
             (r'(?i)^naan flatbreads?|^naan$', 'whole wheat lavash flatbread'),
             (r'(?i)^93/7 lean ground beef$|^(93% )?lean ground beef$|^93% lean ground beef$', '96/4 extra-lean ground beef'),
             (r'(?i)^(sourdough bread|white bread|bread)$', 'whole wheat bread')]
SWEET_RX = re.compile(r'(?i)\b(honey|maple|brown sugar|sugar|bbq sauce|teriyaki|hoisin|sweet and sour|ketchup|balsamic glaze|pineapple)\b')
PROTEIN_RX = re.compile(r'(?i)ribs\b|pancetta|bacon|brat|kielbasa|meatballs?|chicken|beef|steak|sirloin|flank|ribeye|pork|shrimp|salmon|cod|rockfish|tilapia|halibut|tuna|crab|scallop|sausage|ham\b|turkey|egg whites|carnitas|brisket|stew meat|chuck|tenderloin|fillet')

UNIT_NAMES = {'lb': r'(?:lb|lbs|pounds?)', 'cup': r'(?:cups?)', 'oz': r'(?:oz|ounces?)', 'tbsp': r'(?:tbsp|tablespoons?)', 'tsp': r'(?:tsp|teaspoons?)',
              'can': r'(?:cans?)', 'whole': r'', 'clove': r'(?:cloves?)', 'jar': r'(?:jars?)', 'bunch': r'(?:bunch(?:es)?)'}
FR = {0.25: '1/4', 0.5: '1/2', 0.75: '3/4', 1 / 3: '1/3', 2 / 3: '2/3', 0.125: '1/8'}
UFR = {0.25: '¼', 0.5: '½', 0.75: '¾', 1 / 3: '⅓', 2 / 3: '⅔', 0.125: '⅛'}


def q_variants(q):
    out = set()
    if q == int(q):
        out.add(str(int(q)))
    else:
        out.add(('%g' % q))
    w = int(q); f = round(q - w, 3)
    for k, v in FR.items():
        if abs(f - k) < 0.01:
            out.add((f'{w} {v}' if w else v)); out.add((f'{w}{UFR[k]}' if w else UFR[k])); out.add((f'{w} {UFR[k]}' if w else UFR[k]))
    return sorted(out, key=len, reverse=True)


def fmtq(q, unit):
    if q == int(q):
        return str(int(q))
    w = int(q); f = round(q - w, 3)
    for k, v in FR.items():
        if abs(f - k) < 0.02:
            return f'{w} {v}' if w else v
    return '%g' % round(q, 2)


def nice(q, unit):
    u = (unit or '').lower()
    if u in ('lb',): return max(0.25, round(q * 4) / 4)
    if u in ('cup', 'cups'): return max(0.25, round(q * 4) / 4)
    if u in ('sheet',): return max(0.25, round(q * 4) / 4)
    if u in ('can', 'cans', 'jar', 'whole', '', 'large', 'medium', 'small', 'package', 'bunch', 'head', 'pint', 'bag', 'slice', 'stalk', 'stalks'):
        return max(0.5, round(q * 2) / 2)
    if u == 'oz': return max(1, round(q))
    if u in ('tbsp',): return max(0.5, round(q * 2) / 2)
    if u in ('tsp',): return max(0.25, round(q * 4) / 4)
    if u in ('clove', 'cloves'): return max(1, round(q))
    return round(q * 4) / 4


def is_optional(i):
    return bool(re.search(r'(?i)^optional|optional\b', i['item'])) or str(i.get('prepNote', '')).lower().startswith('optional')


def num(i):
    try: return float(i.get('qty') or 0)
    except Exception: return 0.0


class Ctx:
    def __init__(self, r):
        self.r = r
        self.ings = copy.deepcopy(r.get('ingredients') or [])
        self.S = r.get('servingsPerBatch') or (2 if r.get('meal') == 'dinner' else 4)
        self.changes = []
        self.step_repl = []   # (ingredient index, old qty) recorded to rewrite step text later
        self.added_steps = []
        self.orig_q = {k: num(i) for k, i in enumerate(self.ings)}
        self.orig_item = {k: i['item'] for k, i in enumerate(self.ings)}

    def mac(self):
        return macros({'ingredients': self.ings, 'servingsPerBatch': self.S})[0]

    def contrib(self, k):
        i = self.ings[k]; m = match(i['item'])
        if not m or not num(i) or is_optional(i): return None
        g = grams(num(i), i['unit'], i['item'], m, i.get('prepNote', ''))
        return m, g

    def scale(self, k, f):
        i = self.ings[k]
        q = num(i) * f
        if (i['unit'] or '').lower() in ('cup', 'cups') and q < 0.24:
            i['unit'] = 'tbsp'; i['qty'] = max(1, round(q * 16 * 2) / 2)
            self.orig_q[k] = self.orig_q.get(k, 0) * 16
            return
        i['qty'] = nice(q, i['unit'])

    def find(self, rx, exclude_opt=True):
        return [k for k, i in enumerate(self.ings) if rx.search(i['item']) and num(i) and (not exclude_opt or not is_optional(i)) and match(i['item'])]


def main_protein(c):
    best, bp = None, 0
    for k, i in enumerate(c.ings):
        if not PROTEIN_RX.search(i['item']) or is_optional(i) or not num(i): continue
        if re.search(r'(?i)broth|stock|sauce|bouillon|seasoning', i['item']): continue
        x = c.contrib(k)
        if not x: continue
        m, g = x
        p = m[1] * g / 100
        if p > bp: best, bp = k, p
    return best


def add_ing(c, qty, unit, item, note, cat):
    for k, i in enumerate(c.ings):
        if i['item'] == item and (i['unit'] or '') == unit:
            i['qty'] = nice(num(i) + qty, unit); return k
    c.ings.append({'qty': qty, 'unit': unit, 'item': item, 'prepNote': note, 'category': cat})
    c.orig_q[len(c.ings) - 1] = 0
    c.orig_item[len(c.ings) - 1] = item
    return len(c.ings) - 1


def fix_protein(c):
    m = c.mac()
    if m['protein_g'] >= P_MIN: return
    k = main_protein(c)
    need = (P_AIM - m['protein_g']) * c.S  # grams protein total
    if k is None:
        kk = add_ing(c, nice(need / 0.103 / 245, 'cup'), 'cup', 'nonfat Greek yogurt', 'stir in or serve on top', 'dairy-eggs')
        c.added_steps.append('Protein boost: stir the Greek yogurt in off the heat at the end, or spoon it on top of each portion.')
        return
    mm, g = c.contrib(k)
    per_g = mm[1] / 100
    add_g = need / per_g
    f = min(2.0, (g + add_g) / g)
    if mm[0] / max(mm[1], 0.1) < 9: c.scale(k, f)
    m = c.mac()
    if m['protein_g'] < P_MIN:
        need = (P_AIM - m['protein_g']) * c.S
        it = c.ings[k]['item'].lower()
        if re.search(r'egg', ' '.join(i['item'].lower() for i in c.ings)) and re.search(r'breakfast|egg|carbonara|frittata', c.r.get('name', '').lower()):
            add_ing(c, nice(need / 11 * 100 / 243, 'cup'), 'cup', 'liquid egg whites', 'cooked with the eggs', 'dairy-eggs')
            c.added_steps.append('Protein boost: scramble or cook the egg whites along with the eggs.')
        else:
            if re.search(r'shrimp|salmon|fish|cod|tuna|crab', it): lean, per = 'peeled shrimp', 20
            elif re.search(r'pork|ham|bacon|pancetta|brat|rib', it): lean, per = 'pork tenderloin', 21
            elif re.search(r'beef|steak|brisket|corned|chuck', it): lean, per = 'sirloin steak', 21.5
            else: lean, per = 'chicken breast', 22.5
            add_ing(c, nice(need / per * 100 / 453.6, 'lb'), 'lb', lean, 'extra lean protein, cooked alongside', 'meat-seafood')
            c.changes.append(f'added {lean} for protein')
            c.added_steps.append(f'Protein boost: season and cook the {lean} (bite-size pieces) alongside the main protein until cooked through, then combine.')


def veg_fiber(c, deficit):
    veg = c.find(VEG_RX)
    best = None
    for k in veg:
        mm, g = c.contrib(k)
        cur = c.orig_q.get(k, 0)
        if cur and num(c.ings[k]) >= cur * 2: continue
        if mm[4] >= 2.0 and (best is None or mm[4] * g > best[1]): best = (k, mm[4] * g)
    if best:
        k = best[0]; mm, g = c.contrib(k)
        cur = c.orig_q.get(k, 0) or num(c.ings[k])
        f = min(2.0 * cur / num(c.ings[k]), (g + deficit / (mm[4] / 100)) / g)
        if f > 1.05:
            c.scale(k, f); return True
    name = c.r.get('name', '').lower()
    if any('(extra, for fiber)' in i.get('prepNote', '') for i in c.ings):
        return False
    if re.search(r'teriyaki|soy|honey garlic|ginger|sesame|fried rice|lo mein|korean|mongolian|ramen|pad thai|banh mi|poke|sweet and sour|stir-fry|asian|hawaiian|bulgogi|udon|katsu|curry|masala|tikka', name):
        veg, rate, cupg, how = 'broccoli florets', 2.6, 91, 'steam them for 4 to 5 minutes or roast at 425F for about 15 minutes'
    elif re.search(r'soup|stew|chili|chowder|pot pie|minestrone|fagioli', name):
        veg, rate, cupg, how = 'frozen peas', 5.1, 145, 'stir them into the pot for the last 3 minutes'
    elif re.search(r'pasta|spaghetti|ziti|penne|alfredo|carbonara|parmesan|tuscan|italian|marinara|lasagna|gnocchi|ragu|bolognese|piccata|marsala', name):
        veg, rate, cupg, how = 'green beans', 2.7, 100, 'steam or saute them for 5 to 6 minutes and serve alongside'
    else:
        veg, rate, cupg, how = 'green beans', 2.7, 100, 'roast them at 425F for 15 minutes or steam for 5 to 6 minutes and serve alongside'
    cups = nice(deficit / rate * 100 / cupg, 'cup')
    add_ing(c, min(cups, c.S * 1.0), 'cup', veg, 'extra, for fiber', 'frozen' if 'frozen' in veg else 'produce')
    c.added_steps.append(f'Fiber boost: for the extra {veg}, {how}.')
    return True
    return False


def fix_fiber(c, budget_cal):
    for _ in range(4):
        m = c.mac()
        if m['fiber_g'] >= F_MIN + 0.5: return
        deficit = (F_AIM - m['fiber_g']) * c.S
        # a. legumes already in the dish (skip when calories are already high)
        leg = [k for k in c.find(FIBER_STARCH) if not re.search(r'(?i)green beans|sprouts', c.ings[k]['item'])] if c.mac()['calories'] < 600 else []
        done = False
        for k in leg:
            mm, g = c.contrib(k)
            cur = c.orig_q.get(k, 0) or num(c.ings[k])
            if num(c.ings[k]) >= cur * 2 - 1e-6 and cur: continue
            add_g = deficit / (mm[4] / 100)
            f = min(2.0 * cur / num(c.ings[k]) if cur else 2.0, (g + add_g) / g)
            if f > 1.01:
                c.scale(k, f); done = True; break
        if done: continue
        # b. swap regular pasta to chickpea pasta
        pas = [k for k in c.find(PASTA_SWAP_RX) if not NO_SWAP_RX.search(c.ings[k]['item'])]
        if pas:
            k = pas[0]
            old = c.ings[k]['item']
            c.ings[k]['item'] = 'chickpea pasta (like Banza), ' + re.sub(r'(?i)whole[- ]wheat |high-protein |protein |dry ', '', old)
            c.changes.append(f'swapped the {old} for chickpea pasta')
            c.added_steps.append('Chickpea pasta cooks faster than regular pasta: boil it about 7 to 9 minutes (check the box) and drain it as soon as it is tender so it does not get mushy.')
            continue
        # c. white rice: swap part for red lentils cooked with it
        rice = [k for k in c.find(re.compile(r'(?i)\brice\b')) if not re.search(r'(?i)cooked|brown|noodle|vinegar|pilaf|cauliflower', c.ings[k]['item'])]
        if rice and not any('red lentils' in i['item'] for i in c.ings):
            k = rice[0]; mm, g = c.contrib(k)
            x = min(g * 0.5, deficit / 0.094)
            if x > 20:
                cups = x / 192
                c.ings[k]['qty'] = nice((g - x) / 185 if c.ings[k]['unit'] in ('cup', 'cups') else num(c.ings[k]) * (g - x) / g, c.ings[k]['unit'])
                add_ing(c, nice(cups, 'cup'), 'cup', 'red lentils (dry)', 'rinsed; cooked together with the rice', 'canned-dry')
                c.changes.append('swapped some of the rice for red lentils cooked right in with it')
                c.added_steps.append('Fiber boost: rinse the red lentils and cook them in the same pot as the rice, adding 2 extra cups of water (or broth) for each cup of lentils. They melt into the rice.')
                continue
        # d. cooked rice: add cooked lentils
        crice = c.find(re.compile(r'(?i)cooked .*rice|cooked rice'))
        if crice and not any('lentils' in i['item'] for i in c.ings):
            add_ing(c, nice(deficit / 7.9 * 100 / 198, 'cup'), 'cup', 'cooked brown or green lentils', 'store-bought precooked is fine; mix into the rice', 'canned-dry')
            c.changes.append('mixed cooked lentils into the rice')
            c.added_steps.append('Fiber boost: warm the cooked lentils and fold them into the rice before dividing.')
            continue
        if veg_fiber(c, deficit): continue
        # e. grow an existing vegetable
        veg = c.find(VEG_RX)
        best = None
        for k in veg:
            mm, g = c.contrib(k)
            cur = c.orig_q.get(k, 0)
            if cur and num(c.ings[k]) >= cur * 2: continue
            if mm[4] >= 2.0 and (best is None or mm[4] * g > best[1]): best = (k, mm[4] * g)
        if best and deficit < 14:
            k = best[0]; mm, g = c.contrib(k)
            add_g = deficit / (mm[4] / 100)
            cur = c.orig_q.get(k, 0) or num(c.ings[k])
            f = min(2.0 * cur / num(c.ings[k]), (g + add_g) / g)
            if f > 1.05:
                c.scale(k, f); continue
        # f. add a can of beans (or more)
        cans = max(0.5, round(deficit / 15 * 2) / 2)
        cans = min(cans, 2)
        kind = 'chickpeas' if re.search(r'(?i)greek|mediterranean|curry|tikka|masala|shawarma|hummus|lemon|kofta|gyro|moroccan', c.r.get('name', '')) else \
               'black beans' if re.search(r'(?i)taco|burrito|fajita|enchilada|tex-mex|salsa|chili|carnitas|mexican|quesadilla|southwest', c.r.get('name', '')) else 'white beans (cannellini)'
        add_ing(c, cans, 'can', kind, '15 oz, drained and rinsed', 'canned-dry')
        c.changes.append(f'added {fmtq(cans, "can")} can{"s" if cans > 1 else ""} of {kind.split(" (")[0]}')
        c.added_steps.append(f'Fiber boost: drain and rinse the {kind.split(" (")[0]} and stir them in for the last few minutes so they heat through, or warm them and spoon them alongside each portion.')


def trim_fat(c, target_hi):
    for k in c.find(FAT_RX):
        m = c.mac()
        if m['calories'] <= target_hi: return
        i = c.ings[k]
        if PROTEIN_RX.search(i['item']) and not re.search(r'(?i)bacon|cheese|parmesan', i['item']): continue
        cur = c.orig_q.get(k, num(i))
        floor = 0.35 if re.search(r'(?i)puff pastry', i['item']) else 0.4
        if num(i) <= cur * floor + 1e-9: continue
        c.scale(k, floor * cur / num(i))


def trim_carbs(c, target_hi, floor=0.55):
    for k in c.find(CARB_RX):
        if re.search(r'(?i)vinegar|cornstarch|breadcrumbs|panko|^flour|all-purpose flour|bean|lentil|puff pastry', c.ings[k]['item']): continue
        if re.search(r'(?i)tortilla|\bbuns?\b|\brolls?\b|bread|naan|pita|wrap|flatbread|hoagie', c.ings[k]['item']) and (c.ings[k]['unit'] or '').lower() in ('whole', '', 'slice', 'large', 'small'):
            q = num(c.ings[k]); fl = max(c.S, c.orig_q.get(k, q) * 0.5)
            if c.mac()['calories'] > target_hi and q - 1 >= fl: c.ings[k]['qty'] = q - 1
            continue
        m = c.mac()
        if m['calories'] <= target_hi: return
        cur = c.orig_q.get(k, num(c.ings[k]))
        mm, g = c.contrib(k)
        over = (m['calories'] - target_hi + 15) * c.S
        f = max(floor * cur / num(c.ings[k]), (mm[0] * g / 100 - over) / (mm[0] * g / 100))
        if f < 0.97: c.scale(k, f)


def trim_sweet(c, target_hi):
    for k in c.find(SWEET_RX):
        if c.mac()['calories'] <= target_hi: return
        cur = c.orig_q.get(k, num(c.ings[k]))
        if num(c.ings[k]) > cur * 0.6: c.scale(k, 0.6 * cur / num(c.ings[k]))


def lean_supplement(c):
    k = main_protein(c)
    if k is None: return
    i = c.ings[k]; x = c.contrib(k)
    if not x: return
    mm, g = x
    if mm[1] == 0 or mm[0] / mm[1] < 8.5 or getattr(c, 'supp', 0) >= 1: return
    c.supp = getattr(c, 'supp', 0) + 1
    lost_p = mm[1] * g * 0.4 / 100
    c.scale(k, 0.6)
    it = i['item'].lower()
    if re.search(r'shrimp|salmon|fish|cod|tuna|crab|scallop', it): lean, per, unit = 'peeled shrimp', 20, 'lb'
    elif re.search(r'pork|ham|bacon|pancetta|sausage|brat|ribs', it) and 'chicken' not in it: lean, per, unit = 'pork tenderloin', 21, 'lb'
    elif re.search(r'beef|steak|brisket|corned|chuck|rib', it): lean, per, unit = '96% lean ground beef' if 'ground' in it else 'sirloin steak', 21.5, 'lb'
    else: lean, per, unit = 'chicken breast', 22.5, 'lb'
    lb = nice(lost_p / per * 100 / 453.6, 'lb')
    add_ing(c, lb, unit, lean, 'extra lean protein, cooked alongside', 'meat-seafood')
    c.changes.append(f'used less {i["item"].split(",")[0]} and added {lean} to keep the protein up')
    c.added_steps.append(f'Cook the {lean} alongside the {i["item"].split(",")[0].split("(")[0].strip()} (cut into bite-size pieces, seasoned the same way) until cooked through, and combine.')


def lean_swaps(c):
    for k, i in enumerate(c.ings):
        for rx, rep in LEAN_SWAP:
            if re.search(rx, i['item']):
                old = i['item']; i['item'] = re.sub(rx, rep, i['item']) if callable(rep) else rep
                rep = i['item']
                c.changes.append(f'swapped {old} for {rep}')
                break


def trim_protein(c, target_hi):
    k = main_protein(c)
    if k is None: return
    m = c.mac()
    QU = {'lb': 0.25, 'oz': 1, 'cup': 0.25, 'whole': 0.5, '': 0.5, 'can': 0.5}
    while m['calories'] > target_hi and m['protein_g'] > 54:
        i = c.ings[k]; q = num(i); step = QU.get((i['unit'] or '').lower(), q * 0.1)
        if q - step < (c.orig_q.get(k, q) or q) * 0.4: break
        i['qty'] = round(q - step, 3)
        m = c.mac()
        if m['protein_g'] < P_MIN:
            i['qty'] = q; break


def add_calories(c):
    m = c.mac()
    if m['calories'] >= C_MIN: return
    carbs = [k for k in c.find(CARB_RX) if not re.search(r'(?i)vinegar|cornstarch|breadcrumbs|panko|flour|bean|lentil|tortilla|bun|roll|bread|naan|pita|wrap', c.ings[k]['item'])]
    for k in carbs:
        m = c.mac()
        if m['calories'] >= C_MIN + 30: return
        mm, g = c.contrib(k)
        need = (C_MIN + 40 - m['calories']) * c.S
        cur = c.orig_q.get(k, 0) or num(c.ings[k])
        f = min(1.8 * cur / num(c.ings[k]), (mm[0] * g / 100 + need) / (mm[0] * g / 100))
        if f > 1.03: c.scale(k, f)
    m = c.mac()
    if m['calories'] < C_MIN:
        need = (C_MIN + 40 - m['calories']) * c.S
        name = c.r.get('name', '').lower()
        if re.search(r'soup|stew|chili', name):
            add_ing(c, nice(need / 360 * 100 / 185, 'cup'), 'cup', 'white rice (dry)', 'cooked separately, to serve with it', 'grains-pasta')
            c.changes.append('added rice to serve with it')
            c.added_steps.append('Cook the rice according to package directions and serve the soup or stew over it, or pack it on the side.')
        elif re.search(r'salad|bowl|wrap|taco|plate|sheet|skillet|sausage|salmon|cod|shrimp|steak|chicken|pork|curry|masala', name) or True:
            if any(re.search(r'(?i)potato', i['item']) for i in c.ings):
                add_ing(c, nice(need / 77 * 100 / 453.6, 'lb'), 'lb', 'baby potatoes', 'halved, roasted alongside', 'produce')
                c.changes.append('added more potatoes')
                c.added_steps.append('Roast the extra potatoes with the rest: toss with a little oil and salt, 425F for 25 to 30 minutes.')
            else:
                add_ing(c, nice(need / 360 * 100 / 185, 'cup'), 'cup', 'white rice (dry)', 'to serve with it', 'grains-pasta')
                c.changes.append('added rice to serve with it')
                c.added_steps.append('Cook the rice according to package directions and divide it with the rest of the meal.')
    m = c.mac()
    if m['calories'] < C_MIN:
        need = (C_MIN + 20 - m['calories']) * c.S
        oil = [k for k in c.find(re.compile(r'(?i)olive oil'))]
        if oil:
            k = oil[0]; c.ings[k]['qty'] = nice(num(c.ings[k]) + need / 119, 'tbsp')
        else:
            add_ing(c, nice(need / 119, 'tbsp'), 'tbsp', 'olive oil', 'for cooking or drizzling', 'condiments-spices')


def adjust(r):
    c = Ctx(r)
    for it in range(8):
        m = c.mac()
        ok = m['protein_g'] >= P_MIN and m['fiber_g'] >= F_MIN and C_MIN <= m['calories'] <= C_MAX
        if ok and it > 0: break
        fix_protein(c)
        fix_fiber(c, None)
        if c.mac()['calories'] > C_AIM_HI:
            trim_fat(c, C_AIM_HI)
            trim_sweet(c, C_AIM_HI)
            trim_protein(c, C_AIM_HI)
            trim_carbs(c, C_AIM_HI, floor=0.6)
            if c.mac()['calories'] > C_MAX: lean_swaps(c); trim_fat(c, C_AIM_HI)
            if c.mac()['calories'] > C_MAX: trim_carbs(c, C_AIM_HI, floor=0.4)
            if c.mac()['calories'] > C_MAX: lean_supplement(c)
        add_calories(c)
    for _ in range(3):
        m = c.mac()
        if m['calories'] <= C_MAX: break
        lean_swaps(c); trim_fat(c, 620); trim_sweet(c, 620); trim_carbs(c, 620, floor=0.3)
        if c.mac()['calories'] > C_MAX: trim_protein(c, 640)
        if c.mac()['calories'] > C_MAX: lean_supplement(c)
        fix_protein(c)
    fix_fiber(c, None)
    if c.mac()['calories'] > C_MAX: trim_protein(c, 680)
    if c.mac()['calories'] > C_MAX:
        c.supp = 0; lean_supplement(c); trim_carbs(c, 660, floor=0.25); fix_protein(c); fix_fiber(c, None)
    return c


def ing_changes(c):
    out = []
    for k, i in enumerate(c.ings):
        oq = c.orig_q.get(k, 0); nq = num(i)
        if k < len(c.r.get('ingredients') or []) and oq and abs(nq - oq) > 1e-6:
            out.append((k, oq, nq))
    return out


def step_replacements(c, steps):
    """Rewrite '1.25 lb chicken' style amounts in the step text for ingredients whose amount changed."""
    repl = []
    text = ' '.join(steps)
    for k, oq, nq in ing_changes(c):
        i = c.ings[k]
        u = (i['unit'] or '').lower()
        u = {'lbs': 'lb', 'cups': 'cup', 'cloves': 'clove', 'cans': 'can'}.get(u, u)
        un = UNIT_NAMES.get(u)
        if un is None: continue
        word = re.sub(r'[^a-z ]', ' ', i['item'].lower()).split()
        word = [w for w in word if len(w) > 3 and w not in ('fresh', 'large', 'medium', 'small', 'boneless', 'skinless', 'lean', 'like', 'banza', 'chickpea')]
        if not word: continue
        for qv in q_variants(oq):
            pat = r'(?<![\d/.])' + re.escape(qv) + (r'\s*' + un if un else r'\s+') + r'(?=[^.;]{0,40}\b(?:' + '|'.join(map(re.escape, word[:3])) + r'))'
            for mt in re.finditer(pat, text):
                old = mt.group(0)
                unit_txt = old[len(qv):]
                new = fmtq(nq, u) + unit_txt
                if old != new: repl.append([old + text[mt.end():mt.end() + 0], new])
        # de-dupe
    seen = set(); out = []
    for a, b in repl:
        if a not in seen: seen.add(a); out.append([a, b])
    return out


def bulk_up(c, m):
    name = c.r.get('name', '').lower()
    items = ' '.join(i['item'].lower() for i in c.ings)
    k = main_protein(c)
    prot = None
    if k is not None:
        pi = c.ings[k]['item']; mm = match(pi)
        if mm:
            add_g = 85  # 3 oz raw
            kcal = round(mm[0] * add_g / 100 / 10) * 10; pg = round(mm[1] * add_g / 100)
            short = re.sub(r'(?i)\(.*?\)|boneless,? ?|skinless,? ?|\blean\b|fully cooked|peeled|deveined|\braw\b|\blarge\b|\d+/\d+|\d+%', '', pi).split(',')[0].strip(' ,') or 'the main protein'
            prot = f'cook an extra 3 oz of {short} for his portion (about +{kcal} cal, +{pg}g protein)'
    carb = None
    if re.search(r'chickpea pasta|banza', items) or re.search(r'\b(pasta|spaghetti|penne|ziti|rotini|orzo|noodles|linguine|fettuccine|macaroni)\b', items):
        carb = 'cook an extra 2 oz dry pasta or noodles and add it to his portion (about +200 cal)'
    elif re.search(r'\brice\b', items):
        carb = 'add 3/4 cup cooked rice to his portion (about +150 cal)'
    elif re.search(r'potato', items):
        carb = 'roast an extra 6 oz of potatoes with 1 tsp oil for him (about +170 cal)'
    elif re.search(r'tortilla|wrap|flatbread|pita|naan|bun|roll', items):
        carb = 'give him one more tortilla, naan, wrap or roll, whichever the recipe uses (about +150 cal)'
    elif re.search(r'soup|stew|chili', name):
        carb = 'serve his bowl with a slice of crusty bread and 1 tsp butter (about +200 cal)'
    fat = None
    if re.search(r'taco|burrito|fajita|enchilada|salad|bowl|wrap|mexican|tex-mex', name):
        fat = 'top his portion with 1/4 avocado (about +80 cal)'
    elif re.search(r'pasta|parmesan|italian|tuscan|marinara|lasagna', name):
        fat = 'add 2 tbsp grated parmesan to his portion (about +45 cal, +4g protein)'
    opts = [x for x in (carb, prot, fat) if x]
    if not opts: return None
    return 'Bigger portion for Jimmy: ' + '; or '.join(opts[:2]) + '. Doing both adds roughly ' + str(
        sum(int(re.search(r'\+(\d+)', x).group(1)) for x in opts[:2])) + ' calories.'
