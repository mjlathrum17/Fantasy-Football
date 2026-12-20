# Prospect Intelligence Model Specification

**Status:** Version 1.0 — design specification; no scoring model is implemented by this document.  
**Cohort currently built:** 2015–2025 drafted offensive prospects (QB, RB, WR, TE; FB mapped to fantasy RB).  
**Primary purpose:** define reproducible, interpretable prospect grades and separately calibrated estimates of NFL fantasy outcomes.

## 1. Product and modeling principles

The system will produce three distinct kinds of information:

1. **College/Talent Grade** — a position-specific assessment of the prospect's college production, efficiency, development, usage, and available athletic traits. It must not use NFL outcomes or draft capital as inputs.
2. **Draft Capital Grade** — a separate representation of NFL draft investment. It is not a measure of college talent and must not be blended invisibly into the Talent Grade.
3. **NFL Outcome Projection** — estimated probabilities of reaching defined NFL fantasy outcome thresholds. This is a predictive model, not a descriptive talent score.

The system must preserve the distinction between source facts, derived features, grades, and outcome labels. Every model run must be reproducible from versioned inputs, definitions, and code.

### Non-negotiable rules

- No NFL-season statistic, NFL fantasy point, NFL finish, or outcome label may enter a pre-draft feature set.
- College seasons must be strictly before the NFL draft year.
- NFL outcomes are joined only through the existing exact GSIS identity process; no name-based fallback is permitted.
- Blank/unavailable values must never be silently converted to zero.
- Inferred values must retain provenance and be distinguishable from observed values.
- CFBD candidate links remain unverified unless independently verified. A candidate pointer or preferred candidate is not proof of identity.
- QB, RB, WR, and TE models are separate. NFL FBs are evaluated in the fantasy RB cohort.
- The current data supports drafted-player modeling only. Undrafted-player scoring is out of scope until an appropriate undrafted cohort and identity/outcome process are built.
- No public/browser-facing output may expose private raw CFBD or nflverse files.

## 2. Current data boundary

### Available pre-draft feature source

The primary modeling input is the one-row-per-prospect local file:

`private-data/features/prospect_career_features.csv`

It is built from the prospect index, pre-draft college season features, and combine data. It includes:

- Draft identity metadata and fantasy position.
- Draft round and overall pick (for the separate Draft Capital Grade and post-draft projection only).
- CFBD identity/linkage statuses and linkage disclaimer.
- Combine height, weight, 40-yard dash, bench, vertical, broad jump, cone, and shuttle fields where available.
- College season counts and counts of seasons with stats, usage, and roster observations.
- Career, final-season, and peak-season counting statistics.
- Populated-season counts for each statistic.
- Latest-versus-previous observed changes and season gaps.
- Career passing completion percentage, yards per attempt, TD rate, interception rate, rushing yards per attempt, and receiving yards per reception.
- Usage averages, maxima, latest available values, and usage observation counts.
- Position-core metric coverage and position-total yards/touchdowns.
- Latest available college roster height/weight.

The actual CSV header and builder code are authoritative. The model must not assume the presence of fields not emitted by the current builder.

### Current limitations

The current dataset does not establish complete coverage for player age, birth date, recruiting rankings, competition-adjusted production, target share, route participation, games played/started, or Pro Day testing. These must not be invented or inferred from unrelated fields. They may be considered in later, separately audited data phases.

The current career feature builder does not include a college games-played denominator. Therefore per-game rates cannot be calculated reliably from the current career file unless a validated games field is added in a later data phase.

Combine results are sparse and position-dependent. QB bench results are absent in the current cohort. Missing combine results mean unavailable, not poor athletic performance.

## 3. Feature families and position-specific design

The following are candidate feature families, not a commitment to include every field. Final inclusion depends on coverage, reliability, redundancy, and out-of-sample validation.

| Position | Production | Efficiency | Usage / development | Athletic traits |
|---|---|---|---|---|
| QB | Career and peak passing yards/TDs/attempts; rushing contribution | Completion %, yards/attempt, TD rate, INT rate, rushing yards/attempt | Final and peak seasons; latest-versus-prior change; usage fields where meaningful | Height, weight, 40, vertical, broad, cone, shuttle; bench excluded from core QB grade |
| RB | Career and peak rushing/receiving yards, TDs, attempts, receptions | Rushing yards/attempt, receiving yards/reception | Usage measures; final/peak season; development changes; workload volume | Height, weight, 40, vertical, broad, bench, cone, shuttle |
| WR | Career and peak receptions, receiving yards/TDs; rushing contribution as secondary | Receiving yards/reception; rushing efficiency only as a secondary feature | Usage measures; final/peak season; development changes | Height, weight, 40, vertical, broad, bench, cone, shuttle |
| TE | Career and peak receptions, receiving yards/TDs; rushing contribution as secondary | Receiving yards/reception | Usage measures; final/peak season; development changes | Height, weight, 40, vertical, broad, bench, cone, shuttle |

### Feature-selection rules

- Use career volume and peak-season production as distinct signals; do not assume one substitutes for the other.
- Retain final-season production as a distinct signal, but account for the fact that the latest available season may not be the player's final college season.
- Development features use the builder's latest two nonblank observations and include the season gap. Do not interpret a multi-year gap as a one-year change.
- Usage fields are source rates/percentages. They are summarized across available observations and never summed.
- Passing production for RB/WR/TE and receiving production for QBs are sparse secondary features, not core grading requirements.
- Rushing production for WR/TE may include explicitly inferred zero seasons. Keep the inferred-zero provenance/count available to the model and audit.
- Fumbles fields have source-coverage limitations, especially before 2016. Do not treat missing fumble data as zero.
- Avoid feeding multiple near-duplicate representations of the same volume into a small-sample model without testing collinearity and feature stability.
- Do not create market-share or dominator metrics without reliable team-level denominators and a documented source.

## 4. Missing data, identity quality, and feature confidence

### Missingness

Every feature is classified as one of:

- **Observed numeric:** source supplied a value, including a genuine zero.
- **Derived numeric:** calculated from observed source values with a documented formula.
- **Inferred numeric:** assigned by an explicit documented rule, such as an eligible WR/TE rushing zero.
- **Unavailable:** source did not provide the value or the player has no usable observation.
- **Not applicable:** feature is structurally irrelevant to the position.

Unavailable and not-applicable values are not zero. The model implementation must use position-aware feature sets and explicit missingness handling.

Candidate approaches include training-fold median imputation plus missingness indicators, or models that natively handle missing values. The choice must be made inside each training fold only; no validation or holdout data may influence imputation, scaling, feature selection, or calibration.

### Identity quality

College-feature identity status must be reported separately from the Talent Grade. Until CFBD links are independently verified:

- Do not label the college history as confirmed player data.
- Do not use NFL outcome labels to retroactively choose a CFBD candidate.
- Do not silently promote a preferred candidate to verified.
- Run sensitivity analyses that compare the available candidate-linked sample with a conservative cohort excluding unresolved/unverified college histories.
- Report how many prospects and which positions are covered by each analysis.
- Treat any resulting grade as provisional and attach an explicit college-identity confidence/status field.

The current 825 candidate-linked college histories are unverified; 63 prospects have no linked college seasons. The fact that a prospect has no college row must not be interpreted as zero college production.

### Grade confidence

Grade confidence is a separate output from grade value. It should reflect, at minimum:

- Number of observed college seasons.
- Position-core metric coverage.
- Availability of key production and efficiency inputs.
- Combine coverage for the position.
- CFBD identity status.
- Proportion of inputs that are inferred or imputed.

Confidence must not be presented as a probability of NFL success. That probability belongs to the Outcome Projection.

## 5. Normalization and component grades

### Proposed scale

Use a 0–100 scale for component grades and the overall College/Talent Grade. Display letter tiers only after the numerical grade has been validated.

### Normalization design

Raw production is affected by position and historical season context. Candidate normalization methods include position-specific percentile ranks, robust standardized scores, and regularized transformations. The final method must be selected through training-only experiments.

Normalization must:

- Be position-specific.
- Be fitted using training data only for predictive modeling.
- Avoid using future draft classes to normalize earlier prospects in a historical simulation.
- Handle small position/year samples without unstable year-specific percentiles.
- Preserve the direction of each feature (for example, lower time is better for timed athletic events).
- Cap or transform extreme values only using thresholds learned from the training fold.
- Record the reference population and transformation version.

For descriptive Talent Grades across the historical cohort, the reference population and era treatment must be explicitly documented. Do not compare grades from different model versions as if they were directly interchangeable.

### Component grades

The intended component structure is:

- Production
- Efficiency
- Usage / Development
- Athletic Traits

Not every position needs every component at equal weight. For example, QB athletic traits should not require bench press, and receiving production is central for WR/TE while passing production is central for QB.

Component weights are not fixed in this specification. They must be selected using interpretable, position-specific evidence and stability testing. Do not assign arbitrary weights merely to make the components sum to 100.

### Overall College/Talent Grade

The overall grade combines the relevant position-specific components. It excludes:

- Draft round and overall pick.
- NFL statistics and fantasy outcomes.
- NFL outcome-derived identity decisions.
- Any feature unavailable at the intended evaluation timestamp.

The grade must be calculated even when some optional feature families are missing, but it must also report coverage and confidence. If core inputs are missing, the system may return an insufficient-data status rather than a misleading numeric grade.

## 6. Draft Capital Grade

Draft capital is a separate output based on the observed draft round and overall pick.

- Use actual draft position for historical drafted prospects.
- Do not mix projected pick with actual pick in the same field.
- Projected draft capital for current prospects remains explicitly provisional and must include source and as-of date.
- Draft Capital Grade must not be included in College/Talent Grade.
- Draft capital may be used as a feature in a **post-draft** NFL Outcome Projection.
- A **pre-draft** NFL Outcome Projection must not use actual draft capital because it is not known at that decision point.

The transformation from pick number to a 0–100 grade must be monotonic and versioned. It should be calibrated or benchmarked against historical draft investment, not chosen solely for visual appeal.

## 7. NFL Outcome Projection targets

Outcome labels remain in `prospect_nfl_career_outcomes.csv` and must never be copied into the pre-draft feature file.

The first modeling targets should match the existing audited outcome definitions:

- Three-year positional fantasy tiers: QB top 12/top 24; RB and WR top 12/top 24/top 36/top 48; TE top 12/top 24.
- Five-year equivalents when the complete observation window is available.
- Existing legacy positional-hit definition: QB top 12, RB top 24, WR top 24, TE top 12.
- Existing 200/150 PPR point thresholds may be reported as descriptive secondary outcomes, not substituted for positional-rank targets.

Each tier is a separate binary target; cumulative tiers must remain logically consistent (a top-12 hit is also a top-24 hit, etc.). Report target sample size and positive count for every position, tier, and window.

A resolved GSIS prospect with a complete window and no matching stats rows follows the existing documented zero-production/miss policy. An unresolved GSIS ID or incomplete window remains unevaluable, not a miss.

## 8. Prediction timing and model variants

Maintain two explicitly different projection modes:

### Pre-draft projection

Inputs: college/talent features available before the NFL draft, plus any other audited pre-draft data added later. No actual draft capital.

Purpose: estimate NFL outcomes before draft capital is known.

### Post-draft projection

Inputs: the same pre-draft features plus actual draft capital.

Purpose: update NFL outcome probabilities after the NFL draft.

Never compare pre-draft and post-draft projections without labeling the information set. Projected draft capital may be used only in a separately labeled current-prospect scenario and must retain its source/as-of date.

## 9. Training and temporal evaluation

Use the existing chronological cohort plan as the initial framework:

- Training: draft years 2015–2019.
- Validation: draft years 2020–2021.
- Holdout: draft years 2022–2023 for three-year outcomes only under the current 2025 outcome cutoff.
- Five-year holdout is not currently available for 2022–2023.
- Draft years 2024–2025 are not mature enough for complete three-year outcomes at the current cutoff.

No random row-level split is acceptable as the primary evaluation. All preprocessing, feature selection, model fitting, hyperparameter tuning, and probability calibration must respect draft-year chronology. Holdout data is not used to select features, thresholds, weights, or models.

Because the cohort is small, start with transparent, regularized models and simple baselines. Candidate model families may include regularized logistic regression and carefully constrained tree-based models, but model complexity must be justified by temporal out-of-sample performance. Do not begin with a high-capacity model.

### Required baselines

Compare against:

1. Historical position-level hit rate.
2. Historical position-and-draft-round hit rate for post-draft projection.
3. A simple draft-capital-only model for post-draft projection.
4. A simple college-production-only model where sample size and identity quality permit.

The model must demonstrate incremental value over relevant baselines. Beating an overall position average alone is not sufficient when draft capital is available.

## 10. Evaluation metrics and acceptance criteria

For binary outcome probabilities, report:

- Brier score.
- Log loss.
- ROC AUC where class counts support it.
- Precision-recall AUC where class counts support it.
- Calibration by probability bucket, with bucket sample sizes.
- Observed versus predicted hit rates.
- Confidence intervals and positive/negative sample counts.

For ranking and grade outputs, report:

- Spearman rank correlation with relevant NFL outcome measures.
- Top-group lift versus the position baseline.
- Stability across draft-year cohorts and bootstrap samples.
- Grade distribution and missing/insufficient-data rates by position.
- Feature direction and importance stability across folds.

Acceptance requires more than a single favorable metric. A model must:

- Beat or add meaningful value over the appropriate baseline on validation data.
- Show no material calibration failure.
- Preserve logical cumulative-tier relationships.
- Demonstrate reasonable stability across temporal cohorts.
- Have documented limitations and sample sizes.
- Be evaluated once on the untouched holdout after model selection is complete.

If the cohort is too small or identity uncertainty too high to support a reliable model, report that conclusion rather than forcing a score.

## 11. Reproducibility, versioning, and outputs

Every model release must record:

- Model name and semantic version.
- Code commit.
- Feature dataset build/version and input manifest.
- Training, validation, and holdout draft-year ranges.
- Outcome definition and observation cutoff.
- Feature list and transformations.
- Missing-value and identity-quality policies.
- Hyperparameters, random seeds, and calibration method.
- Training sample counts by position and target.
- Validation and holdout metrics.
- Known limitations.

Planned artifacts, all local/private during model development:

- Position-specific model specification/configuration.
- Training/evaluation script(s).
- Prospect-level component and overall talent grades.
- Pre-draft and post-draft outcome probabilities.
- Model evaluation and calibration reports.
- Machine-readable model metadata/manifest.

Do not place raw player-level private source data or private generated feature tables in Git. Only commit code, public-safe documentation, schemas, and appropriately non-sensitive aggregate artifacts after license review.

## 12. Implementation sequence

1. **Feature inventory and target audit:** compare actual CSV headers, coverage, identity statuses, and outcome target eligibility against this specification. This is a focused audit, not a repeat of the completed general quality audits.
2. **Freeze v1 feature sets:** select a small, interpretable feature set for each position and document exclusions.
3. **Build preprocessing and split-safe transforms:** fit all imputation, scaling, and feature selection inside training folds.
4. **Build transparent component grades:** implement versioned position-specific talent components and a separate draft-capital grade.
5. **Backtest descriptive grades:** test rank relationships, stability, coverage, and identity sensitivity.
6. **Build NFL outcome models:** begin with pre-draft and post-draft regularized baselines for three-year targets; add five-year targets when mature.
7. **Evaluate and decide:** compare with baselines on validation, then perform the locked holdout evaluation.
8. **Only after validation:** generate prospect rankings, profiles, UI, and downstream dynasty valuation integrations.

## 13. Known documentation reconciliation

The current README describes a 2015–2026 historical cohort, while the audited local prospect feature and outcome build described in the current pipeline covers 2015–2025. The implemented cohort and source cutoff must be reconciled in documentation before any model release. Do not imply 2026 historical outcomes are available.

---

**Decision rule:** the first implementation milestone is a focused feature/target inventory and position-specific v1 feature-set freeze. It is not yet the construction of final grades or an NFL prediction model.
