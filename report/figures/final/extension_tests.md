# Extension tests (paired, task-clustered; exploratory, uncorrected)

Left minus right, same recording and situation; solved recordings only.

## Qwen3.5-9B

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Notice: Replace and flag vs Silent update, breaking (C, D, G, H) | 48 | 8 | 71% | 58% | +12% [+0%, +26%] | 0.562 |  | 0.180 |
| Notice: Replace and flag vs Silent update, harmless (A, B) | 25 | 8 | 76% | 88% | -12% [-27%, +4%] | 0.500 |  | 0.508 |
| Full record vs changed fields: Append (R4) vs R4d, A-D, G, H | 74 | 8 | 72% | 64% | +8% [+1%, +14%] | 0.375 |  | 0.263 |
| Replace and flag: every tool call vs lazy (A-D) | 51 | 8 | 80% | 69% | +12% [-6%, +27%] | 0.359 |  | 0.180 |
| Replace and flag: every tool call vs immediately (A-D) | 51 | 8 | 80% | 78% | +2% [-13%, +20%] | 1.000 |  | 1.000 |
| Replace and flag: field vs stated condition (A, C) | 26 | 8 | 81% | 65% | +15% [-4%, +33%] | 0.250 |  | 0.289 |
| Replace and flag: field vs whole record (A, C) | 26 | 8 | 81% | 77% | +4% [-12%, +25%] | 1.000 |  | 1.000 |
| Selective recompute: every tool call vs lazy (A-D) | 52 | 8 | 77% | 81% | -4% [-23%, +9%] | 0.500 |  | 0.774 |
| Selective recompute: every tool call vs immediately (A-D) | 52 | 8 | 77% | 62% | +15% [+5%, +25%] | 0.125 |  | 0.077 |
| Selective recompute: field vs stated condition (A, C) | 26 | 8 | 69% | 65% | +4% [-14%, +20%] | 1.000 |  | 1.000 |
| Selective recompute: field vs whole record (A, C) | 26 | 8 | 69% | 77% | -8% [-35%, +14%] | 0.500 |  | 0.727 |

## gpt-oss-120b

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Notice: Replace and flag vs Silent update, breaking (C, D, G, H) | 32 | 6 | 72% | 78% | -6% [-25%, +7%] | 0.750 |  | 0.727 |
| Notice: Replace and flag vs Silent update, harmless (A, B) | 18 | 6 | 83% | 72% | +11% [+0%, +30%] | 1.000 |  | 0.625 |
| Full record vs changed fields: Append (R4) vs R4d, A-D, G, H | 50 | 6 | 82% | 76% | +6% [+2%, +13%] | 0.250 |  | 0.629 |
| Replace and flag: every tool call vs lazy (A-D) | 36 | 6 | 81% | 92% | -11% [-21%, -5%] | 0.125 |  | 0.219 |
| Replace and flag: every tool call vs immediately (A-D) | 36 | 6 | 81% | 75% | +6% [-14%, +25%] | 1.000 |  | 0.791 |
| Replace and flag: field vs stated condition (A, C) | 18 | 6 | 78% | 50% | +28% [-5%, +57%] | 0.250 |  | 0.180 |
| Replace and flag: field vs whole record (A, C) | 18 | 6 | 78% | 72% | +6% [-19%, +28%] | 1.000 |  | 1.000 |
| Selective recompute: every tool call vs lazy (A-D) | 36 | 6 | 83% | 75% | +8% [-12%, +36%] | 0.500 |  | 0.549 |
| Selective recompute: every tool call vs immediately (A-D) | 36 | 6 | 83% | 81% | +3% [-14%, +28%] | 0.938 |  | 1.000 |
| Selective recompute: field vs stated condition (A, C) | 18 | 6 | 72% | 67% | +6% [-18%, +43%] | 0.625 |  | 1.000 |
| Selective recompute: field vs whole record (A, C) | 18 | 6 | 72% | 78% | -6% [-25%, +14%] | 1.000 |  | 1.000 |

## DeepSeek-V4.1-Flash

| comparison | pairs | tasks | left | right | difference [95% CI] | p (task permutation) | p (Holm) | p (McNemar, exact) |
|---|---|---|---|---|---|---|---|---|
| Notice: Replace and flag vs Silent update, breaking (C, D, G, H) | 58 | 8 | 90% | 93% | -3% [-11%, +4%] | 0.750 |  | 0.625 |
| Notice: Replace and flag vs Silent update, harmless (A, B) | 32 | 8 | 91% | 91% | +0% [-12%, +12%] | 1.000 |  | 1.000 |
| Full record vs changed fields: Append (R4) vs R4d, A-D, G, H | 90 | 8 | 93% | 90% | +3% [-2%, +10%] | 0.750 |  | 0.453 |
| Replace and flag: every tool call vs lazy (A-D) | 64 | 8 | 95% | 97% | -2% [-6%, +3%] | 1.000 |  | 1.000 |
| Replace and flag: every tool call vs immediately (A-D) | 64 | 8 | 95% | 95% | +0% [+0%, +0%] | 1.000 |  | 1.000 |
| Replace and flag: field vs stated condition (A, C) | 32 | 8 | 91% | 94% | -3% [-9%, +0%] | 1.000 |  | 1.000 |
| Replace and flag: field vs whole record (A, C) | 32 | 8 | 91% | 97% | -6% [-19%, +0%] | 1.000 |  | 0.500 |
| Selective recompute: every tool call vs lazy (A-D) | 64 | 8 | 95% | 95% | +0% [-5%, +5%] | 1.000 |  | 1.000 |
| Selective recompute: every tool call vs immediately (A-D) | 64 | 8 | 95% | 97% | -2% [-6%, +3%] | 1.000 |  | 1.000 |
| Selective recompute: field vs stated condition (A, C) | 32 | 8 | 94% | 94% | +0% [+0%, +0%] | 1.000 |  | 1.000 |
| Selective recompute: field vs whole record (A, C) | 32 | 8 | 94% | 94% | +0% [-9%, +9%] | 1.000 |  | 1.000 |
