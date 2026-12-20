# CFBD identity review dispositions

Review date: 2026-12-19  
Scope: 21 multi-candidate / manual-override prospects examined in the local CFBD raw-source audit for the 2015–2025 offensive draft cohort.

## Interpretation and safeguards

This is a research disposition log, not an identity-verification registry. CFBD candidate IDs remain unverified unless independently confirmed. The preferred IDs below are the best-supported records for research and feature inspection; they must not be represented as formally verified identities.

The review compared local CFBD season-stat, usage, and roster snapshots. A roster-only record is evidence of a roster entry, not evidence of statistical production. Missing production remains missing; do not infer zero production from roster presence. Do not combine candidate-ID statistics unless the source records are shown to represent distinct, additive player records.

## Disposition summary

- 16 prospects have a materially stronger candidate ID based on school, position, name continuity, and/or observed stats and usage.
- Joe Williams received an additional targeted raw-source comparison. ID `3912576` contains the full observed Utah 2015–2016 production and usage. ID `4066045` has matching Utah roster entries and a partial 2016 rushing line (34 carries, 179 yards, 1 TD), but no usage record. Use `3912576` as the primary research candidate and exclude `4066045` from aggregation to avoid double-counting or blending an unexplained partial record. This is an aggregation disposition, not proof of the underlying CFBD ID semantics.
- Five prospects remain unresolved because the competing IDs have materially indistinguishable roster-only evidence or no decisive production evidence.
- No disposition in this document sets `cfbd_verified_player_id`.

## Evidence-led primary candidates

| Prospect | Draft year | Primary research candidate | Other candidate ID(s) | Observed basis / disposition |
|---|---:|---:|---|---|
| Dorial Green-Beckham | 2015 | `531380` | `-1027499` | Missouri stats and usage (2012–2013); Oklahoma candidate is roster-only. Transfer continuity is plausible, but retain as an unverified multi-ID case. |
| David Morgan | 2016 | `517815` | `-1039748` | UTSA stats and usage (2013–2015); alternate candidate is roster-only. |
| Joe Williams | 2017 | `3912576` | `4066045` | Primary ID has Utah stats and usage in 2015–2016. Secondary ID has only a partial 2016 rushing line plus roster records; exclude secondary ID from aggregation. |
| Zay Jones | 2017 | `552940` | `4044154` | East Carolina stats (2013–2016) and usage (2016); alternate candidate is roster-only. |
| D'Onta Foreman | 2017 | `3125116` | `-1034740` | Texas stats and usage (2014–2016); alternate candidate is roster-only. |
| D.J. Moore | 2018 | `3915416` | `-1018728` | Maryland stats and usage (2015–2017); alternate candidate is roster-only. |
| DJ Chark | 2018 | `559613` | `-1016492` | LSU stats and usage (2015–2017); alternate candidate is roster-only. |
| Benny Snell Jr. | 2019 | `4035072` | `-1016080`, `4054053` | Kentucky stats and usage (2016–2018); alternate candidates are roster-only. |
| Kerrith Whyte Jr. | 2019 | `3919104` | `-1010113` | FAU stats and usage (2016–2018); alternate candidate is roster-only. |
| Nate Stanley | 2020 | `4036149` | `-1014218` | Iowa stats and usage (2016–2019); stats use Nathan Stanley while roster records use Nate Stanley. Alternate candidate is roster-only. |
| Lynn Bowden Jr. | 2020 | `4259979` | `-1016064`, `-1016089` | Kentucky stats and usage (2017–2019); alternate candidates are roster-only. |
| Skylar Thompson | 2022 | `4036419` | `-1015319` | Kansas State stats and usage (2017–2021); alternate candidate is roster-only. |
| Zander Horvath | 2022 | `4260406` | `-1029629` | Purdue stats and usage (2018–2021); stats identify Alexander Horvath and roster records identify Zander Horvath. Alternate candidate is roster-only. |
| Bucky Irving | 2024 | `4596448` | `5103203` | Minnesota/Oregon stats and usage (2021–2023); stats identify Mar'Keise Irving and roster records identify Bucky Irving. Alternate candidate is roster-only. |
| Brian Thomas Jr. | 2024 | `4432773` | `4873176`, `5089509`, `5098828` | LSU stats and usage (2021–2023). One same-name LSU candidate is roster-only; the Murray State and Miles candidates are different-school records and are not supported as the drafted LSU WR. |
| Marvin Harrison Jr. | 2024 | `4432708` | `4875595` | Ohio State stats and usage (2021–2023); alternate candidate is roster-only. |

## Unresolved cases — do not force a preferred identity

| Prospect | Draft year | Candidate IDs | Observed evidence | Disposition |
|---|---:|---|---|---|
| Todd Gurley | 2015 | `-1011711`, `534669` | Both Georgia RB roster-only candidates, 2012–2014; no stats or usage. Names differ by generational suffix. | Leave unresolved; neither candidate has decisive evidence. |
| Rashad Greene | 2015 | `-1010967`, `514136` | Both Florida State WR roster-only candidates, 2011–2014; no stats or usage. Names differ by generational suffix. | Leave unresolved; neither candidate has decisive evidence. |
| A.J. Derby | 2015 | `-1002280`, `547207` | Both Arkansas TE roster-only candidates, 2013–2014; no stats or usage. | Leave unresolved. A separate exact-name result, ID `500822`, is an Iowa QB record from 2011 and is not the drafted Arkansas TE. |
| Duke Johnson | 2015 | `-1019748`, `530398` | Both Miami RB roster-only candidates, 2012–2014; no stats or usage. Names differ by generational suffix. | Leave unresolved; neither candidate has decisive evidence. |
| Will Fuller | 2016 | `-1026400`, `550945` | Both Notre Dame WR roster-only candidates with no stats or usage; one has a 2015 roster entry, the other has 2013–2015 roster entries. | Leave unresolved. Existing evidence preference for `550945` is based on roster coverage only and does not establish identity or production. |

## Operational guidance

1. Keep all CFBD identity links review-only. Do not populate verified identity fields from this document.
2. For the 16 evidence-led cases, use the listed primary candidate only as the research candidate when inspecting or building features; retain the unverified-identity warning.
3. For Joe Williams, do not aggregate ID `4066045` with ID `3912576`; preserve the full 2016 line under `3912576` and document the secondary partial line as excluded.
4. For the five unresolved cases, do not select an ID solely to eliminate ambiguity. Keep the unresolved status visible and avoid treating absent stats as zero.
5. Do not rerun the broad multi-candidate audit unless new source data or a specific unresolved question warrants it. The next review should target only a documented evidence gap.

## Source limitations

This disposition is based on the local CFBD snapshots inspected on 2026-12-19. The private raw snapshots and generated identity CSVs are git-ignored and are not included in this repository. Reproduce or revise a disposition only after checking the corresponding local source records; do not infer that this markdown file replaces the underlying raw evidence.
