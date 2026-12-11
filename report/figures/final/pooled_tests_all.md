# Pooled tests (paired, task-clustered)

Left and right are mean success; the difference is left minus right. p (task permutation) is the primary test; Holm corrects it within each numbered family.

## Qwen3.5-9B

recordings: 13 on 8 tasks; situations: A, A', B, C, D, E, F, G, G', H

### 1. Relevance: does ignoring a change fail only when the change breaks the plan?

Per recording: Ignore's mean success over the harmless situations minus over the breaking ones.

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Ignore: harmless (A, B, E, F, A') vs breaking (C, D, G, H, G') | 13 | 8 | 78% | 17% | +61% [+45%, +78%] | 0.008 |  |  |

### 2. Locality: within a relevance level, does one field vs global matter for Ignore?

A difference near zero with a narrow interval supports 'relevance, not locality'.

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Ignore, harmless: one field (A, B, A') vs global (E, F) | 13 | 8 | 77% | 81% | -4% [-14%, +12%] | 1.000 | 1.000 |  |
| Ignore, breaking: one field (G, H, G') vs global (C, D) | 12 | 7 | 29% | 4% | +25% [+14%, +37%] | 0.031 | 0.062 |  |

### 3. Rewind after the agent has acted (committed situations: B, D, F, H)

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Replace and flag vs Rewind | 48 | 8 | 73% | 46% | +27% [+8%, +48%] | 0.047 | 0.094 | 0.007 |
| Append and reason vs Rewind | 49 | 8 | 78% | 45% | +33% [+12%, +59%] | 0.031 | 0.094 | 0.001 |
| Selective recompute vs Rewind | 49 | 8 | 63% | 45% | +18% [-4%, +37%] | 0.141 | 0.141 | 0.078 |
| Fork vs Rewind | 49 | 8 | 80% | 45% | +35% [+19%, +56%] | 0.008 | 0.031 | 0.000 |

### 4. Each repair vs Ignore on breaking changes (C, D, G, H, G')

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Replace and flag vs Ignore | 60 | 8 | 68% | 18% | +50% [+45%, +55%] | 0.008 | 0.039 | 0.000 |
| Append and reason vs Ignore | 60 | 8 | 73% | 18% | +55% [+35%, +71%] | 0.016 | 0.047 | 0.000 |
| Selective recompute vs Ignore | 60 | 8 | 60% | 18% | +42% [+33%, +52%] | 0.008 | 0.039 | 0.000 |
| Rewind vs Ignore | 60 | 8 | 43% | 18% | +25% [+9%, +41%] | 0.047 | 0.047 | 0.004 |
| Fork vs Ignore | 60 | 8 | 67% | 18% | +48% [+27%, +67%] | 0.016 | 0.047 | 0.000 |

### 5. Ranking the main repairs on breaking changes (C, D, G, H, G')

Expected to be inconclusive at this sample size; reported so the report does not over-rank.

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Replace and flag vs Append and reason | 60 | 8 | 68% | 73% | -5% [-21%, +14%] | 0.781 | 1.000 | 0.607 |
| Replace and flag vs Selective recompute | 60 | 8 | 68% | 60% | +8% [-2%, +19%] | 0.250 | 1.000 | 0.405 |
| Replace and flag vs Fork | 60 | 8 | 68% | 67% | +2% [-19%, +23%] | 1.000 | 1.000 | 1.000 |
| Append and reason vs Selective recompute | 60 | 8 | 73% | 60% | +13% [+0%, +24%] | 0.188 | 1.000 | 0.096 |
| Append and reason vs Fork | 60 | 8 | 73% | 67% | +7% [-4%, +20%] | 0.688 | 1.000 | 0.454 |
| Selective recompute vs Fork | 60 | 8 | 60% | 67% | -7% [-21%, +11%] | 0.555 | 1.000 | 0.541 |

## Qwen3.5-4B

recordings: 8 on 6 tasks; situations: A, B, C, D

### 1. Relevance: does ignoring a change fail only when the change breaks the plan?

Per recording: Ignore's mean success over the harmless situations minus over the breaking ones.

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Ignore: harmless (A, B) vs breaking (C, D) | 8 | 6 | 75% | 6% | +69% [+25%, +95%] | 0.125 |  |  |

### 3. Rewind after the agent has acted (committed situations: B, D)

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Replace and flag vs Rewind | 16 | 6 | 81% | 75% | +6% [-21%, +30%] | 1.000 | 1.000 | 1.000 |
| Append and reason vs Rewind | 16 | 6 | 81% | 75% | +6% [-17%, +33%] | 1.000 | 1.000 | 1.000 |
| Selective recompute vs Rewind | 16 | 6 | 94% | 75% | +19% [+0%, +39%] | 0.500 | 1.000 | 0.250 |
| Fork vs Rewind | 16 | 6 | 88% | 75% | +12% [-25%, +50%] | 0.750 | 1.000 | 0.688 |

### 4. Each repair vs Ignore on breaking changes (C, D)

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Replace and flag vs Ignore | 16 | 6 | 94% | 6% | +88% [+67%, +100%] | 0.031 | 0.156 | 0.000 |
| Append and reason vs Ignore | 16 | 6 | 81% | 6% | +75% [+43%, +94%] | 0.062 | 0.188 | 0.000 |
| Selective recompute vs Ignore | 16 | 6 | 81% | 6% | +75% [+42%, +95%] | 0.062 | 0.188 | 0.000 |
| Rewind vs Ignore | 16 | 6 | 81% | 6% | +75% [+43%, +94%] | 0.062 | 0.188 | 0.000 |
| Fork vs Ignore | 16 | 6 | 75% | 6% | +69% [+50%, +88%] | 0.031 | 0.156 | 0.001 |

### 5. Ranking the main repairs on breaking changes (C, D)

Expected to be inconclusive at this sample size; reported so the report does not over-rank.

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Replace and flag vs Append and reason | 16 | 6 | 94% | 81% | +12% [+0%, +29%] | 0.500 | 1.000 | 0.500 |
| Replace and flag vs Selective recompute | 16 | 6 | 94% | 81% | +12% [+0%, +33%] | 0.500 | 1.000 | 0.500 |
| Replace and flag vs Fork | 16 | 6 | 94% | 75% | +19% [+0%, +39%] | 0.500 | 1.000 | 0.375 |
| Append and reason vs Selective recompute | 16 | 6 | 81% | 81% | +0% [-15%, +21%] | 1.000 | 1.000 | 1.000 |
| Append and reason vs Fork | 16 | 6 | 81% | 75% | +6% [-17%, +25%] | 1.000 | 1.000 | 1.000 |
| Selective recompute vs Fork | 16 | 6 | 81% | 75% | +6% [-21%, +30%] | 1.000 | 1.000 | 1.000 |

## gpt-oss-120b

recordings: 9 on 6 tasks; situations: A, A', B, C, D, E, F, G, G', H

### 1. Relevance: does ignoring a change fail only when the change breaks the plan?

Per recording: Ignore's mean success over the harmless situations minus over the breaking ones.

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Ignore: harmless (A, B, E, F, A') vs breaking (C, D, G, H, G') | 9 | 6 | 80% | 16% | +64% [+51%, +76%] | 0.031 |  |  |

### 2. Locality: within a relevance level, does one field vs global matter for Ignore?

A difference near zero with a narrow interval supports 'relevance, not locality'.

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Ignore, harmless: one field (A, B, A') vs global (E, F) | 9 | 6 | 81% | 78% | +4% [-17%, +24%] | 1.000 | 1.000 |  |
| Ignore, breaking: one field (G, H, G') vs global (C, D) | 8 | 5 | 27% | 6% | +21% [-14%, +40%] | 0.625 | 1.000 |  |

### 3. Rewind after the agent has acted (committed situations: B, D, F, H)

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Replace and flag vs Rewind | 33 | 6 | 88% | 45% | +42% [+21%, +69%] | 0.031 | 0.125 | 0.000 |
| Append and reason vs Rewind | 33 | 6 | 85% | 45% | +39% [+17%, +65%] | 0.062 | 0.125 | 0.001 |
| Selective recompute vs Rewind | 33 | 6 | 73% | 45% | +27% [-3%, +54%] | 0.094 | 0.125 | 0.035 |
| Fork vs Rewind | 33 | 6 | 85% | 45% | +39% [+23%, +63%] | 0.031 | 0.125 | 0.001 |

### 4. Each repair vs Ignore on breaking changes (C, D, G, H, G')

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Replace and flag vs Ignore | 40 | 6 | 70% | 18% | +52% [+32%, +75%] | 0.031 | 0.156 | 0.000 |
| Append and reason vs Ignore | 40 | 6 | 78% | 18% | +60% [+42%, +86%] | 0.031 | 0.156 | 0.000 |
| Selective recompute vs Ignore | 40 | 6 | 55% | 18% | +38% [+22%, +60%] | 0.031 | 0.156 | 0.004 |
| Rewind vs Ignore | 40 | 6 | 55% | 18% | +38% [+17%, +61%] | 0.062 | 0.156 | 0.001 |
| Fork vs Ignore | 40 | 6 | 55% | 18% | +38% [+25%, +57%] | 0.031 | 0.156 | 0.003 |

### 5. Ranking the main repairs on breaking changes (C, D, G, H, G')

Expected to be inconclusive at this sample size; reported so the report does not over-rank.

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Replace and flag vs Append and reason | 40 | 6 | 70% | 78% | -8% [-28%, +9%] | 0.375 | 0.750 | 0.581 |
| Replace and flag vs Selective recompute | 40 | 6 | 70% | 55% | +15% [-2%, +31%] | 0.125 | 0.750 | 0.238 |
| Replace and flag vs Fork | 40 | 6 | 70% | 55% | +15% [-3%, +31%] | 0.250 | 0.750 | 0.180 |
| Append and reason vs Selective recompute | 40 | 6 | 78% | 55% | +22% [+7%, +44%] | 0.125 | 0.750 | 0.049 |
| Append and reason vs Fork | 40 | 6 | 78% | 55% | +22% [+9%, +41%] | 0.125 | 0.750 | 0.022 |
| Selective recompute vs Fork | 40 | 6 | 55% | 55% | +0% [-8%, +7%] | 1.000 | 1.000 | 1.000 |

## DeepSeek-V4.1-Flash

recordings: 16 on 8 tasks; situations: A, A', B, C, D, E, F, G, G', H

### 1. Relevance: does ignoring a change fail only when the change breaks the plan?

Per recording: Ignore's mean success over the harmless situations minus over the breaking ones.

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Ignore: harmless (A, B, E, F, A') vs breaking (C, D, G, H, G') | 16 | 8 | 91% | 50% | +42% [+32%, +52%] | 0.008 |  |  |

### 2. Locality: within a relevance level, does one field vs global matter for Ignore?

A difference near zero with a narrow interval supports 'relevance, not locality'.

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Ignore, harmless: one field (A, B, A') vs global (E, F) | 16 | 8 | 85% | 100% | -15% [-23%, -6%] | 0.062 | 0.062 |  |
| Ignore, breaking: one field (G, H, G') vs global (C, D) | 14 | 7 | 77% | 11% | +67% [+52%, +81%] | 0.016 | 0.031 |  |

### 3. Rewind after the agent has acted (committed situations: B, D, F, H)

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Replace and flag vs Rewind | 59 | 8 | 100% | 80% | +20% [+7%, +37%] | 0.031 | 0.125 | 0.000 |
| Append and reason vs Rewind | 59 | 8 | 100% | 80% | +20% [+7%, +37%] | 0.031 | 0.125 | 0.000 |
| Selective recompute vs Rewind | 59 | 8 | 80% | 80% | +0% [-13%, +17%] | 0.906 | 0.906 | 1.000 |
| Fork vs Rewind | 59 | 8 | 98% | 80% | +19% [+5%, +36%] | 0.062 | 0.125 | 0.003 |

### 4. Each repair vs Ignore on breaking changes (C, D, G, H, G')

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Replace and flag vs Ignore | 72 | 8 | 89% | 50% | +39% [+31%, +48%] | 0.008 | 0.039 | 0.000 |
| Append and reason vs Ignore | 72 | 8 | 89% | 50% | +39% [+32%, +44%] | 0.008 | 0.039 | 0.000 |
| Selective recompute vs Ignore | 72 | 8 | 76% | 50% | +26% [+20%, +37%] | 0.008 | 0.039 | 0.005 |
| Rewind vs Ignore | 72 | 8 | 76% | 50% | +26% [+16%, +35%] | 0.031 | 0.039 | 0.001 |
| Fork vs Ignore | 72 | 8 | 86% | 50% | +36% [+29%, +42%] | 0.008 | 0.039 | 0.000 |

### 5. Ranking the main repairs on breaking changes (C, D, G, H, G')

Expected to be inconclusive at this sample size; reported so the report does not over-rank.

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Replace and flag vs Append and reason | 72 | 8 | 89% | 89% | +0% [-8%, +9%] | 1.000 | 1.000 | 1.000 |
| Replace and flag vs Selective recompute | 72 | 8 | 89% | 76% | +12% [+5%, +21%] | 0.062 | 0.375 | 0.012 |
| Replace and flag vs Fork | 72 | 8 | 89% | 86% | +3% [-3%, +9%] | 0.500 | 1.000 | 0.688 |
| Append and reason vs Selective recompute | 72 | 8 | 89% | 76% | +12% [+1%, +21%] | 0.125 | 0.500 | 0.035 |
| Append and reason vs Fork | 72 | 8 | 89% | 86% | +3% [-3%, +8%] | 0.625 | 1.000 | 0.625 |
| Selective recompute vs Fork | 72 | 8 | 76% | 86% | -10% [-16%, -3%] | 0.078 | 0.391 | 0.118 |
