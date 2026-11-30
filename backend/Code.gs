/**
 * Meal Planner - Apps Script backend (v3: meal prep + dinners + Meals calendar
 * + passcode + AI recipe ideas)
 * Storage: this spreadsheet. Tabs: Recipes, WeeklyPlans, Dinners, Prefs.
 * API: POST JSON {action, payload} to the deployed /exec URL.
 * Actions: getAll, saveRecipe, deleteRecipe, savePlan, deletePlan,
 *          saveDinner, deleteDinner, savePrefs, seedAll, generateRecipe,
 *          detailSteps, eveningPlans
 *
 * Script properties (Project Settings > Script properties):
 *   APP_PASSCODE       required on every call once set. Both phones enter it in Settings.
 *   ANTHROPIC_API_KEY  enables "New recipe" (console.anthropic.com > API keys).
 *   ANTHROPIC_MODEL    optional, defaults to claude-sonnet-5-5.
 *
 * Calendar: every saved dinner, and each prep week's lunches (cooked Tuesday,
 * eaten Wed to Sat, alternating recipes), go on a Google Calendar named
 * "Meals" (created on first use) so they show on the Skylight. Calendar errors
 * never block a save. Cook day and lunch count can be overridden in prefs
 * (prepModel.cookDay, prepModel.lunchDays).
 *
 * Updating from v1: paste this whole file, run authorizeCalendar() once from
 * the editor, then Deploy > Manage deployments > pencil > New version.
 * Keep the same deployment so the /exec URL does not change.
 */

var API_VERSION = 4;
var MEALS_CAL_NAME = 'Meals';

var RECIPE_HEADERS = ['id', 'json', 'name', 'status', 'protein_g', 'fiber_g', 'updatedAt'];
var PLAN_HEADERS = ['weekOf', 'json', 'updatedAt', 'calEventId'];
var DINNER_HEADERS = ['date', 'json', 'updatedAt', 'calEventId'];
var PREFS_HEADERS = ['key', 'json', 'updatedAt'];

function setup() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  ensureSheet_(ss, 'Recipes', RECIPE_HEADERS);
  ensureSheet_(ss, 'WeeklyPlans', PLAN_HEADERS);
  ensureSheet_(ss, 'Dinners', DINNER_HEADERS);
  ensureSheet_(ss, 'Prefs', PREFS_HEADERS);
  var s1 = ss.getSheetByName('Sheet1');
  if (s1 && ss.getSheets().length > 4) ss.deleteSheet(s1);
}

function ensureSheet_(ss, name, headers) {
  var sh = ss.getSheetByName(name) || ss.insertSheet(name);
  sh.getRange(1, 1, 1, headers.length).setValues([headers]).setFontWeight('bold');
  sh.setFrozenRows(1);
  // Force key column to plain text so dates like 2026-07-27 are never coerced
  // into Date cells (which broke upsert matching and duplicated plan rows).
  sh.getRange(1, 1, sh.getMaxRows(), 1).setNumberFormat('@');
  return sh;
}

// Returns the sheet, creating it (with headers) if this is an older spreadsheet.
function sheet_(name) {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var headers = { Recipes: RECIPE_HEADERS, WeeklyPlans: PLAN_HEADERS, Dinners: DINNER_HEADERS, Prefs: PREFS_HEADERS }[name];
  var sh = ss.getSheetByName(name);
  if (!sh) return ensureSheet_(ss, name, headers);
  // v1 sheets lack the calEventId header; add it without touching data.
  var lastHdr = sh.getRange(1, headers.length);
  if (!lastHdr.getValue()) lastHdr.setValue(headers[headers.length - 1]).setFontWeight('bold');
  return sh;
}

// Normalize a key cell for comparison; Date cells become yyyy-MM-dd strings.
function keyStr_(v) {
  if (Object.prototype.toString.call(v) === '[object Date]') {
    return Utilities.formatDate(v, Session.getScriptTimeZone(), 'yyyy-MM-dd');
  }
  return String(v);
}

// One-time maintenance: collapse duplicate WeeklyPlans rows (keep the newest per week).
function cleanupPlans() {
  var sh = sheet_('WeeklyPlans');
  if (sh.getLastRow() < 2) return 'nothing to clean';
  var vals = sh.getRange(2, 1, sh.getLastRow() - 1, 4).getValues();
  var byWeek = {};
  vals.forEach(function (row) { if (row[0]) byWeek[keyStr_(row[0])] = row; });
  var keep = Object.keys(byWeek).sort().map(function (k) {
    var r = byWeek[k]; return [keyStr_(r[0]), r[1], r[2], r[3]];
  });
  sh.deleteRows(2, sh.getLastRow() - 1);
  sh.getRange(1, 1, sh.getMaxRows(), 1).setNumberFormat('@');
  if (keep.length) sh.getRange(2, 1, keep.length, 4).setValues(keep);
  return 'kept ' + keep.length + ' weeks';
}

function doGet(e) {
  // Reads go through POST with the passcode; GET only reports whether the API is up.
  return json_({ ok: true, apiVersion: API_VERSION, locked: !!prop_('APP_PASSCODE') });
}

function prop_(k) { return PropertiesService.getScriptProperties().getProperty(k); }

function authorized_(req) {
  var code = prop_('APP_PASSCODE');
  return !code || String(req.passcode || '') === code;
}

function doPost(e) {
  var req;
  try { req = JSON.parse((e.postData && e.postData.contents) || '{}'); }
  catch (err) { return json_({ error: 'bad request' }); }
  if (!authorized_(req)) return json_({ error: 'passcode required', auth: true });
  // The AI call can take ~20s, so it runs without the script lock and only locks to save.
  if (req.action === 'generateRecipe' || req.action === 'detailSteps') {
    try { return json_(req.action === 'generateRecipe' ? generateRecipe_(req.payload || {}) : detailSteps_(req.payload || {})); }
    catch (err) { return json_({ error: String(err) }); }
  }
  var lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    var action = req.action;
    var p = req.payload || {};
    var out;
    if (action === 'getAll') out = getAll_();
    else if (action === 'saveRecipe') out = upsert_('Recipes', p.id, recipeRow_(p));
    else if (action === 'deleteRecipe') out = remove_('Recipes', p.id);
    else if (action === 'savePlan') out = savePlan_(p);
    else if (action === 'deletePlan') out = deleteKeyed_('WeeklyPlans', p.weekOf);
    else if (action === 'saveDinner') out = saveDinner_(p);
    else if (action === 'deleteDinner') out = deleteKeyed_('Dinners', p.date);
    else if (action === 'eveningPlans') out = eveningPlans_(p);
    else if (action === 'savePrefs') out = upsert_('Prefs', 'prefs', ['prefs', JSON.stringify(p), now_()]);
    else if (action === 'seedAll') out = seedAll_(p);
    else out = { error: 'unknown action: ' + action };
    return json_(out);
  } catch (err) {
    return json_({ error: String(err) });
  } finally {
    lock.releaseLock();
  }
}

function recipeRow_(r) {
  var m = (r.macrosPerServing || {});
  return [r.id, JSON.stringify(r), r.name || '', r.status || 'active', m.protein_g || '', m.fiber_g || '', now_()];
}

function getAll_() {
  var plans = dedupe_(readJsonCol_('WeeklyPlans'), 'weekOf');
  var dinners = dedupe_(readJsonCol_('Dinners'), 'date');
  return {
    apiVersion: API_VERSION,
    features: { generate: !!prop_('ANTHROPIC_API_KEY') },
    recipes: readJsonCol_('Recipes'),
    plans: plans,
    dinners: dinners,
    prefs: (readJsonCol_('Prefs')[0] || null),
    serverTime: now_()
  };
}

// Keep the last (newest) row per key, defensive against legacy duplicates.
function dedupe_(rows, key) {
  var byKey = {};
  rows.forEach(function (r) { if (r && r[key]) byKey[r[key]] = r; });
  return Object.keys(byKey).map(function (k) { return byKey[k]; });
}

function readJsonCol_(name) {
  var sh = sheet_(name);
  if (sh.getLastRow() < 2) return [];
  var vals = sh.getRange(2, 1, sh.getLastRow() - 1, 2).getValues();
  var out = [];
  for (var i = 0; i < vals.length; i++) {
    if (!vals[i][0]) continue;
    try { out.push(JSON.parse(vals[i][1])); } catch (e) { /* skip bad row */ }
  }
  return out;
}

// Writes the first row.length columns; any later columns (calEventId) are left alone.
function upsert_(sheetName, keyValue, row) {
  var sh = sheet_(sheetName);
  var idx = findRow_(sh, keyValue);
  if (idx > 0) sh.getRange(idx, 1, 1, row.length).setValues([row]);
  else { sh.appendRow(row); idx = sh.getLastRow(); }
  return { ok: true, key: keyValue, row: idx };
}

function remove_(sheetName, keyValue) {
  var sh = sheet_(sheetName);
  var idx = findRow_(sh, keyValue);
  if (idx > 0) sh.deleteRow(idx);
  return { ok: true, deleted: idx > 0 };
}

function findRow_(sh, keyValue) {
  if (sh.getLastRow() < 2) return -1;
  var keys = sh.getRange(2, 1, sh.getLastRow() - 1, 1).getValues();
  for (var i = 0; i < keys.length; i++) {
    if (keyStr_(keys[i][0]) === String(keyValue)) return i + 2;
  }
  return -1;
}

/* ================= Plans and dinners (with calendar mirror) ================= */

function savePlan_(p) {
  var res = upsert_('WeeklyPlans', p.weekOf, [p.weekOf, JSON.stringify(p), now_()]);
  res.calendar = (p.recipeIds || []).length ? syncLunches_(res.row, p) : clearEvent_('WeeklyPlans', res.row);
  return res;
}

var WEEKDAYS_ = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'];

// Prep is cooked on one day (default Tuesday) and eaten as lunch the next N days (default 4),
// alternating between the week's recipes. The recipe that keeps the fewest days goes first so
// it is finished soonest. One all-day "Lunch: ..." event per day on the Meals calendar.
function lunchSchedule_(p) {
  var prefs = readJsonCol_('Prefs')[0] || {};
  var pm = prefs.prepModel || {};
  var cookIdx = WEEKDAYS_.indexOf(String(pm.cookDay || 'tuesday').toLowerCase());
  if (cookIdx < 0) cookIdx = 1;
  var days = Number(pm.lunchDays) || 4;
  var recipes = (p.recipeIds || []).map(recipeById_).filter(Boolean);
  recipes = recipes.map(function (r, i) { return { r: r, i: i }; })
    .sort(function (a, b) { return ((a.r.holdsDays || 4) - (b.r.holdsDays || 4)) || (a.i - b.i); })
    .map(function (x) { return x.r; });
  var cookDate = addDays_(p.weekOf, cookIdx); // weekOf is the Monday of the prep week
  var out = [];
  for (var d = 1; d <= days && recipes.length; d++) {
    var r = recipes[(d - 1) % recipes.length];
    out.push({ date: addDays_(cookDate, d), title: 'Lunch: ' + r.name,
      desc: 'Meal prep cooked ' + WEEKDAYS_[cookIdx].charAt(0).toUpperCase() + WEEKDAYS_[cookIdx].slice(1) + ' ' + cookDate + '. Day ' + d + ' of ' + days + '.' });
  }
  return out;
}

function syncLunches_(row, p) {
  try {
    var sh = sheet_('WeeklyPlans');
    var cell = sh.getRange(row, 4);
    var cal = mealsCal_();
    var old = eventIds_(cell.getValue());
    var want = lunchSchedule_(p);
    var ids = [];
    want.forEach(function (w, i) {
      ids.push(upsertEvent_(cal, old[i], w.date, w.title, w.desc));
    });
    // Remove leftovers: extra days, or the old v2 single prep-day event.
    old.slice(want.length).forEach(function (id) { deleteEventById_(cal, id); });
    cell.setValue(JSON.stringify(ids));
    return 'ok';
  } catch (err) {
    return 'error: ' + String(err);
  }
}

function saveDinner_(d) {
  if (!d.date) return { error: 'date required' };
  var res = upsert_('Dinners', d.date, [d.date, JSON.stringify(d), now_()]);
  var title = dinnerTitle_(d);
  if (title) {
    var desc = d.type === 'recipe' ? recipeSummary_(d.recipeId) : (d.note || '');
    res.calendar = syncEvent_('Dinners', res.row, d.date, title, desc);
  } else {
    res.calendar = clearEvent_('Dinners', res.row);
  }
  return res;
}

function dinnerTitle_(d) {
  if (d.type === 'recipe') return 'Dinner: ' + (recipeName_(d.recipeId) || 'TBD');
  if (d.type === 'leftovers') return 'Dinner: Leftovers';
  if (d.type === 'out') return 'Dinner: Out' + (d.note ? ' (' + d.note + ')' : '');
  return '';
}

function deleteKeyed_(sheetName, key) {
  var sh = sheet_(sheetName);
  var idx = findRow_(sh, key);
  var cal = idx > 0 ? clearEvent_(sheetName, idx) : 'none';
  if (idx > 0) sh.deleteRow(idx);
  return { ok: true, deleted: idx > 0, calendar: cal };
}

var recipeCache_ = null;
function recipeById_(id) {
  if (!recipeCache_) {
    recipeCache_ = {};
    readJsonCol_('Recipes').forEach(function (r) { if (r && r.id) recipeCache_[r.id] = r; });
  }
  return recipeCache_[id] || null;
}
function recipeName_(id) { var r = recipeById_(id); return r ? r.name : ''; }
function recipeSummary_(id) {
  var r = recipeById_(id);
  if (!r) return '';
  var ings = (r.ingredients || []).map(function (i) { return '- ' + i.item; }).join('\n');
  return r.name + (ings ? '\n\nIngredients:\n' + ings : '');
}

/* ================= Evening plans from your own calendars ================= */
// Reads the default calendar plus any calendars named in the DINNER_CALENDARS script property
// (comma-separated, default "L+J"). Returns only events that overlap 4 PM to 10 PM, so work
// meetings during the day never reach the app. Never reads the Meals calendar.
var DINNER_RX_ = /dinner|supper|restaurant|reservation|resy|opentable|tock|date night|steakhouse|sushi|pizza|tacos|bistro|grill|brewery|out to eat|happy hour/i;
function eveningPlans_(p) {
  var tz = Session.getScriptTimeZone();
  var from = dateFromIso_(p.from), to = dateFromIso_(p.to);
  to.setDate(to.getDate() + 1);
  if ((to - from) / 864e5 > 31) return { error: 'Range too long' };
  var names = String(prop_('DINNER_CALENDARS') || 'L+J').split(',').map(function (x) { return x.trim(); }).filter(String);
  var cals = [CalendarApp.getDefaultCalendar()];
  names.forEach(function (n) { CalendarApp.getCalendarsByName(n).forEach(function (c) { cals.push(c); }); });
  var mealsId = prop_('MEALS_CAL_ID');
  var seen = {}, out = [];
  cals.forEach(function (cal) {
    if (!cal || cal.getId() === mealsId) return;
    cal.getEvents(from, to).forEach(function (ev) {
      if (ev.isAllDayEvent()) return;
      var st = ev.getStartTime(), en = ev.getEndTime();
      var day = Utilities.formatDate(st, tz, 'yyyy-MM-dd');
      var startH = +Utilities.formatDate(st, tz, 'H') + (+Utilities.formatDate(st, tz, 'm')) / 60;
      var endH = Utilities.formatDate(en, tz, 'yyyy-MM-dd') > day ? 24 : +Utilities.formatDate(en, tz, 'H') + (+Utilities.formatDate(en, tz, 'm')) / 60;
      if (endH <= 16 || startH >= 22) return;
      var title = ev.getTitle() || '(busy)';
      var k = day + '|' + title + '|' + startH;
      if (seen[k]) return; seen[k] = 1;
      out.push({ date: day, time: Utilities.formatDate(st, tz, 'h:mm a'), title: title.slice(0, 80),
        location: String(ev.getLocation() || '').slice(0, 80), looksLikeDinner: DINNER_RX_.test(title + ' ' + ev.getLocation()) });
    });
  });
  out.sort(function (a, b) { return a.date === b.date ? (a.time < b.time ? -1 : 1) : (a.date < b.date ? -1 : 1); });
  return { ok: true, events: out };
}

/* ================= Google Calendar ================= */

function mealsCal_() {
  var props = PropertiesService.getScriptProperties();
  var id = props.getProperty('MEALS_CAL_ID');
  var cal = id ? CalendarApp.getCalendarById(id) : null;
  if (!cal) {
    var found = CalendarApp.getCalendarsByName(MEALS_CAL_NAME);
    cal = found.length ? found[0] : CalendarApp.createCalendar(MEALS_CAL_NAME);
    props.setProperty('MEALS_CAL_ID', cal.getId());
  }
  return cal;
}

// Column 4 holds either one event id (dinners) or a JSON array of ids (prep lunches).
function eventIds_(v) {
  v = String(v || '');
  if (!v) return [];
  if (v.charAt(0) === '[') { try { return JSON.parse(v); } catch (e) { return []; } }
  return [v];
}

function upsertEvent_(cal, id, isoDate, title, desc) {
  var ev = null;
  if (id) { try { ev = cal.getEventById(id); } catch (e) { ev = null; } }
  var day = dateFromIso_(isoDate);
  if (ev) {
    if (ev.getTitle() !== title) ev.setTitle(title);
    if (ev.getDescription() !== (desc || '')) ev.setDescription(desc || '');
    if (ev.isAllDayEvent()) {
      if (keyStr_(ev.getAllDayStartDate()) !== isoDate) ev.setAllDayDate(day);
    } else {
      // Someone gave this event a time in Google Calendar: keep the time, only move the day if the plan moved.
      var start = ev.getStartTime(), end = ev.getEndTime();
      var shift = Math.round((day - dateFromIso_(keyStr_(start))) / 864e5);
      if (shift) ev.setTime(new Date(start.getTime() + shift * 864e5), new Date(end.getTime() + shift * 864e5));
    }
    return ev.getId();
  }
  return cal.createAllDayEvent(title, day, { description: desc || '' }).getId();
}

function deleteEventById_(cal, id) {
  try { var ev = cal.getEventById(id); if (ev) ev.deleteEvent(); } catch (e) { /* already gone */ }
}

// Create or update the single all-day event tied to a sheet row (dinners).
function syncEvent_(sheetName, row, isoDate, title, desc) {
  try {
    var cell = sheet_(sheetName).getRange(row, 4);
    var cal = mealsCal_();
    var old = eventIds_(cell.getValue());
    var id = upsertEvent_(cal, old[0], isoDate, title, desc);
    old.slice(1).forEach(function (x) { deleteEventById_(cal, x); });
    cell.setValue(id);
    return 'ok';
  } catch (err) {
    return 'error: ' + String(err);
  }
}

function clearEvent_(sheetName, row) {
  try {
    var cell = sheet_(sheetName).getRange(row, 4);
    var old = eventIds_(cell.getValue());
    if (!old.length) return 'none';
    var cal = mealsCal_();
    old.forEach(function (id) { deleteEventById_(cal, id); });
    cell.setValue('');
    return 'cleared';
  } catch (err) {
    return 'error: ' + String(err);
  }
}

function dateFromIso_(iso) {
  var p = String(iso).split('-');
  return new Date(+p[0], +p[1] - 1, +p[2]);
}
function addDays_(iso, n) {
  var d = dateFromIso_(iso);
  d.setDate(d.getDate() + n);
  return Utilities.formatDate(d, Session.getScriptTimeZone(), 'yyyy-MM-dd');
}

// Run once from the editor after pasting v2: grants calendar access,
// creates the "Meals" calendar, and adds the Dinners tab.
function authorizeCalendar() {
  setup();
  var cal = mealsCal_();
  return 'Meals calendar ready: ' + cal.getName();
}

// Run once from the editor: asks for the "connect to an external service" permission that
// recipe ideas need, and checks that ANTHROPIC_API_KEY works. Then deploy a new version.
function authorizeRecipeIdeas() {
  var key = prop_('ANTHROPIC_API_KEY');
  if (!key) return 'Add ANTHROPIC_API_KEY under Project Settings > Script properties first.';
  var text = callClaude_(key, 'Reply with the single word: ready');
  var msg = 'Recipe ideas ready. Model replied: ' + text.trim().slice(0, 40);
  Logger.log(msg);
  return msg;
}

// Run from the editor to try one dinner idea end to end and see the result in the log.
function testRecipeIdea() {
  var out = generateRecipe_({ meal: 'dinner', protein: 'chicken', notes: '' });
  var msg = out.recipe
    ? 'OK: ' + out.recipe.name + ' (test copy removed)'
    : 'Failed: ' + out.error + ' | last raw reply: ' + (prop_('LAST_RECIPE_RAW') || 'none');
  if (out.recipe) remove_('Recipes', out.recipe.id);
  Logger.log(msg); // the editor only shows logged lines, not return values
  return msg;
}

// Optional: push every saved dinner and upcoming prep week to the calendar.
function syncAllToCalendar() {
  var today = Utilities.formatDate(new Date(), Session.getScriptTimeZone(), 'yyyy-MM-dd');
  var n = 0;
  readJsonCol_('Dinners').forEach(function (d) { if (d.date >= today) { saveDinner_(d); n++; } });
  readJsonCol_('WeeklyPlans').forEach(function (p) { if (p.weekOf >= addDays_(today, -6)) { savePlan_(p); n++; } });
  return 'synced ' + n;
}

/* ================= AI recipe ideas (Anthropic API) ================= */

var STEP_RULES_ = 'Steps: 6 to 10 steps written for a home cook following along at the stove. Each step names the pan or tool, the heat level or oven temperature, the time, and how to tell it is done (color, texture, internal temperature for meat: 165F chicken, 145F pork, 145F fish, 130-135F medium beef). Include prep (what to chop and how) as the first step, say when to start the rice or pasta so things finish together, and end with how to portion and store it (for meal prep) or how to serve it. Plain sentences, no headings, no numbering inside the text.';

var SECTIONS_ = ['produce', 'bakery', 'meat-seafood', 'dairy-eggs', 'grains-pasta', 'canned-dry', 'condiments-spices', 'frozen', 'other'];

// Words that must never appear in an ingredient. "corn" is matched as a whole word so cornstarch is fine.
var BANNED_ = [/\bturkey\b/i, /jalape/i, /habanero/i, /serrano/i, /chipotle/i, /cayenne/i, /chil(i|e) (flake|powder|oil|crisp)/i,
  /red pepper flake/i, /sriracha/i, /gochujang/i, /hot sauce/i, /\bsesame\b/i, /peanut/i, /almond/i, /walnut/i, /pecan/i,
  /cashew/i, /pistachio/i, /hazelnut/i, /pine nut/i, /\bchia\b/i, /\bflax/i, /poppy/i, /sunflower seed/i, /pumpkin seed/i,
  /\bpepitas?\b/i, /\bcorn\b(?!starch| starch)/i, /popcorn/i, /edamame/i];

function generateRecipe_(p) {
  var key = prop_('ANTHROPIC_API_KEY');
  if (!key) return { error: 'No ANTHROPIC_API_KEY in Script properties.' };
  var prefs = readJsonCol_('Prefs')[0] || {};
  var meal = p.meal === 'prep' ? 'prep' : 'dinner';
  var existing = readJsonCol_('Recipes').filter(function (r) { return r.status !== 'retired'; })
    .map(function (r) { return r.name; });
  var prompt = recipePrompt_(meal, p, prefs, existing);
  var recipe = null, problem = '';
  for (var attempt = 0; attempt < 2 && !recipe; attempt++) {
    var got = callClaudeRecipe_(key, prompt + (problem ? '\n\nYour last answer was rejected: ' + problem + ' Fix that and answer again.' : ''));
    var parsed = typeof got === 'object' ? normalizeRecipe_(got) : null;
    if (!parsed) {
      if (typeof got === 'object') PropertiesService.getScriptProperties().setProperty('LAST_RECIPE_RAW', JSON.stringify(got).slice(0, 2000));
      problem = 'it was missing a name, ingredients, or steps.'; continue;
    }
    var bad = bannedIn_(parsed);
    if (bad.length) { problem = 'it used banned ingredients (' + bad.join(', ') + ').'; continue; }
    if (meal === 'prep') {
      var m = parsed.macrosPerServing || {};
      var floorP = ((prefs.macroTargets || {}).perServing || {}).protein_g_min || 50;
      var floorF = ((prefs.macroTargets || {}).perServing || {}).fiber_g_min || 8;
      if ((m.protein_g || 0) < floorP || (m.fiber_g || 0) < floorF) {
        problem = 'it is under the per-serving floor of ' + floorP + 'g protein and ' + floorF + 'g fiber.'; continue;
      }
    }
    recipe = parsed;
  }
  if (!recipe) return { error: 'Could not get a recipe that fits the rules (' + problem + ') Try again or loosen the notes.' };
  recipe.id = 'g' + new Date().getTime();
  recipe.meal = meal;
  recipe.status = 'suggested';
  recipe.source = 'claude-generated';
  recipe.ratings = {};
  recipe.macrosPerServing = recipe.macrosPerServing || {};
  recipe.macrosPerServing.estimated = true;
  if (meal === 'prep') { recipe.holdsDays = recipe.holdsDays || 4; recipe.timesPrepped = 0; recipe.lastPrepped = null; }
  var lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try { upsert_('Recipes', recipe.id, recipeRow_(recipe)); }
  finally { lock.releaseLock(); }
  return { ok: true, recipe: recipe };
}

// Rewrites one recipe's steps with real detail and saves them to that recipe. The short
// original steps are kept as stepsShort so nothing is lost.
var STEPS_TOOL_ = {
  name: 'save_steps',
  description: 'Save the detailed steps.',
  input_schema: { type: 'object', properties: { steps: { type: 'array', items: { type: 'string' } } }, required: ['steps'] }
};
function detailSteps_(p) {
  var key = prop_('ANTHROPIC_API_KEY');
  if (!key) return { error: 'No ANTHROPIC_API_KEY in Script properties.' };
  var r = readJsonCol_('Recipes').filter(function (x) { return x.id === p.id; })[0];
  if (!r) return { error: 'Recipe not found: ' + p.id };
  var prefs = readJsonCol_('Prefs')[0] || {};
  var out = anthropic_(key, detailRequest_(r, prefs));
  var block = (out.content || []).filter(function (c) { return c.type === 'tool_use'; })[0];
  var res = applyDetailedSteps_(r, block && block.input && block.input.steps);
  if (res.error) return res;
  var lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try { upsert_('Recipes', r.id, recipeRow_(r)); }
  finally { lock.releaseLock(); }
  return { ok: true, recipe: r };
}

function detailRequest_(r, prefs) {
  var avoid = ((prefs.avoid || {}).hard || []).join('; ');
  var prompt = [
    'Rewrite the cooking steps for this recipe so a home cook can follow them without guessing. Keep the same ingredients and quantities; do not add new ingredients.',
    r.meal === 'dinner' ? 'It is a dinner for 2, cooked and eaten the same night.' : 'It is a 4-serving meal prep batch eaten as lunches over the next ' + (r.holdsDays || 4) + ' days.',
    avoid ? 'Never suggest these, even as options: ' + avoid + '.' : '',
    STEP_RULES_,
    'Save the steps with the save_steps tool.',
    '', 'Recipe: ' + r.name,
    'Ingredients: ' + (r.ingredients || []).map(function (i) { return i.qty + ' ' + i.unit + ' ' + i.item + (i.prepNote ? ' (' + i.prepNote + ')' : ''); }).join('; '),
    'Current steps: ' + (r.steps || []).join(' / ')
  ].filter(String).join('\n');
  return { model: model_(), max_tokens: 3000, tools: [STEPS_TOOL_], tool_choice: { type: 'auto' }, messages: [{ role: 'user', content: prompt }] };
}

// Checks the new steps and puts them on the recipe object (caller saves it). Returns {ok} or {error}.
function applyDetailedSteps_(r, steps) {
  if (typeof steps === 'string') { try { steps = JSON.parse(steps); } catch (e) { steps = steps.split(/\n+/); } }
  if (!Array.isArray(steps) || steps.length < 3) return { error: 'Could not get detailed steps. Try again.' };
  steps = steps.map(function (x) { return String(x).replace(/^\s*\d+[.)]\s*/, '').slice(0, 600); }).filter(String).slice(0, 14);
  var hay = steps.join(' | ').replace(/\b(no|not|without|skip|avoid|instead of)\b[^,;|.()]*/gi, ' ');
  var bad = BANNED_.filter(function (re) { return re.test(hay); });
  if (bad.length) return { error: 'The rewrite mentioned an ingredient on your avoid list, so it was not saved. Try again.' };
  if (!r.stepsShort) r.stepsShort = r.steps;
  r.steps = steps;
  r.stepsDetailed = true;
  return { ok: true };
}

/* ---- Detailed steps for every recipe, via the Anthropic Message Batches API ----
 * Run detailAllStart() once: it sends every recipe that lacks detailed steps as one batch
 * (half the normal price). Batches usually finish within an hour. Then run detailAllFinish():
 * it saves the results and reports how many were done. Running Finish early just says "still working". */
function detailAllStart() {
  var key = prop_('ANTHROPIC_API_KEY');
  if (!key) { Logger.log('No ANTHROPIC_API_KEY'); return; }
  var prefs = readJsonCol_('Prefs')[0] || {};
  var todo = readJsonCol_('Recipes').filter(function (r) { return r.status !== 'retired' && !r.stepsDetailed && /^[A-Za-z0-9_-]{1,64}$/.test(r.id); });
  if (!todo.length) { Logger.log('Every recipe already has detailed steps.'); return; }
  var res = UrlFetchApp.fetch('https://api.anthropic.com/v1/messages/batches', {
    method: 'post', contentType: 'application/json', muteHttpExceptions: true,
    headers: { 'x-api-key': key, 'anthropic-version': '2023-06-01' },
    payload: JSON.stringify({ requests: todo.map(function (r) { return { custom_id: r.id, params: detailRequest_(r, prefs) }; }) })
  });
  var body = JSON.parse(res.getContentText() || '{}');
  if (res.getResponseCode() !== 200) { Logger.log('Batch not started: ' + res.getResponseCode() + ' ' + ((body.error && body.error.message) || '')); return; }
  PropertiesService.getScriptProperties().setProperty('DETAIL_BATCH_ID', body.id);
  Logger.log('Started batch ' + body.id + ' for ' + todo.length + ' recipes. Run detailAllFinish() in a while.');
}

function detailAllFinish() {
  var key = prop_('ANTHROPIC_API_KEY');
  var id = prop_('DETAIL_BATCH_ID');
  if (!id) { Logger.log('No batch running. Run detailAllStart() first.'); return; }
  var hdr = { 'x-api-key': key, 'anthropic-version': '2023-06-01' };
  var info = JSON.parse(UrlFetchApp.fetch('https://api.anthropic.com/v1/messages/batches/' + id, { headers: hdr, muteHttpExceptions: true }).getContentText() || '{}');
  if (info.processing_status !== 'ended') {
    var c = info.request_counts || {};
    Logger.log('Still working: ' + (c.succeeded || 0) + ' done, ' + (c.processing || 0) + ' to go. Try again later.');
    return;
  }
  var lines = UrlFetchApp.fetch(info.results_url, { headers: hdr, muteHttpExceptions: true }).getContentText().split('\n');
  var byId = {};
  readJsonCol_('Recipes').forEach(function (r) { byId[r.id] = r; });
  var saved = 0, failed = [];
  var lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try {
    lines.forEach(function (line) {
      if (!line.trim()) return;
      var item; try { item = JSON.parse(line); } catch (e) { return; }
      var r = byId[item.custom_id];
      if (!r || r.stepsDetailed) return;
      var msg = item.result && item.result.type === 'succeeded' ? item.result.message : null;
      var block = msg && (msg.content || []).filter(function (c) { return c.type === 'tool_use'; })[0];
      var res = applyDetailedSteps_(r, block && block.input && block.input.steps);
      if (res.ok) { upsert_('Recipes', r.id, recipeRow_(r)); saved++; } else failed.push(r.name);
    });
  } finally { lock.releaseLock(); }
  PropertiesService.getScriptProperties().deleteProperty('DETAIL_BATCH_ID');
  Logger.log('Saved detailed steps for ' + saved + ' recipes.' + (failed.length ? ' Skipped ' + failed.length + ' (tap the button on those to retry): ' + failed.join('; ') : ''));
}

// Editor helper: detail several recipes at once, e.g. this week's prep.
function detailThisWeek() {
  var plans = readJsonCol_('WeeklyPlans').sort(function (a, b) { return a.weekOf < b.weekOf ? 1 : -1; });
  var ids = (plans[0] && plans[0].recipeIds) || [];
  var msgs = ids.map(function (id) { var o = detailSteps_({ id: id }); return id + ': ' + (o.ok ? o.recipe.steps.length + ' steps saved' : o.error); });
  Logger.log(msgs.join(' | '));
  return msgs.join(' | ');
}

function recipePrompt_(meal, p, prefs, existing) {
  var avoid = ((prefs.avoid || {}).hard || ['turkey', 'spicy', 'nuts', 'seeds', 'corn', 'tough skins']).join('; ');
  var floor = (prefs.macroTargets || {}).perServing || { protein_g_min: 50, fiber_g_min: 8 };
  var lines = [
    'You write recipes for a two-adult household. Write ONE recipe and save it by calling the save_recipe tool. Do not write the recipe as text; the tool call is the only answer.',
    '',
    meal === 'prep'
      ? 'Type: weekly meal prep lunch. 4 servings, cooked once and eaten over 4 days, so it must reheat well on day 4. Every serving needs at least ' + floor.protein_g_min + 'g protein and ' + floor.fiber_g_min + 'g fiber. Carb base: rice, pasta, or potatoes.'
      : 'Type: weeknight dinner for 2, cooked fresh, ideally 40 minutes or less, using ingredients a regular grocery store carries.',
    p.protein && p.protein !== 'any' ? 'Main protein: ' + p.protein + '.' : 'Any main protein except turkey.',
    p.notes ? 'Requests: ' + String(p.notes).slice(0, 300) : '',
    'Hard avoids (never include, not even as a garnish or option): ' + avoid + '. No chili heat of any kind. No sesame, no seeded breads or buns, no whole corn or corn tortillas, no unpeeled tomato chunks or pepper skins.',
    existing.length ? 'Do not repeat or lightly rename any of these existing recipes: ' + existing.slice(0, 80).join('; ') + '.' : '',
    '',
    'Tags: 2 to 5 lowercase words, include the protein. Category is the grocery store section.',
    'Quantities are for the whole batch. Use whole numbers or simple decimals. Macros are per serving.',
    STEP_RULES_
  ];
  return lines.filter(function (l) { return l !== null; }).join('\n');
}

// The recipe comes back through a forced tool call, so the API hands us an object that already
// matches the schema instead of prose we have to dig JSON out of.
var RECIPE_TOOL_ = {
  name: 'save_recipe',
  description: 'Save the recipe you wrote.',
  input_schema: {
    type: 'object',
    properties: {
      name: { type: 'string' },
      servingsPerBatch: { type: 'number' },
      minutes: { type: 'number' },
      tags: { type: 'array', items: { type: 'string' } },
      ingredients: { type: 'array', items: { type: 'object', properties: {
        qty: { type: 'number' }, unit: { type: 'string' }, item: { type: 'string' },
        category: { type: 'string', enum: SECTIONS_ }, prepNote: { type: 'string' } },
        required: ['qty', 'unit', 'item', 'category'] } },
      steps: { type: 'array', items: { type: 'string' } },
      macrosPerServing: { type: 'object', properties: {
        protein_g: { type: 'number' }, fiber_g: { type: 'number' }, calories: { type: 'number' } },
        required: ['protein_g', 'fiber_g', 'calories'] },
      notes: { type: 'string' }
    },
    required: ['name', 'servingsPerBatch', 'minutes', 'tags', 'ingredients', 'steps', 'macrosPerServing']
  }
};

function anthropic_(key, body) {
  var res = UrlFetchApp.fetch('https://api.anthropic.com/v1/messages', {
    method: 'post',
    contentType: 'application/json',
    headers: { 'x-api-key': key, 'anthropic-version': '2023-06-01' },
    payload: JSON.stringify(body),
    muteHttpExceptions: true
  });
  var code = res.getResponseCode();
  var out = JSON.parse(res.getContentText() || '{}');
  if (code !== 200) throw new Error('Anthropic API ' + code + ': ' + ((out.error && out.error.message) || 'request failed'));
  return out;
}

function model_() { return prop_('ANTHROPIC_MODEL') || 'claude-sonnet-5-5'; }

// Plain text reply (used by the setup check).
function callClaude_(key, prompt) {
  var out = anthropic_(key, { model: model_(), max_tokens: 200, messages: [{ role: 'user', content: prompt }] });
  return (out.content || []).filter(function (c) { return c.type === 'text'; }).map(function (c) { return c.text; }).join('');
}

// Returns the recipe object, or a string describing what came back instead.
function callClaudeRecipe_(key, prompt) {
  var out = anthropic_(key, {
    model: model_(),
    max_tokens: 4000,
    tools: [RECIPE_TOOL_],
    // Newer models reject a forced tool choice, so the tool is offered and the prompt asks for it.
    tool_choice: { type: 'auto' },
    messages: [{ role: 'user', content: prompt }]
  });
  var block = (out.content || []).filter(function (c) { return c.type === 'tool_use'; })[0];
  if (block && block.input) return block.input;
  // Fallback: the model answered in text. Accept it if the text holds the recipe as JSON.
  var text = (out.content || []).filter(function (c) { return c.type === 'text'; }).map(function (c) { return c.text; }).join('');
  var fromText = parseRecipeJson_(text);
  if (fromText) return fromText;
  var desc = 'stop_reason=' + out.stop_reason + ' content=' + JSON.stringify(out.content || []).slice(0, 400);
  PropertiesService.getScriptProperties().setProperty('LAST_RECIPE_RAW', desc);
  return desc;
}

function parseRecipeJson_(text) {
  var a = String(text || '').indexOf('{'), b = String(text || '').lastIndexOf('}');
  if (a < 0 || b <= a) return null;
  try { return normalizeRecipe_(JSON.parse(text.slice(a, b + 1))); } catch (e) { return null; }
}

function normalizeRecipe_(r) {
  // Some replies send arrays as JSON strings; accept those too.
  ['ingredients', 'steps', 'tags'].forEach(function (k) {
    if (r && typeof r[k] === 'string') { try { r[k] = JSON.parse(r[k]); } catch (e) { r[k] = k === 'steps' ? r[k].split(/\n+/) : []; } }
  });
  if (r && typeof r.macrosPerServing === 'string') { try { r.macrosPerServing = JSON.parse(r.macrosPerServing); } catch (e) { r.macrosPerServing = {}; } }
  if (!r || !r.name || !Array.isArray(r.ingredients) || !r.ingredients.length || !Array.isArray(r.steps)) return null;
  r.name = String(r.name).slice(0, 90);
  r.tags = (Array.isArray(r.tags) ? r.tags : []).map(function (t) { return String(t).toLowerCase().slice(0, 24); }).slice(0, 6);
  r.ingredients = r.ingredients.slice(0, 20).map(function (i) {
    return {
      qty: Number(i.qty) || 1, unit: String(i.unit || 'whole').slice(0, 12), item: String(i.item || '').slice(0, 80),
      category: SECTIONS_.indexOf(i.category) >= 0 ? i.category : 'other', prepNote: String(i.prepNote || '').slice(0, 60)
    };
  }).filter(function (i) { return i.item; });
  r.steps = r.steps.slice(0, 8).map(function (s) { return String(s).slice(0, 240); });
  r.servingsPerBatch = Number(r.servingsPerBatch) || 2;
  r.minutes = Number(r.minutes) || null;
  r.notes = String(r.notes || '').slice(0, 200);
  var m = r.macrosPerServing || {};
  r.macrosPerServing = { protein_g: Math.round(Number(m.protein_g) || 0) || null, fiber_g: Math.round(Number(m.fiber_g) || 0) || null, calories: Math.round(Number(m.calories) || 0) || null };
  return r;
}

function bannedIn_(r) {
  var hay = (r.ingredients || []).map(function (i) { return i.item + ' ' + i.prepNote; })
    .concat([r.name]).join(' | ')
    // Ignore negated mentions such as "no sesame seeds" or "not corn tortillas".
    .replace(/\b(no|not|without|skip|avoid|instead of)\b[^,;|.()]*/gi, ' ');
  var hits = [];
  BANNED_.forEach(function (re) { var m = hay.match(re); if (m) hits.push(m[0]); });
  return hits;
}

/* ================= Seed / maintenance ================= */

function seedAll_(p) {
  var existing = readJsonCol_('Recipes');
  // Never overwrite a Sheet that already has recipes. New recipes go in with importSeedRecipes (add-only).
  if (existing.length > 0) {
    return { error: 'The Sheet already has recipes, so seeding is turned off to protect them.' };
  }
  setup();
  ['Recipes', 'WeeklyPlans', 'Dinners', 'Prefs'].forEach(clearData_);
  var recipes = (p.recipes && p.recipes.recipes) || p.recipes || [];
  var shR = sheet_('Recipes');
  recipes.forEach(function (r) { shR.appendRow(recipeRow_(r)); });
  var plans = (p.plans && p.plans.weeks) || p.plans || [];
  var shP = sheet_('WeeklyPlans');
  plans.forEach(function (w) { shP.appendRow([w.weekOf, JSON.stringify(w), now_()]); });
  var dinners = p.dinners || [];
  var shD = sheet_('Dinners');
  dinners.forEach(function (d) { if (d && d.date) shD.appendRow([d.date, JSON.stringify(d), now_()]); });
  if (p.prefs) upsert_('Prefs', 'prefs', ['prefs', JSON.stringify(p.prefs), now_()]);
  return { ok: true, seeded: { recipes: recipes.length, plans: plans.length, dinners: dinners.length, prefs: !!p.prefs } };
}

function clearData_(name) {
  var sh = sheet_(name);
  if (sh.getLastRow() > 1) sh.deleteRows(2, sh.getLastRow() - 1);
}

function now_() { return new Date().toISOString(); }

function json_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}

// Add-only recipe import. Reads a recipe file and appends rows for recipes whose id AND name
// are not already in the Recipes tab. Never edits or removes an existing row, plan, or dinner.
var SEED_URL = 'https://jimbodini19.github.io/meal-prep/seed/recipes-2026-11.json';
function importSeedRecipes() {
  var res = UrlFetchApp.fetch(SEED_URL, { muteHttpExceptions: true });
  if (res.getResponseCode() !== 200) { Logger.log('Could not load ' + SEED_URL + ' (HTTP ' + res.getResponseCode() + ')'); return; }
  var list = JSON.parse(res.getContentText()).recipes || [];
  var lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try {
    var ids = {}, names = {};
    readJsonCol_('Recipes').forEach(function (r) { ids[r.id] = 1; names[String(r.name).toLowerCase()] = 1; });
    var rows = list.filter(function (r) { return r && r.id && !ids[r.id] && !names[String(r.name).toLowerCase()]; }).map(recipeRow_);
    if (rows.length) {
      var sh = sheet_('Recipes');
      sh.getRange(sh.getLastRow() + 1, 1, rows.length, rows[0].length).setValues(rows);
    }
    var msg = 'Added ' + rows.length + ' new recipes; skipped ' + (list.length - rows.length) + ' already in the Sheet. Nothing existing was changed.';
    Logger.log(msg);
    return msg;
  } finally {
    lock.releaseLock();
  }
}
