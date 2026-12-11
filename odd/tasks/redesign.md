# Rediseño de la UI (dashboard, Inter, verde)

Feature document para el rediseño visual pedido por Albert. Los `## Specs` citan sus palabras
verbatim.

## Specs

### S1 Dirección visual

otro diseño tipo dashboard, letra Inter y diseño mas moderno.

### S2 Colores

en el light el blanco y el verde este `00a896` y en dark pues con ese verde tambien.

### S3 Colores del modo oscuro

el dark mode el fondo alternar entre `0a0908` `22333b` y el verde que te he pasado y las letras de
color blanco.

## Tasks

| ID | Spec | Route | Commit | State |
|---|---|---|---|---|
| T1 | S1 S2 S3 | feat/redesign, delegated writer | pending | done: Inter self-hosteada, acento `#00a896`, dashboard, fondo oscuro `#0a0908`/`#22333b` y texto blanco |

## Log

### L1

La petición de Albert, verbatim:

> ya esta todo en main. Vas a modificar cosas, no quiero que este en rioplatense en castellano sino
> de españa sin voseo. Luego quiero otro diseño tipo dashboard, letra Inter y diseño mas moderno y
> de color pues en el light el blanco y el verde este 00a896 y en dark pues con ese verde tambien.

### L2

T1 implemented by the delegated writer. Inter is self-hosted (`@fontsource-variable/inter`), the
accent is `#00a896` with a `sonda-green-*` scale, the dark shell alternates `#0a0908` (background)
and `#22333b` (cards) with white text, and `App.tsx` is now a dashboard (top bar + counters + card
main area + panel rail). Every feature keeps its testids, shortcuts and i18n parity (five new
counter keys in both locales). Checks: `pnpm -C ui typecheck` clean, `pnpm -C ui lint` clean,
`pnpm -C ui test` 153 passed. Pixel-level proportions are not browser-verified yet.
