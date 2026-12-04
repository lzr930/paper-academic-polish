# Controlled comparison (SIMULATED BASELINE)

> Not a model run and not an official score. The baseline reproduces the failure
> modes named in the challenge: lost hedges, association turned into causation,
> changed numbers/citations, terminology drift, completed work turned into a plan.

| fixture | condition | blocking | warnings | findings |
|---|---|---|---|---|
| case-a-abstract | skill | 0 | 0 | none |
| case-a-abstract | baseline | 4 | 0 | causal-direction x1, citation-changed x1, hedge-strength x1, number-changed x1 |
| case-b-terminology | skill | 0 | 0 | none |
| case-b-terminology | baseline | 2 | 0 | terminology-drift x2, type-mismatch x2 |
| case-c-translationese | skill | 0 | 0 | none |
| case-c-translationese | baseline | 2 | 0 | hedge-strength x1, tense-shift x1 |

Seeded failure modes: case-a-abstract -> hedge upgrade + causal claim + citation drift, number normalisation without note, association -> causation; case-b-terminology -> terminology drift, terminology drift; case-c-translationese -> completed -> future, hedge upgrade
