"""Rough per-ingredient nutrition model. Values per 100 g: kcal, protein, carbs, fat, fiber.
cup = grams per US cup, each = grams per whole item. ZERO marks seasonings/garnish counted as 0."""
import re

# (regex, kcal, P, C, F, Fib, cup_g, each_g)
T = [
 # zero / negligible
 (r'^(optional|side:)|\bwater\b|\bsalt\b|pepper to taste|black pepper$|^pepper$|seasoning$|seasoning\b(?!.*mix)|powder|paprika|cumin|oregano|thyme|basil$|dried basil|rosemary|bay lea|cinnamon|turmeric|garam|coriander|allspice|star anise|dill$|dried dill|fresh dill|parsley|cilantro|mint|\bsage\b|zest|lemon wedges|lime wedges|chives|nutmeg|vinegar|broth|stock|bouillon|extract|old bay|herbs|italian herbs|stevia|monkfruit|furikake|nori|cooking spray|fish sauce|capers|pickled onion|dill pickles|squeeze', 0, 0, 0, 0, 0, 240, 5),
 # proteins
 (r'rotisserie|cooked chicken|grilled or roasted chicken|grilled chicken|shredded chicken', 165, 31, 0, 3.6, 0, 140, 140),
 (r'chicken sausage|sausage crumbles', 190, 15, 4, 12, 0, 140, 85),
 (r'(ground chicken|chicken).*(breakfast|italian) sausage|lean chicken sausage', 190, 15, 4, 12, 0, 140, 85),
 (r'ground chicken|ground chicken breast', 130, 19.5, 0, 5.5, 0, 225, 450),
 (r'chicken thigh', 145, 19.7, 0, 7, 0, 225, 110),
 (r'chicken (breast|tenderloin|tender)|chicken$|^chicken\b|boneless.*chicken', 120, 22.5, 0, 2.6, 0, 225, 200),
 (r'96% lean ground beef|96/4', 137, 21.5, 0, 4.5, 0, 225, 450),
 (r'80/20', 254, 17, 0, 20, 0, 225, 450),
 (r'85/15', 215, 18.6, 0, 15, 0, 225, 450),
 (r'90/10', 176, 20, 0, 10, 0, 225, 450),
 (r'ground beef|lean beef', 152, 21, 0, 7, 0, 225, 450),
 (r'deli roast beef', 115, 18, 2, 3, 0, 140, 28),
 (r'corned beef.*flat cut|flat cut corned', 160, 19, 0, 9, 0, 225, 450),
 (r'corned beef', 198, 15, 0, 15, 0, 225, 450),
 (r'ribeye', 290, 19, 0, 23, 0, 225, 340),
 (r'ny strip|strip steak', 230, 21, 0, 15, 0, 225, 340),
 (r'stew meat|beef chuck|chuck', 165, 20, 0, 9, 0, 225, 450),
 (r'sirloin|flank|steak|beef tips', 155, 22, 0, 7, 0, 225, 225),
 (r'pork tenderloin', 120, 21, 0, 3.5, 0, 225, 450),
 (r'pork chop|pork loin', 145, 21, 0, 6.5, 0, 225, 170),
 (r'carnitas|pork shoulder', 230, 18, 0, 17, 0, 225, 450),
 (r'pulled pork|roast pork', 180, 18, 8, 8, 0, 225, 450),
 (r'ground pork', 263, 17, 0, 21, 0, 225, 450),
 (r'pancetta', 330, 16, 0, 29, 0, 140, 28),
 (r'prosciutto', 250, 26, 0, 16, 0, 140, 15),
 (r'center-cut bacon', 300, 30, 0, 20, 0, 100, 10),
 (r'thick-cut bacon', 400, 30, 1, 30, 0, 100, 17),
 (r'bacon', 400, 30, 1, 30, 0, 100, 11),
 (r'ham', 120, 18, 3, 4, 0, 140, 28),
 (r'italian sausage|kielbasa|bratwurst|smoked sausage', 300, 13, 3, 26, 0, 140, 85),
 (r'ribs', 165, 9, 0, 14, 0, 225, 900),
 (r'shrimp', 85, 20, 0, 0.5, 0, 145, 15),
 (r'wild salmon', 142, 20, 0, 6.3, 0, 225, 170),
 (r'salmon', 208, 20, 0, 13, 0, 225, 170),
 (r'cod|rockfish|tilapia|halibut|white fish|fish fillet', 90, 19.5, 0, 1.2, 0, 225, 170),
 (r'scallop', 69, 12, 3, 0.5, 0, 225, 30),
 (r'crab', 83, 18, 0, 1, 0, 225, 170),
 (r'tuna', 128, 24, 0, 3, 0, 225, 142),
 (r'clams', 75, 13, 3, 1, 0, 225, 170),
 (r'egg whites', 52, 11, 0.7, 0.2, 0, 243, 33),
 (r'eggs?\b', 143, 12.6, 0.7, 9.5, 0, 243, 50),
 # dairy
 (r'nonfat|non-fat|0%', 59, 10.3, 3.6, 0.4, 0, 245, 170),
 (r'greek yogurt|yogurt', 73, 10, 3.9, 2, 0, 245, 170),
 (r'cottage cheese', 84, 11, 4.3, 2.3, 0, 226, 226),
 (r'ricotta', 138, 11, 5, 8, 0, 246, 246),
 (r'cream cheese', 200, 8, 8, 15, 0, 232, 28),
 (r'parmesan|pecorino|nutritional yeast', 431, 38, 4, 29, 0, 100, 5),
 (r'fresh mozzarella|mozzarella pearls', 280, 22, 2, 20, 0, 140, 28),
 (r'mozzarella', 254, 24, 2.8, 16, 0, 112, 28),
 (r'reduced-fat (shredded )?(cheddar|mexican)|reduced-fat feta', 280, 27, 3, 17, 0, 112, 28),
 (r'feta', 264, 14, 4, 21, 0, 150, 28),
 (r'blue cheese', 353, 21, 2, 29, 0, 135, 28),
 (r'american cheese', 300, 16, 8, 24, 0, 112, 20),
 (r'swiss|provolone', 365, 26, 3, 27, 0, 112, 20),
 (r'cheddar|monterey|mexican|cheese', 395, 24, 2, 32, 0, 112, 28),
 (r'butter$|^butter|unsalted butter', 717, 0.9, 0.1, 81, 0, 227, 14),
 (r'heavy cream|cream$', 340, 2.8, 2.7, 36, 0, 238, 15),
 (r'sour cream', 198, 2.4, 4.6, 19, 0, 230, 15),
 (r'coconut milk.*light|light coconut milk', 80, 0.8, 2, 7.5, 0, 240, 400),
 (r'coconut milk', 197, 2, 3, 21, 0, 240, 400),
 (r'milk', 50, 3.3, 4.8, 2, 0, 244, 244),
 (r'alfredo', 160, 3, 6, 14, 0, 250, 250),
 (r'tzatziki', 90, 5, 4, 6, 0, 240, 15),
 (r'mayo|aioli|burger sauce|tartar|remoulade', 600, 1, 4, 65, 0, 220, 14),
 (r'ranch|caesar|coleslaw dressing|vinaigrette', 420, 1, 6, 43, 0, 240, 15),
 # grains
 (r'cooked (white|jasmine) rice|cooked rice|cooked .*white rice|cooked jasmine|white rice per serving|rice pilaf$', 130, 2.7, 28, 0.3, 0.4, 158, 158),
 (r'cooked brown rice|cooked white or brown|brown rice or cauliflower', 112, 2.3, 24, 0.8, 1.8, 195, 195),
 (r'cauliflower rice', 25, 1.9, 5, 0.3, 2, 107, 107),
 (r'brown rice', 367, 7.5, 76, 3, 3.4, 185, 185),
 (r'rice pilaf mix', 360, 9, 75, 2, 3, 170, 170),
 (r'rice noodles', 364, 6, 80, 0.6, 1.6, 100, 100),
 (r'rice', 360, 6.6, 79, 0.6, 1.3, 185, 185),
 (r'cooked high-protein pasta|cooked high protein pasta', 142, 7.5, 28, 1.1, 3, 140, 140),
 (r'chickpea (pasta|rigatoni|noodles)|banza|edamame pasta|lentil pasta', 340, 20, 57, 6, 14, 100, 100),
 (r'protein\+|high-protein (pasta|noodles)|high protein pasta|protein pasta|protein noodles', 340, 18, 68, 2.7, 7, 100, 100),
 (r'whole[- ]wheat (spaghetti|penne|pasta|orzo|lo mein)|whole wheat (spaghetti|penne|orzo)', 350, 14, 73, 2, 8, 100, 170),
 (r'orzo|acini', 371, 13, 75, 1.5, 3.2, 170, 170),
 (r'egg noodles', 384, 14, 71, 4.4, 3.3, 45, 45),
 (r'udon', 105, 2.6, 21, 0.4, 1.2, 100, 200),
 (r'ramen', 280, 9, 52, 4, 2, 100, 100),
 (r'spaetzle', 370, 13, 72, 3, 3, 100, 100),
 (r'gnocchi', 133, 3, 28, 0.5, 1.6, 200, 500),
 (r'pierogi', 190, 5, 32, 4, 1.5, 100, 40),
 (r'spaghetti squash', 31, 0.6, 7, 0.6, 1.5, 155, 1100),
 (r'pasta|spaghetti|penne|ziti|rotini|linguine|fettuccine|angel hair|macaroni|pappardelle|ditalini|lasagna|noodles|lo mein', 371, 13, 75, 1.5, 3.2, 100, 100),
 (r'barley', 352, 9.9, 78, 1.2, 15.6, 200, 200),
 (r'split peas', 341, 24.5, 60, 1.2, 25.5, 196, 196),
 (r'cooked (green |brown )?lentils', 116, 9, 20, 0.4, 7.9, 198, 198),
 (r'red lentils|lentils', 352, 24.6, 63, 1.1, 10.7, 192, 192),
 (r'black soybeans', 120, 11, 7, 6, 7, 172, 172),
 (r'refried beans', 90, 5, 15, 1, 5, 240, 454),
 (r'baked beans', 94, 4.8, 21, 0.4, 4, 254, 454),
 (r'chickpeas|garbanzo', 139, 7, 22.5, 2.6, 6.4, 164, 250),
 (r'edamame', 121, 12, 9, 5, 5, 155, 155),
 (r'green beans|snap peas', 33, 2, 7, 0.2, 2.7, 100, 100),
 (r'black beans|pinto|kidney|white beans|cannellini|great northern|navy beans|beans$|bean\b(?! sprouts)', 100, 6.7, 17, 0.4, 6, 172, 250),
 # breads
 (r'carb balance|low-carb tortilla|high-fiber tortilla', 155, 11, 42, 5.5, 33, 100, 45),
 (r'96/4|extra-lean ground beef', 137, 21.5, 0, 4.5, 0, 225, 450),
 (r'whole wheat (hoagie|sub|buns?|rolls?|slider|hawaiian)', 250, 10, 45, 4, 6, 100, 70),
 (r'whole wheat bread', 250, 12, 43, 3.5, 7, 100, 45),
 (r'corn tortilla', 218, 5.7, 45, 2.9, 6.3, 100, 26),
 (r'extra-large flour tortilla', 300, 8, 50, 7.5, 3, 100, 70),
 (r'large flour tortilla|whole wheat wrap', 300, 8, 50, 7.5, 3, 100, 50),
 (r'tortilla', 300, 8, 50, 7.5, 3, 100, 30),
 (r'low-carb flatbread|lavash', 100, 12, 13, 2.5, 7, 100, 60),
 (r'naan', 300, 9, 50, 7, 2, 100, 90),
 (r'pita|flatbread', 275, 9, 55, 1.2, 2.2, 100, 60),
 (r'hoagie|sub roll|french roll', 280, 9, 50, 4, 2, 100, 85),
 (r'brioche|bun', 330, 9, 52, 9, 2, 100, 60),
 (r'hawaiian rolls|rolls', 320, 9, 55, 7, 1.5, 100, 28),
 (r'sourdough|bread$|bread slice', 270, 11, 51, 2, 2.5, 100, 50),
 (r'croutons', 465, 10, 65, 18, 5, 30, 10),
 (r'panko', 395, 13, 72, 5, 4.5, 60, 60),
 (r'breadcrumbs|bread crumbs|oat flour', 395, 13, 72, 5, 4.5, 108, 108),
 (r'puff pastry', 558, 7, 46, 38, 1.5, 245, 245),
 (r'biscuit mix', 430, 8, 66, 15, 2, 120, 120),
 (r'flour', 364, 10, 76, 1, 2.7, 125, 125),
 (r'cornstarch', 381, 0, 91, 0, 0, 128, 8),
 # potatoes & veg
 (r'hash brown', 80, 1.7, 17, 0.6, 1.6, 80, 80),
 (r'sweet potato', 86, 1.6, 20, 0.1, 3, 133, 200),
 (r'russet', 79, 2.1, 18, 0.1, 1.3, 150, 300),
 (r'potato', 77, 2, 17.5, 0.1, 1.8, 150, 170),
 (r'roasting veggies|mixed veg|vegetables$|veggies$', 32, 2, 6.5, 0.3, 2.8, 100, 100),
 (r'brussels', 43, 3.4, 9, 0.3, 3.8, 88, 20),
 (r'broccoli slaw', 30, 2.5, 5.5, 0.3, 3, 85, 340),
 (r'broccoli', 34, 2.8, 6.6, 0.4, 2.6, 91, 300),
 (r'peas', 81, 5.4, 14.5, 0.4, 5.1, 145, 145),
 (r'asparagus', 20, 2.2, 3.9, 0.1, 2.1, 134, 450),
 (r'zucchini|summer squash', 17, 1.2, 3.1, 0.3, 1, 124, 200),
 (r'carrot', 41, 0.9, 9.6, 0.2, 2.8, 128, 61),
 (r'bell pepper|red pepper|roasted red peppers|green chiles|chiles', 26, 1, 6, 0.3, 2.1, 150, 140),
 (r'green onion|scallion', 32, 1.8, 7.3, 0.2, 2.6, 100, 15),
 (r'onion|shallot|leek', 40, 1.1, 9.3, 0.1, 1.7, 160, 110),
 (r'garlic', 149, 6.4, 33, 0.5, 2.1, 136, 3),
 (r'ginger', 80, 1.8, 18, 0.8, 2, 96, 5),
 (r'celery', 14, 0.7, 3, 0.2, 1.6, 101, 40),
 (r'kale', 35, 2.9, 4.4, 1.5, 4.1, 21, 200),
 (r'spinach|arugula|bok choy|greens|chard', 23, 2.9, 3.6, 0.4, 2.2, 30, 100),
 (r'romaine|lettuce|spring mix', 17, 1.2, 3.3, 0.3, 2.1, 47, 200),
 (r'cabbage|coleslaw|slaw', 25, 1.3, 5.8, 0.1, 2.5, 70, 900),
 (r'mushroom', 22, 3.1, 3.3, 0.3, 1, 70, 18),
 (r'cauliflower', 25, 1.9, 5, 0.3, 2, 107, 600),
 (r'eggplant', 25, 1, 6, 0.2, 3, 82, 450),
 (r'bean sprouts', 30, 3, 6, 0.2, 1.8, 104, 104),
 (r'sun-dried', 213, 5, 23, 14, 6, 55, 5),
 (r'tomato paste', 82, 4.3, 19, 0.5, 4.1, 262, 170),
 (r'passata|strained tomato|crushed tomato|tomato sauce|marinara|red sauce|pasta sauce|diced tomatoes|fire-roasted', 35, 1.4, 7, 0.4, 1.8, 245, 411),
 (r'tomato soup', 60, 1.4, 12, 0.8, 0.8, 245, 305),
 (r'tomato|pico', 18, 0.9, 3.9, 0.2, 1.2, 150, 120),
 (r'cucumber', 15, 0.7, 3.6, 0.1, 0.5, 120, 250),
 (r'avocado|guacamole', 160, 2, 8.5, 14.7, 6.7, 150, 150),
 (r'artichoke', 35, 2, 6, 0.2, 3, 170, 240),
 (r'olives', 200, 1.5, 6, 19, 3, 135, 4),
 (r'sauerkraut', 19, 0.9, 4.3, 0.1, 2.9, 142, 142),
 (r'mango', 60, 0.8, 15, 0.4, 1.6, 165, 200),
 (r'pineapple', 50, 0.5, 13, 0.1, 1.4, 165, 165),
 (r'applesauce', 68, 0.2, 17, 0.2, 1.2, 245, 245),
 (r'apple cider$', 46, 0.1, 11, 0.1, 0.2, 248, 248),
 (r'pear|apple', 52, 0.3, 14, 0.2, 2.4, 125, 180),
 (r'orange', 47, 0.9, 12, 0.1, 2.4, 165, 130),
 (r'fresh fruit|fruit', 55, 0.7, 14, 0.2, 2, 150, 150),
 (r'lemon juice|lime juice', 22, 0.4, 7, 0.2, 0.3, 244, 30),
 (r'lemon|lime', 20, 0.4, 6, 0.2, 0.4, 244, 50),
 # sauces & sweeteners
 (r'oil', 884, 0, 0, 100, 0, 216, 14),
 (r'honey', 304, 0.3, 82, 0, 0.2, 339, 21),
 (r'maple', 260, 0, 67, 0.1, 0, 315, 20),
 (r'sugar', 380, 0, 98, 0, 0, 220, 13),
 (r'teriyaki', 89, 6, 16, 0, 0.1, 288, 18),
 (r'hoisin', 220, 3.3, 44, 3.4, 2.8, 258, 16),
 (r'oyster sauce|tonkatsu', 80, 1.4, 18, 0.3, 0.3, 288, 18),
 (r'soy sauce|coconut aminos|aminos', 60, 6, 6, 0, 0.8, 255, 16),
 (r'worcestershire', 78, 0, 19, 0, 0, 275, 17),
 (r'miso', 199, 12, 26, 6, 5, 275, 17),
 (r'bbq', 170, 0.8, 41, 0.6, 0.6, 286, 17),
 (r'ketchup', 101, 1, 27, 0.1, 0.3, 240, 17),
 (r'mustard', 66, 4, 6, 3.3, 3, 249, 15),
 (r'buffalo|hot sauce|wing sauce', 30, 0.5, 2, 2, 0, 255, 16),
 (r'enchilada sauce', 30, 1, 5, 1, 1, 250, 283),
 (r'salsa', 34, 1.5, 7, 0.2, 1.8, 260, 454),
 (r'hummus', 166, 8, 14, 9.6, 6, 246, 15),
 (r'tahini', 595, 17, 21, 54, 9.3, 240, 15),
 (r'pesto', 470, 5, 6, 47, 1.5, 250, 16),
 (r'balsamic glaze', 250, 0.5, 60, 0, 0, 300, 20),
 (r'marsala|white wine|wine', 80, 0, 10, 0, 0, 240, 240),
 (r'curry', 0, 0, 0, 0, 0, 240, 5),
 (r'pineapple|raisin', 300, 3, 79, 0.5, 4, 145, 145),
]
CT = [(re.compile(t[0], re.I),) + tuple(t[1:]) for t in T]

UNIT = {'lbs': 'lb', 'pound': 'lb', 'pounds': 'lb', 'ounce': 'oz', 'ounces': 'oz', 'cups': 'cup', 'c': 'cup', 'tablespoon': 'tbsp', 'tablespoons': 'tbsp', 'teaspoon': 'tsp',
        'teaspoons': 'tsp', 'cloves': 'clove', 'cans': 'can', 'jars': 'jar', 'stalks': 'stalk', 'slices': 'slice', 'large': 'whole', 'medium': 'whole', 'small': 'whole',
        'each': 'whole', 'packages': 'package', 'pack': 'package', 'pkg': 'package', 'bags': 'bag', 'heads': 'head', 'bunches': 'bunch', 'pints': 'pint', 'fillets': 'whole', 'fillet': 'whole', 'piece': 'whole', 'pieces': 'whole'}


def match(item):
    s = item.lower()
    for rx, kc, p, c, f, fb, cup, each in CT:
        if rx.search(s):
            return (kc, p, c, f, fb, cup, each, rx.pattern)
    return None


def grams(q, unit, item, m, prepNote=''):
    u = UNIT.get((unit or '').lower(), (unit or '').lower())
    cup, each = m[5], m[6]
    s = (item + ' ' + (prepNote or '')).lower()
    if u == 'lb': return q * 453.6
    if u == 'oz': return q * 28.35
    if u == 'g': return q
    if u == 'cup': return q * cup
    if u == 'tbsp': return q * cup / 16
    if u == 'tsp': return q * cup / 48
    if u == 'clove': return q * 3
    if u in ('can', 'jar', 'carton'):
        mm = re.search(r'(\d+(?:\.\d+)?)\s*-?\s*oz', s)
        if mm: return q * float(mm.group(1)) * 28.35 * (0.6 if re.search(r'bean|chickpea|artichoke|chestnut|olive|pepper', s) else 1)
        if re.search(r'bean|chickpea|lentil', s): return q * 250
        if re.search(r'chestnut', s): return q * 140
        if re.search(r'coconut', s): return q * 400
        if re.search(r'crushed|28', s): return q * 794
        return q * (each if each > 100 else 425)
    if u == 'slice': return q * (each if each < 60 else 20)
    if u == 'stalk': return q * 40
    if u == 'pint': return q * 300
    if u == 'bunch': return q * (450 if 'asparagus' in s else 200 if 'kale' in s else 60)
    if u == 'head': return q * (each if each > 150 else 600)
    if u in ('package', 'bag', 'box', 'sheet'): return q * (each if each > 100 else 300)
    if u == 'inch': return q * 5
    if u == 'pinch': return 0
    if u in ('whole', ''):
        mm = re.search(r'(\d+(?:\.\d+)?)\s*-?\s*oz\b(?!.*can)', s)
        if mm and float(mm.group(1)) < 40: return q * float(mm.group(1)) * 28.35
        return q * each
    return q * each


def macros(recipe, exclude_optional=True):
    tot = [0, 0, 0, 0, 0]
    unk = []
    for i in recipe.get('ingredients') or []:
        q = i.get('qty') or 0
        try: q = float(q)
        except Exception: q = 0
        item = str(i.get('item', ''))
        note = str(i.get('prepNote', ''))
        if not q: continue
        if exclude_optional and re.search(r'^optional|optional\b', item.lower()) or (exclude_optional and note.lower().startswith('optional')):
            continue
        m = match(item)
        if not m:
            unk.append(item); continue
        g = grams(q, i.get('unit', ''), item, m, note)
        if re.search(r'(?i)^(all-purpose )?flour$|cornstarch$|panko|breadcrumbs', item) and g > 40:
            g *= 0.5  # coating: much of it stays in the bowl
        for k in range(5):
            tot[k] += m[k] * g / 100
    s = recipe.get('servingsPerBatch') or (2 if recipe.get('meal') == 'dinner' else 4)
    per = [x / s for x in tot]
    return {'calories': round(per[0]), 'protein_g': round(per[1]), 'carbs_g': round(per[2]), 'fat_g': round(per[3]), 'fiber_g': round(per[4])}, unk
