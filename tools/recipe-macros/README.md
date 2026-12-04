# Recipe macro tools (Dec 2026)

Used to hit 50g protein, 8g fiber and 500-700 cal per portion on every lunch/dinner.

- `nutri.py`: keyword nutrition table (per 100 g) and unit weights; `macros(recipe)` returns per-portion estimates.
- `adjust.py`: rules that scale protein, add fiber (red lentils in rice, chickpea pasta, extra veg, beans), and trim fat/sugar/carbs; also writes the "Bigger portion for Jimmy" text.
- `run_adjust.py`: builds `seed/macro-fix-2026-12.json` (library patches) and the adjusted `seed/household-2026-12.json`.

The app applies these on sync (`applyMacroFix`), queuing saves one at a time. Paths in the scripts point at a scratch folder; adjust before re-running.
