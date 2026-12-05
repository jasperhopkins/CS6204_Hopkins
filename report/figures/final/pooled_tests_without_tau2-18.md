# Pooled tests (paired, task-clustered)

Left and right are mean success; the difference is left minus right. p (task permutation) is the primary test; Holm corrects it within each numbered family.

Excluded tasks (sensitivity check): tau2-18

## Qwen3.5-9B

recordings: 11 on 7 tasks; situations: A, A', B, C, D, E, F, G, G', H

### 1. Relevance: does ignoring a change fail only when the change breaks the plan?

Per recording: Ignore's mean success over the harmless situations minus over the breaking ones.

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Ignore: harmless (A, B, E, F, A') vs breaking (C, D, G, H, G') | 11 | 7 | 75% | 20% | +54% [+40%, +68%] | 0.016 |  |  |

### 2. Locality: within a relevance level, does one field vs global matter for Ignore?

A difference near zero with a narrow interval supports 'relevance, not locality'.

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Ignore, harmless: one field (A, B, A') vs global (E, F) | 11 | 7 | 73% | 77% | -5% [-17%, +15%] | 1.000 | 1.000 |  |
| Ignore, breaking: one field (G, H, G') vs global (C, D) | 10 | 6 | 35% | 5% | +30% [+22%, +42%] | 0.031 | 0.062 |  |

### 3. Rewind after the agent has acted (committed situations: B, D, F, H)

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Replace and flag vs Rewind | 40 | 7 | 75% | 55% | +20% [+3%, +41%] | 0.094 | 0.188 | 0.077 |
| Append and reason vs Rewind | 41 | 7 | 73% | 54% | +20% [+9%, +33%] | 0.062 | 0.188 | 0.057 |
| Selective recompute vs Rewind | 41 | 7 | 66% | 54% | +12% [-10%, +31%] | 0.281 | 0.281 | 0.332 |
| Fork vs Rewind | 41 | 7 | 78% | 54% | +24% [+17%, +35%] | 0.016 | 0.062 | 0.013 |

### 4. Each repair vs Ignore on breaking changes (C, D, G, H, G')

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Replace and flag vs Ignore | 50 | 7 | 72% | 22% | +50% [+44%, +56%] | 0.016 | 0.078 | 0.000 |
| Append and reason vs Ignore | 50 | 7 | 72% | 22% | +50% [+29%, +69%] | 0.031 | 0.094 | 0.000 |
| Selective recompute vs Ignore | 50 | 7 | 62% | 22% | +40% [+31%, +52%] | 0.016 | 0.078 | 0.000 |
| Rewind vs Ignore | 50 | 7 | 50% | 22% | +28% [+9%, +45%] | 0.062 | 0.094 | 0.007 |
| Fork vs Ignore | 50 | 7 | 66% | 22% | +44% [+21%, +65%] | 0.031 | 0.094 | 0.000 |

### 5. Ranking the main repairs on breaking changes (C, D, G, H, G')

Expected to be inconclusive at this sample size; reported so the report does not over-rank.

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Replace and flag vs Append and reason | 50 | 7 | 72% | 72% | +0% [-18%, +19%] | 1.000 | 1.000 | 1.000 |
| Replace and flag vs Selective recompute | 50 | 7 | 72% | 62% | +10% [-3%, +22%] | 0.250 | 1.000 | 0.383 |
| Replace and flag vs Fork | 50 | 7 | 72% | 66% | +6% [-16%, +30%] | 0.844 | 1.000 | 0.607 |
| Append and reason vs Selective recompute | 50 | 7 | 72% | 62% | +10% [-5%, +22%] | 0.344 | 1.000 | 0.267 |
| Append and reason vs Fork | 50 | 7 | 72% | 66% | +6% [-7%, +22%] | 0.812 | 1.000 | 0.607 |
| Selective recompute vs Fork | 50 | 7 | 62% | 66% | -4% [-21%, +16%] | 0.703 | 1.000 | 0.824 |

## Qwen3.5-4B

recordings: 6 on 5 tasks; situations: A, B, C, D

### 1. Relevance: does ignoring a change fail only when the change breaks the plan?

Per recording: Ignore's mean success over the harmless situations minus over the breaking ones.

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Ignore: harmless (A, B) vs breaking (C, D) | 6 | 5 | 67% | 8% | +58% [+10%, +93%] | 0.250 |  |  |

### 3. Rewind after the agent has acted (committed situations: B, D)

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Replace and flag vs Rewind | 12 | 5 | 75% | 67% | +8% [-30%, +38%] | 1.000 | 1.000 | 1.000 |
| Append and reason vs Rewind | 12 | 5 | 83% | 67% | +17% [+0%, +38%] | 1.000 | 1.000 | 0.500 |
| Selective recompute vs Rewind | 12 | 5 | 92% | 67% | +25% [+0%, +44%] | 0.500 | 1.000 | 0.250 |
| Fork vs Rewind | 12 | 5 | 92% | 67% | +25% [-20%, +60%] | 0.750 | 1.000 | 0.375 |

### 4. Each repair vs Ignore on breaking changes (C, D)

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Replace and flag vs Ignore | 12 | 5 | 92% | 8% | +83% [+60%, +100%] | 0.062 | 0.312 | 0.002 |
| Append and reason vs Ignore | 12 | 5 | 83% | 8% | +75% [+40%, +100%] | 0.125 | 0.375 | 0.004 |
| Selective recompute vs Ignore | 12 | 5 | 75% | 8% | +67% [+30%, +93%] | 0.125 | 0.375 | 0.008 |
| Rewind vs Ignore | 12 | 5 | 75% | 8% | +67% [+30%, +92%] | 0.125 | 0.375 | 0.008 |
| Fork vs Ignore | 12 | 5 | 83% | 8% | +75% [+50%, +94%] | 0.062 | 0.312 | 0.004 |

### 5. Ranking the main repairs on breaking changes (C, D)

Expected to be inconclusive at this sample size; reported so the report does not over-rank.

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Replace and flag vs Append and reason | 12 | 5 | 92% | 83% | +8% [+0%, +30%] | 1.000 | 1.000 | 1.000 |
| Replace and flag vs Selective recompute | 12 | 5 | 92% | 75% | +17% [+0%, +40%] | 0.500 | 1.000 | 0.500 |
| Replace and flag vs Fork | 12 | 5 | 92% | 83% | +8% [+0%, +30%] | 1.000 | 1.000 | 1.000 |
| Append and reason vs Selective recompute | 12 | 5 | 83% | 75% | +8% [+0%, +30%] | 1.000 | 1.000 | 1.000 |
| Append and reason vs Fork | 12 | 5 | 83% | 83% | +0% [-25%, +25%] | 1.000 | 1.000 | 1.000 |
| Selective recompute vs Fork | 12 | 5 | 75% | 83% | -8% [-30%, +0%] | 1.000 | 1.000 | 1.000 |
