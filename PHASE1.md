# Phase 1: League rankings and mock draft

Open Power Rankings in the navigation to compare teams. The default total combines starters, bench/IR/taxi depth and 2027–2029 picks. Sorting by starters also switches the positional matrix to starter values. Other sort options retain full-roster positional values. Age filters use value-weighted ages where available.

## Valuation assumptions

- Imported positive KTC values take precedence. Without one, the app estimates a position-specific value using starter/depth status and age when available. These are provisional estimates and can produce ties. Unresolved IDs are excluded and counted above the table.
- Added rookies use the custom board rank. Picks use round values of 6,500, 3,200 and 1,600, adjusted for known 2027 slots and discounted 15% per future year. Unknown slots use the round midpoint.
- Tiers use relative starter, depth and pick ranks, with age thresholds where known. The rules live in `js/valuation.js` and can be tuned as values improve. Weighted age includes only players with an available age.
- Sleeper sync retrieves ages along with player names. Imported KTC values are retained. Syncing does not clear custom lineups.

## Mock draft

Best player available follows the custom 2027 board. Need-weighted mode gives an 8% bonus to positions ranked in the bottom two by roster value, plus random variation of up to 2%. Each pick updates the owning team's positional values before the next selection. Traded picks use the current owner.

## Local checks

Run `node --test tests/valuation.test.cjs` from the repository root. To preview the site, serve the repository with a local HTTP server, for example `python -m http.server 8000`, then open `http://localhost:8000`.
