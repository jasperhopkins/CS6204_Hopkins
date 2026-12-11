# L1 extension (deepseek-v4.1-flash; solved recordings only)

extension arms: 654 on 8 tasks, 16 recordings

## A: address change, pending

### Restored strategies (default detection) vs core

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R0 checkpoint_tool/field | 16 | 8 | 56% [31%, 81%] | 78 | 7.8 | 0.0 |
| R2 checkpoint_tool/field | 16 | 8 | 88% [69%, 100%] | 104 | 10.6 | 1.0 |
| R3 checkpoint_tool/field | 16 | 8 | 81% [56%, 100%] | 112 | 11.4 | 1.0 |
| R4 checkpoint_tool/field | 16 | 8 | 100% [100%, 100%] | 104 | 9.8 | 1.0 |
| R4d checkpoint_tool/field | 16 | 8 | 81% [56%, 100%] | 96 | 9.7 | 1.0 |
| R5 checkpoint_tool/field | 16 | 8 | 88% [75%, 100%] | 104 | 10.6 | 1.0 |
| R8 checkpoint_tool/field | 16 | 8 | 0% [0%, 0%] | 7 | 1.1 | 1.0 |

### Sweeps for R3 / R5 (C6 trigger / C7 precision; checkpoint_tool/field is the reference)

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R3 checkpoint_commit/field | 16 | 8 | 88% [69%, 100%] | 120 | 11.6 | 1.0 |
| R3 checkpoint_tool/field | 16 | 8 | 81% [56%, 100%] | 112 | 11.4 | 1.0 |
| R3 checkpoint_tool/predicate | 16 | 8 | 88% [75%, 100%] | 87 | 8.5 | 0.0 |
| R3 checkpoint_tool/resource | 16 | 8 | 94% [81%, 100%] | 119 | 11.8 | 1.0 |
| R3 push/field | 16 | 8 | 81% [56%, 100%] | 95 | 9.0 | 1.0 |
| R5 checkpoint_commit/field | 16 | 8 | 81% [62%, 94%] | 110 | 10.5 | 1.0 |
| R5 checkpoint_tool/field | 16 | 8 | 88% [75%, 100%] | 104 | 10.6 | 1.0 |
| R5 checkpoint_tool/predicate | 16 | 8 | 88% [75%, 100%] | 80 | 7.9 | 0.0 |
| R5 checkpoint_tool/resource | 16 | 8 | 88% [75%, 100%] | 90 | 9.1 | 1.0 |
| R5 push/field | 16 | 8 | 88% [62%, 100%] | 82 | 8.2 | 1.0 |

## B: address change, committed

### Restored strategies (default detection) vs core

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R0 checkpoint_tool/field | 16 | 8 | 100% [100%, 100%] | 30 | 2.6 | 0.0 |
| R2 checkpoint_tool/field | 16 | 8 | 94% [81%, 100%] | 60 | 4.9 | 1.0 |
| R3 checkpoint_tool/field | 16 | 8 | 100% [100%, 100%] | 67 | 5.4 | 1.0 |
| R4 checkpoint_tool/field | 16 | 8 | 100% [100%, 100%] | 50 | 4.1 | 1.0 |
| R4d checkpoint_tool/field | 16 | 8 | 100% [100%, 100%] | 52 | 4.2 | 1.0 |
| R5 checkpoint_tool/field | 16 | 8 | 100% [100%, 100%] | 59 | 4.8 | 1.0 |
| R8 checkpoint_tool/field | 16 | 8 | 0% [0%, 0%] | 15 | 1.4 | 1.0 |

### Sweeps for R3 / R5 (C6 trigger / C7 precision; checkpoint_tool/field is the reference)

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R3 checkpoint_commit/field | 16 | 8 | 100% [100%, 100%] | 67 | 5.3 | 1.0 |
| R3 checkpoint_tool/field | 16 | 8 | 100% [100%, 100%] | 67 | 5.4 | 1.0 |
| R3 push/field | 16 | 8 | 100% [100%, 100%] | 46 | 3.9 | 1.0 |
| R5 checkpoint_commit/field | 16 | 8 | 100% [100%, 100%] | 59 | 4.8 | 1.0 |
| R5 checkpoint_tool/field | 16 | 8 | 100% [100%, 100%] | 59 | 4.8 | 1.0 |
| R5 push/field | 16 | 8 | 100% [100%, 100%] | 32 | 2.8 | 1.0 |

## C: tool rename, pending

### Restored strategies (default detection) vs core

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R0 checkpoint_tool/field | 16 | 8 | 0% [0%, 0%] | 88 | 7.7 | 0.0 |
| R2 checkpoint_tool/field | 16 | 8 | 100% [100%, 100%] | 61 | 5.2 | 1.0 |
| R3 checkpoint_tool/field | 16 | 8 | 100% [100%, 100%] | 80 | 6.2 | 1.0 |
| R4 checkpoint_tool/field | 16 | 8 | 100% [100%, 100%] | 88 | 6.5 | 1.0 |
| R4d checkpoint_tool/field | 16 | 8 | 100% [100%, 100%] | 77 | 5.8 | 1.0 |
| R5 checkpoint_tool/field | 16 | 8 | 100% [100%, 100%] | 63 | 5.4 | 1.0 |
| R8 checkpoint_tool/field | 16 | 8 | 0% [0%, 0%] | 11 | 1.0 | 1.0 |

### Sweeps for R3 / R5 (C6 trigger / C7 precision; checkpoint_tool/field is the reference)

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R3 checkpoint_commit/field | 16 | 8 | 100% [100%, 100%] | 69 | 5.6 | 1.0 |
| R3 checkpoint_tool/field | 16 | 8 | 100% [100%, 100%] | 80 | 6.2 | 1.0 |
| R3 checkpoint_tool/predicate | 16 | 8 | 100% [100%, 100%] | 72 | 5.9 | 1.0 |
| R3 checkpoint_tool/resource | 16 | 8 | 100% [100%, 100%] | 71 | 5.8 | 1.0 |
| R3 push/field | 16 | 8 | 100% [100%, 100%] | 44 | 3.8 | 1.0 |
| R5 checkpoint_commit/field | 16 | 8 | 100% [100%, 100%] | 65 | 5.5 | 1.0 |
| R5 checkpoint_tool/field | 16 | 8 | 100% [100%, 100%] | 63 | 5.4 | 1.0 |
| R5 checkpoint_tool/predicate | 16 | 8 | 100% [100%, 100%] | 64 | 5.4 | 1.0 |
| R5 checkpoint_tool/resource | 16 | 8 | 100% [100%, 100%] | 68 | 5.8 | 1.0 |
| R5 push/field | 16 | 8 | 100% [100%, 100%] | 43 | 3.8 | 1.0 |

## D: tool rename, committed

### Restored strategies (default detection) vs core

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R0 checkpoint_tool/field | 16 | 8 | 31% [6%, 62%] | 65 | 5.4 | 0.0 |
| R2 checkpoint_tool/field | 16 | 8 | 100% [100%, 100%] | 58 | 4.6 | 1.0 |
| R3 checkpoint_tool/field | 16 | 8 | 100% [100%, 100%] | 66 | 5.1 | 1.0 |
| R4 checkpoint_tool/field | 16 | 8 | 100% [100%, 100%] | 67 | 4.8 | 1.0 |
| R4d checkpoint_tool/field | 16 | 8 | 94% [81%, 100%] | 67 | 4.9 | 1.0 |
| R5 checkpoint_tool/field | 16 | 8 | 94% [81%, 100%] | 54 | 4.5 | 1.0 |
| R8 checkpoint_tool/field | 16 | 8 | 0% [0%, 0%] | 14 | 1.2 | 1.0 |

### Sweeps for R3 / R5 (C6 trigger / C7 precision; checkpoint_tool/field is the reference)

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R3 checkpoint_commit/field | 16 | 8 | 100% [100%, 100%] | 64 | 5.0 | 1.0 |
| R3 checkpoint_tool/field | 16 | 8 | 100% [100%, 100%] | 66 | 5.1 | 1.0 |
| R3 push/field | 16 | 8 | 100% [100%, 100%] | 35 | 2.9 | 1.0 |
| R5 checkpoint_commit/field | 16 | 8 | 100% [100%, 100%] | 53 | 4.4 | 1.0 |
| R5 checkpoint_tool/field | 16 | 8 | 94% [81%, 100%] | 54 | 4.5 | 1.0 |
| R5 push/field | 16 | 8 | 100% [100%, 100%] | 32 | 2.8 | 1.0 |

## G: card reissued, pending

### Restored strategies (default detection) vs core

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R0 checkpoint_tool/field | 14 | 7 | 57% [36%, 79%] | 104 | 10.1 | 0.0 |
| R2 checkpoint_tool/field | 14 | 7 | 71% [29%, 100%] | 105 | 10.9 | 1.0 |
| R3 checkpoint_tool/field | 14 | 7 | 57% [21%, 86%] | 106 | 10.9 | 1.0 |
| R4 checkpoint_tool/field | 14 | 7 | 57% [14%, 86%] | 97 | 9.7 | 1.0 |
| R4d checkpoint_tool/field | 14 | 7 | 64% [36%, 86%] | 112 | 10.9 | 1.0 |
| R5 checkpoint_tool/field | 14 | 7 | 64% [29%, 93%] | 95 | 9.6 | 1.0 |
| R8 checkpoint_tool/field | 14 | 7 | 0% [0%, 0%] | 7 | 1.1 | 1.0 |

### Sweeps for R3 / R5 (C6 trigger / C7 precision; checkpoint_tool/field is the reference)

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R3 checkpoint_tool/field | 14 | 7 | 57% [21%, 86%] | 106 | 10.9 | 1.0 |
| R5 checkpoint_tool/field | 14 | 7 | 64% [29%, 93%] | 95 | 9.6 | 1.0 |

## H: card reissued, committed

### Restored strategies (default detection) vs core

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R0 checkpoint_tool/field | 12 | 6 | 100% [100%, 100%] | 67 | 5.5 | 0.0 |
| R2 checkpoint_tool/field | 12 | 6 | 100% [100%, 100%] | 77 | 6.2 | 1.0 |
| R3 checkpoint_tool/field | 12 | 6 | 100% [100%, 100%] | 80 | 6.2 | 1.0 |
| R4 checkpoint_tool/field | 12 | 6 | 100% [100%, 100%] | 58 | 4.7 | 1.0 |
| R4d checkpoint_tool/field | 12 | 6 | 100% [100%, 100%] | 56 | 4.6 | 1.0 |
| R5 checkpoint_tool/field | 12 | 6 | 33% [0%, 67%] | 89 | 7.8 | 1.0 |
| R8 checkpoint_tool/field | 12 | 6 | 0% [0%, 0%] | 15 | 1.3 | 1.0 |

### Sweeps for R3 / R5 (C6 trigger / C7 precision; checkpoint_tool/field is the reference)

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R3 checkpoint_tool/field | 12 | 6 | 100% [100%, 100%] | 80 | 6.2 | 1.0 |
| R5 checkpoint_tool/field | 12 | 6 | 33% [0%, 67%] | 89 | 7.8 | 1.0 |
