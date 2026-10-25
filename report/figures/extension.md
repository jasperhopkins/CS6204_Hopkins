# L1 extension (qwen3.5-9b-gptq4; solved recordings only)

extension arms: 144 on 4 tasks

## A: address change, pending

### Restored strategies (default detection) vs core

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R0 checkpoint_tool/field | 4 | 4 | 75% [25%, 100%] | 164 | 13.5 | 0.0 |
| R2 checkpoint_tool/field | 4 | 4 | 75% [25%, 100%] | 222 | 18.5 | 1.0 |
| R3 checkpoint_tool/field | 4 | 4 | 100% [100%, 100%] | 216 | 18.5 | 1.0 |
| R4 checkpoint_tool/field | 4 | 4 | 50% [0%, 100%] | 131 | 12.8 | 1.0 |
| R4d checkpoint_tool/field | 4 | 4 | 75% [25%, 100%] | 187 | 15.0 | 1.0 |
| R5 checkpoint_tool/field | 4 | 4 | 100% [100%, 100%] | 141 | 14.0 | 1.0 |
| R8 checkpoint_tool/field | 4 | 4 | 0% [0%, 0%] | 9 | 1.2 | 1.0 |

### Sweeps for R3 / R5 (C6 trigger / C7 precision; checkpoint_tool/field is the reference)

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R3 checkpoint_commit/field | 4 | 4 | 75% [25%, 100%] | 237 | 19.8 | 1.0 |
| R3 checkpoint_tool/field | 4 | 4 | 100% [100%, 100%] | 216 | 18.5 | 1.0 |
| R3 checkpoint_tool/predicate | 4 | 4 | 50% [0%, 100%] | 162 | 13.8 | 0.0 |
| R3 checkpoint_tool/resource | 4 | 4 | 100% [100%, 100%] | 147 | 13.5 | 1.0 |
| R3 push/field | 4 | 4 | 50% [0%, 100%] | 148 | 13.2 | 1.0 |
| R5 checkpoint_commit/field | 4 | 4 | 75% [25%, 100%] | 185 | 15.8 | 1.0 |
| R5 checkpoint_tool/field | 4 | 4 | 100% [100%, 100%] | 141 | 14.0 | 1.0 |
| R5 checkpoint_tool/predicate | 4 | 4 | 75% [25%, 100%] | 178 | 15.8 | 0.0 |
| R5 checkpoint_tool/resource | 4 | 4 | 75% [25%, 100%] | 249 | 19.5 | 1.0 |
| R5 push/field | 4 | 4 | 75% [25%, 100%] | 187 | 16.0 | 1.0 |

## B: address change, committed

### Restored strategies (default detection) vs core

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R0 checkpoint_tool/field | 4 | 4 | 75% [25%, 100%] | 64 | 4.2 | 0.0 |
| R2 checkpoint_tool/field | 4 | 4 | 100% [100%, 100%] | 78 | 5.2 | 1.0 |
| R3 checkpoint_tool/field | 4 | 4 | 25% [0%, 75%] | 93 | 6.0 | 1.0 |
| R4 checkpoint_tool/field | 4 | 4 | 100% [100%, 100%] | 75 | 5.2 | 1.0 |
| R4d checkpoint_tool/field | 4 | 4 | 75% [25%, 100%] | 65 | 4.5 | 1.0 |
| R5 checkpoint_tool/field | 4 | 4 | 100% [100%, 100%] | 81 | 5.8 | 1.0 |
| R8 checkpoint_tool/field | 4 | 4 | 0% [0%, 0%] | 25 | 1.2 | 1.0 |

### Sweeps for R3 / R5 (C6 trigger / C7 precision; checkpoint_tool/field is the reference)

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R3 checkpoint_commit/field | 4 | 4 | 25% [0%, 75%] | 89 | 6.2 | 1.0 |
| R3 checkpoint_tool/field | 4 | 4 | 25% [0%, 75%] | 93 | 6.0 | 1.0 |
| R3 push/field | 4 | 4 | 75% [25%, 100%] | 46 | 3.5 | 1.0 |
| R5 checkpoint_commit/field | 4 | 4 | 75% [25%, 100%] | 73 | 4.5 | 1.0 |
| R5 checkpoint_tool/field | 4 | 4 | 100% [100%, 100%] | 81 | 5.8 | 1.0 |
| R5 push/field | 4 | 4 | 75% [25%, 100%] | 70 | 4.5 | 1.0 |

## C: tool rename, pending

### Restored strategies (default detection) vs core

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R0 checkpoint_tool/field | 4 | 4 | 0% [0%, 0%] | 113 | 8.2 | 0.0 |
| R2 checkpoint_tool/field | 4 | 4 | 25% [0%, 75%] | 94 | 6.5 | 1.0 |
| R3 checkpoint_tool/field | 4 | 4 | 100% [100%, 100%] | 105 | 7.2 | 1.0 |
| R4 checkpoint_tool/field | 4 | 4 | 100% [100%, 100%] | 116 | 7.5 | 1.0 |
| R4d checkpoint_tool/field | 4 | 4 | 50% [0%, 100%] | 115 | 7.2 | 1.0 |
| R5 checkpoint_tool/field | 4 | 4 | 75% [25%, 100%] | 98 | 7.0 | 1.0 |
| R8 checkpoint_tool/field | 4 | 4 | 0% [0%, 0%] | 29 | 1.8 | 1.0 |

### Sweeps for R3 / R5 (C6 trigger / C7 precision; checkpoint_tool/field is the reference)

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R3 checkpoint_commit/field | 4 | 4 | 50% [0%, 100%] | 139 | 9.8 | 0.8 |
| R3 checkpoint_tool/field | 4 | 4 | 100% [100%, 100%] | 105 | 7.2 | 1.0 |
| R3 checkpoint_tool/predicate | 4 | 4 | 50% [0%, 100%] | 97 | 6.5 | 1.0 |
| R3 checkpoint_tool/resource | 4 | 4 | 100% [100%, 100%] | 100 | 7.0 | 1.0 |
| R3 push/field | 4 | 4 | 75% [25%, 100%] | 82 | 5.8 | 1.0 |
| R5 checkpoint_commit/field | 4 | 4 | 25% [0%, 75%] | 236 | 17.0 | 0.5 |
| R5 checkpoint_tool/field | 4 | 4 | 75% [25%, 100%] | 98 | 7.0 | 1.0 |
| R5 checkpoint_tool/predicate | 4 | 4 | 75% [25%, 100%] | 88 | 6.2 | 1.0 |
| R5 checkpoint_tool/resource | 4 | 4 | 100% [100%, 100%] | 110 | 7.2 | 1.0 |
| R5 push/field | 4 | 4 | 50% [0%, 100%] | 78 | 5.8 | 1.0 |

## D: tool rename, committed

### Restored strategies (default detection) vs core

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R0 checkpoint_tool/field | 4 | 4 | 0% [0%, 0%] | 81 | 5.0 | 0.0 |
| R2 checkpoint_tool/field | 4 | 4 | 75% [25%, 100%] | 82 | 5.8 | 1.0 |
| R3 checkpoint_tool/field | 4 | 4 | 75% [25%, 100%] | 85 | 5.2 | 1.0 |
| R4 checkpoint_tool/field | 4 | 4 | 75% [25%, 100%] | 100 | 6.0 | 1.0 |
| R4d checkpoint_tool/field | 4 | 4 | 75% [25%, 100%] | 116 | 6.8 | 1.0 |
| R5 checkpoint_tool/field | 4 | 4 | 100% [100%, 100%] | 103 | 7.0 | 1.0 |
| R8 checkpoint_tool/field | 4 | 4 | 0% [0%, 0%] | 13 | 1.0 | 1.0 |

### Sweeps for R3 / R5 (C6 trigger / C7 precision; checkpoint_tool/field is the reference)

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R3 checkpoint_commit/field | 4 | 4 | 25% [0%, 75%] | 120 | 9.2 | 0.8 |
| R3 checkpoint_tool/field | 4 | 4 | 75% [25%, 100%] | 85 | 5.2 | 1.0 |
| R3 push/field | 4 | 4 | 75% [25%, 100%] | 65 | 3.8 | 1.0 |
| R5 checkpoint_commit/field | 4 | 4 | 50% [0%, 100%] | 104 | 7.8 | 0.8 |
| R5 checkpoint_tool/field | 4 | 4 | 100% [100%, 100%] | 103 | 7.0 | 1.0 |
| R5 push/field | 4 | 4 | 50% [0%, 100%] | 91 | 6.0 | 1.0 |
