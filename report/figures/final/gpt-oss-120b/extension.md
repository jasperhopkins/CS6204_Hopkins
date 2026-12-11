# L1 extension (gpt-oss-120b; solved recordings only)

extension arms: 366 on 6 tasks, 9 recordings

## A: address change, pending

### Restored strategies (default detection) vs core

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R0 checkpoint_tool/field | 9 | 6 | 56% [20%, 89%] | 95 | 13.0 | 0.0 |
| R2 checkpoint_tool/field | 9 | 6 | 56% [20%, 90%] | 114 | 15.1 | 0.8 |
| R3 checkpoint_tool/field | 9 | 6 | 78% [50%, 100%] | 111 | 14.8 | 0.8 |
| R4 checkpoint_tool/field | 9 | 6 | 89% [70%, 100%] | 107 | 14.1 | 0.8 |
| R4d checkpoint_tool/field | 9 | 6 | 56% [12%, 90%] | 101 | 13.4 | 0.8 |
| R5 checkpoint_tool/field | 9 | 6 | 67% [33%, 100%] | 99 | 13.8 | 0.8 |
| R8 checkpoint_tool/field | 9 | 6 | 22% [0%, 60%] | 14 | 2.4 | 0.8 |

### Sweeps for R3 / R5 (C6 trigger / C7 precision; checkpoint_tool/field is the reference)

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R3 checkpoint_commit/field | 9 | 6 | 78% [50%, 100%] | 126 | 15.6 | 0.8 |
| R3 checkpoint_tool/field | 9 | 6 | 78% [50%, 100%] | 111 | 14.8 | 0.8 |
| R3 checkpoint_tool/predicate | 9 | 6 | 44% [14%, 73%] | 85 | 11.8 | 0.0 |
| R3 checkpoint_tool/resource | 9 | 6 | 67% [33%, 91%] | 102 | 13.8 | 0.8 |
| R3 push/field | 9 | 6 | 67% [43%, 90%] | 92 | 12.1 | 0.8 |
| R5 checkpoint_commit/field | 9 | 6 | 56% [25%, 80%] | 91 | 12.7 | 0.8 |
| R5 checkpoint_tool/field | 9 | 6 | 67% [33%, 100%] | 99 | 13.8 | 0.8 |
| R5 checkpoint_tool/predicate | 9 | 6 | 67% [29%, 91%] | 94 | 12.9 | 0.0 |
| R5 checkpoint_tool/resource | 9 | 6 | 67% [25%, 100%] | 105 | 14.3 | 0.8 |
| R5 push/field | 9 | 6 | 67% [43%, 90%] | 89 | 11.8 | 0.8 |

## B: address change, committed

### Restored strategies (default detection) vs core

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R0 checkpoint_tool/field | 9 | 6 | 89% [62%, 100%] | 38 | 4.4 | 0.0 |
| R2 checkpoint_tool/field | 9 | 6 | 89% [57%, 100%] | 48 | 5.2 | 0.8 |
| R3 checkpoint_tool/field | 9 | 6 | 89% [57%, 100%] | 56 | 6.2 | 0.8 |
| R4 checkpoint_tool/field | 9 | 6 | 78% [50%, 100%] | 50 | 5.4 | 0.8 |
| R4d checkpoint_tool/field | 9 | 6 | 89% [70%, 100%] | 48 | 5.3 | 0.8 |
| R5 checkpoint_tool/field | 9 | 6 | 100% [100%, 100%] | 52 | 6.0 | 0.8 |
| R8 checkpoint_tool/field | 9 | 6 | 22% [0%, 60%] | 17 | 2.3 | 0.8 |

### Sweeps for R3 / R5 (C6 trigger / C7 precision; checkpoint_tool/field is the reference)

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R3 checkpoint_commit/field | 9 | 6 | 100% [100%, 100%] | 52 | 5.7 | 0.8 |
| R3 checkpoint_tool/field | 9 | 6 | 89% [57%, 100%] | 56 | 6.2 | 0.8 |
| R3 push/field | 9 | 6 | 78% [50%, 100%] | 48 | 5.2 | 0.8 |
| R5 checkpoint_commit/field | 9 | 6 | 100% [100%, 100%] | 50 | 5.6 | 0.8 |
| R5 checkpoint_tool/field | 9 | 6 | 100% [100%, 100%] | 52 | 6.0 | 0.8 |
| R5 push/field | 9 | 6 | 78% [50%, 100%] | 34 | 4.0 | 0.8 |

## C: tool rename, pending

### Restored strategies (default detection) vs core

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R0 checkpoint_tool/field | 9 | 6 | 0% [0%, 0%] | 45 | 5.2 | 0.0 |
| R2 checkpoint_tool/field | 9 | 6 | 100% [100%, 100%] | 55 | 6.3 | 1.0 |
| R3 checkpoint_tool/field | 9 | 6 | 78% [50%, 100%] | 59 | 6.9 | 1.0 |
| R4 checkpoint_tool/field | 9 | 6 | 78% [40%, 100%] | 65 | 6.6 | 1.0 |
| R4d checkpoint_tool/field | 9 | 6 | 100% [100%, 100%] | 68 | 6.8 | 1.0 |
| R5 checkpoint_tool/field | 9 | 6 | 78% [50%, 100%] | 59 | 6.9 | 1.0 |
| R8 checkpoint_tool/field | 9 | 6 | 0% [0%, 0%] | 9 | 1.1 | 1.0 |

### Sweeps for R3 / R5 (C6 trigger / C7 precision; checkpoint_tool/field is the reference)

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R3 checkpoint_commit/field | 9 | 6 | 100% [100%, 100%] | 67 | 7.3 | 1.0 |
| R3 checkpoint_tool/field | 9 | 6 | 78% [50%, 100%] | 59 | 6.9 | 1.0 |
| R3 checkpoint_tool/predicate | 9 | 6 | 56% [22%, 89%] | 56 | 6.4 | 1.0 |
| R3 checkpoint_tool/resource | 9 | 6 | 78% [60%, 100%] | 60 | 7.0 | 1.0 |
| R3 push/field | 9 | 6 | 67% [25%, 100%] | 45 | 5.0 | 1.0 |
| R5 checkpoint_commit/field | 9 | 6 | 78% [43%, 100%] | 62 | 7.1 | 1.0 |
| R5 checkpoint_tool/field | 9 | 6 | 78% [50%, 100%] | 59 | 6.9 | 1.0 |
| R5 checkpoint_tool/predicate | 9 | 6 | 67% [29%, 91%] | 62 | 7.2 | 1.0 |
| R5 checkpoint_tool/resource | 9 | 6 | 89% [70%, 100%] | 62 | 7.0 | 1.0 |
| R5 push/field | 9 | 6 | 100% [100%, 100%] | 51 | 5.7 | 1.0 |

## D: tool rename, committed

### Restored strategies (default detection) vs core

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R0 checkpoint_tool/field | 9 | 6 | 11% [0%, 43%] | 54 | 6.2 | 0.0 |
| R2 checkpoint_tool/field | 9 | 6 | 100% [100%, 100%] | 72 | 7.7 | 1.0 |
| R3 checkpoint_tool/field | 9 | 6 | 78% [50%, 100%] | 48 | 5.6 | 1.0 |
| R4 checkpoint_tool/field | 9 | 6 | 89% [70%, 100%] | 64 | 6.3 | 1.0 |
| R4d checkpoint_tool/field | 9 | 6 | 78% [60%, 100%] | 59 | 5.7 | 1.0 |
| R5 checkpoint_tool/field | 9 | 6 | 89% [70%, 100%] | 56 | 6.1 | 1.0 |
| R8 checkpoint_tool/field | 9 | 6 | 0% [0%, 0%] | 9 | 1.2 | 1.0 |

### Sweeps for R3 / R5 (C6 trigger / C7 precision; checkpoint_tool/field is the reference)

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R3 checkpoint_commit/field | 9 | 6 | 89% [70%, 100%] | 52 | 5.9 | 1.0 |
| R3 checkpoint_tool/field | 9 | 6 | 78% [50%, 100%] | 48 | 5.6 | 1.0 |
| R3 push/field | 9 | 6 | 89% [70%, 100%] | 39 | 4.4 | 1.0 |
| R5 checkpoint_commit/field | 9 | 6 | 67% [43%, 90%] | 46 | 5.3 | 1.0 |
| R5 checkpoint_tool/field | 9 | 6 | 89% [70%, 100%] | 56 | 6.1 | 1.0 |
| R5 push/field | 9 | 6 | 78% [50%, 100%] | 37 | 4.2 | 1.0 |

## G: card reissued, pending

### Restored strategies (default detection) vs core

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R0 checkpoint_tool/field | 8 | 5 | 12% [0%, 33%] | 99 | 13.1 | 0.0 |
| R2 checkpoint_tool/field | 8 | 5 | 50% [12%, 88%] | 124 | 15.5 | 0.8 |
| R3 checkpoint_tool/field | 8 | 5 | 38% [0%, 78%] | 97 | 13.2 | 0.8 |
| R4 checkpoint_tool/field | 8 | 5 | 75% [33%, 100%] | 124 | 15.1 | 0.8 |
| R4d checkpoint_tool/field | 8 | 5 | 50% [29%, 71%] | 130 | 16.2 | 0.8 |
| R5 checkpoint_tool/field | 8 | 5 | 38% [17%, 50%] | 102 | 13.5 | 0.8 |
| R8 checkpoint_tool/field | 8 | 5 | 12% [0%, 33%] | 19 | 3.1 | 0.8 |

### Sweeps for R3 / R5 (C6 trigger / C7 precision; checkpoint_tool/field is the reference)

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R3 checkpoint_tool/field | 8 | 5 | 38% [0%, 78%] | 97 | 13.2 | 0.8 |
| R5 checkpoint_tool/field | 8 | 5 | 38% [17%, 50%] | 102 | 13.5 | 0.8 |

## H: card reissued, committed

### Restored strategies (default detection) vs core

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R0 checkpoint_tool/field | 6 | 4 | 67% [0%, 100%] | 40 | 5.0 | 0.0 |
| R2 checkpoint_tool/field | 6 | 4 | 50% [0%, 100%] | 61 | 6.7 | 0.7 |
| R3 checkpoint_tool/field | 6 | 4 | 100% [100%, 100%] | 74 | 7.5 | 0.7 |
| R4 checkpoint_tool/field | 6 | 4 | 83% [40%, 100%] | 55 | 6.0 | 0.7 |
| R4d checkpoint_tool/field | 6 | 4 | 83% [40%, 100%] | 65 | 6.7 | 0.7 |
| R5 checkpoint_tool/field | 6 | 4 | 17% [0%, 43%] | 55 | 8.0 | 0.7 |
| R8 checkpoint_tool/field | 6 | 4 | 33% [0%, 86%] | 26 | 3.5 | 0.7 |

### Sweeps for R3 / R5 (C6 trigger / C7 precision; checkpoint_tool/field is the reference)

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R3 checkpoint_tool/field | 6 | 4 | 100% [100%, 100%] | 74 | 7.5 | 0.7 |
| R5 checkpoint_tool/field | 6 | 4 | 17% [0%, 43%] | 55 | 8.0 | 0.7 |
