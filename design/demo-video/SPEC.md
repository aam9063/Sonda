# Sonda demo: spec

- Film: 55 s, 1920x1080, 30 fps, silent (no voice by request; no music source configured).
- Spine: one claim, "pytest test file tests/test_users.py", travels from scan to radar to evidence, goes stale, then a mission changes the same users module.
- Look: the product's own light UI (#f4f7f6 ground, #00a896 accent, amber #f59e0b for stale and inferred), Inter + JetBrains Mono; end card on the brand dark #0a0908.
- Real sources: terminal text is the real output of `sonda scan` and `sonda verify` on testdata/fixture-shop (verify run after editing tests/test_users.py: fresh 7, stale 1). Labels come from ui/src/i18n/en.json. Radar, evidence and trace panels are rebuilt from design/1.png-4.png.
- Illustrative: the mission run (intent and behaviour-diff verdicts) is labelled "Illustrative run on fixture-shop" on screen.

| Scene | Time | Beat |
|---|---|---|
| hook | 0-6 | `sonda scan` prints the real table, the confirmed row lights up |
| radar | 6-15 | the radar draws ring by ring, lands on the real screenshot, the cursor clicks a node, iris |
| evidence | 15-28 | the claim with its anchor; an edit; `sonda verify` says stale: 1; Fresh flips to Stale |
| trace | 28-37 | flight trace, the inferred hop dashed amber |
| mission | 37-49 | Ctrl K, mission steps, the net passes, a person approves, behaviour diff, receipt |
| endcard | 49-55 | Sonda lockup, `uv tool install sonda-cli` |
