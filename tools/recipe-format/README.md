# Recipe format (Dec 2026)

Short-step rewrite source. Each dsl/*.txt block: `@id t=total p=prep eq=equipment`, then steps (`Title: text`), plus `tip:`, `store:`, `note:`, `g: Group idx-range` (household ingredient groups), `x: idx item|note|opt[|qty|unit]` or `x: idx DEL`, `+: qty|unit|item|note|category|group`. `compile.py` builds seed/format-2026-12.json (bump rev to re-apply).
