# L1 extension (qwen3.5-9b-gptq4; solved recordings only)

extension arms: 534 on 8 tasks, 13 recordings

## A: address change, pending

### Restored strategies (default detection) vs core

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R0 checkpoint_tool/field | 13 | 8 | 69% [46%, 91%] | 195 | 15.1 | 0.0 |
| R2 checkpoint_tool/field | 13 | 8 | 77% [55%, 100%] | 190 | 16.5 | 1.0 |
| R3 checkpoint_tool/field | 13 | 8 | 77% [54%, 94%] | 212 | 17.8 | 1.0 |
| R4 checkpoint_tool/field | 13 | 8 | 62% [43%, 82%] | 185 | 15.4 | 1.0 |
| R4d checkpoint_tool/field | 13 | 8 | 69% [38%, 93%] | 171 | 14.8 | 1.0 |
| R5 checkpoint_tool/field | 13 | 8 | 69% [42%, 92%] | 188 | 16.0 | 1.0 |
| R8 checkpoint_tool/field | 13 | 8 | 0% [0%, 0%] | 9 | 1.2 | 1.0 |

### Sweeps for R3 / R5 (C6 trigger / C7 precision; checkpoint_tool/field is the reference)

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R3 checkpoint_commit/field | 13 | 8 | 62% [29%, 92%] | 213 | 17.6 | 1.0 |
| R3 checkpoint_tool/field | 13 | 8 | 77% [54%, 94%] | 212 | 17.8 | 1.0 |
| R3 checkpoint_tool/predicate | 13 | 8 | 62% [33%, 91%] | 171 | 14.6 | 0.0 |
| R3 checkpoint_tool/resource | 13 | 8 | 85% [62%, 100%] | 173 | 15.6 | 1.0 |
| R3 push/field | 13 | 8 | 62% [33%, 91%] | 154 | 13.5 | 1.0 |
| R5 checkpoint_commit/field | 13 | 8 | 69% [38%, 93%] | 202 | 16.4 | 1.0 |
| R5 checkpoint_tool/field | 13 | 8 | 69% [42%, 92%] | 188 | 16.0 | 1.0 |
| R5 checkpoint_tool/predicate | 13 | 8 | 54% [18%, 81%] | 184 | 15.5 | 0.0 |
| R5 checkpoint_tool/resource | 13 | 8 | 69% [38%, 93%] | 216 | 16.9 | 1.0 |
| R5 push/field | 13 | 8 | 54% [15%, 87%] | 202 | 16.2 | 1.0 |

## B: address change, committed

### Restored strategies (default detection) vs core

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R0 checkpoint_tool/field | 13 | 8 | 77% [46%, 100%] | 71 | 5.0 | 0.0 |
| R2 checkpoint_tool/field | 13 | 8 | 92% [73%, 100%] | 88 | 6.4 | 1.0 |
| R3 checkpoint_tool/field | 12 | 7 | 75% [57%, 100%] | 101 | 7.2 | 1.0 |
| R4 checkpoint_tool/field | 13 | 8 | 85% [56%, 100%] | 106 | 7.2 | 1.0 |
| R4d checkpoint_tool/field | 13 | 8 | 69% [46%, 92%] | 90 | 6.6 | 1.0 |
| R5 checkpoint_tool/field | 13 | 8 | 85% [64%, 100%] | 99 | 7.0 | 1.0 |
| R8 checkpoint_tool/field | 13 | 8 | 0% [0%, 0%] | 22 | 1.4 | 1.0 |

### Sweeps for R3 / R5 (C6 trigger / C7 precision; checkpoint_tool/field is the reference)

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R3 checkpoint_commit/field | 13 | 8 | 54% [25%, 79%] | 103 | 7.3 | 1.0 |
| R3 checkpoint_tool/field | 12 | 7 | 75% [57%, 100%] | 101 | 7.2 | 1.0 |
| R3 push/field | 13 | 8 | 85% [64%, 100%] | 76 | 5.4 | 1.0 |
| R5 checkpoint_commit/field | 13 | 8 | 92% [79%, 100%] | 90 | 6.2 | 1.0 |
| R5 checkpoint_tool/field | 13 | 8 | 85% [64%, 100%] | 99 | 7.0 | 1.0 |
| R5 push/field | 13 | 8 | 62% [38%, 83%] | 81 | 5.7 | 1.0 |

## C: tool rename, pending

### Restored strategies (default detection) vs core

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R0 checkpoint_tool/field | 13 | 8 | 0% [0%, 0%] | 145 | 10.4 | 0.0 |
| R2 checkpoint_tool/field | 13 | 8 | 54% [25%, 83%] | 110 | 7.5 | 1.0 |
| R3 checkpoint_tool/field | 13 | 8 | 85% [64%, 100%] | 113 | 8.0 | 1.0 |
| R4 checkpoint_tool/field | 13 | 8 | 85% [64%, 100%] | 135 | 8.6 | 1.0 |
| R4d checkpoint_tool/field | 13 | 8 | 69% [50%, 91%] | 123 | 8.0 | 1.0 |
| R5 checkpoint_tool/field | 13 | 8 | 69% [45%, 92%] | 115 | 8.0 | 1.0 |
| R8 checkpoint_tool/field | 13 | 8 | 0% [0%, 0%] | 23 | 1.4 | 1.0 |

### Sweeps for R3 / R5 (C6 trigger / C7 precision; checkpoint_tool/field is the reference)

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R3 checkpoint_commit/field | 13 | 8 | 69% [50%, 91%] | 129 | 9.0 | 1.0 |
| R3 checkpoint_tool/field | 13 | 8 | 85% [64%, 100%] | 113 | 8.0 | 1.0 |
| R3 checkpoint_tool/predicate | 13 | 8 | 69% [45%, 92%] | 108 | 7.7 | 1.0 |
| R3 checkpoint_tool/resource | 13 | 8 | 69% [42%, 92%] | 120 | 8.2 | 1.0 |
| R3 push/field | 13 | 8 | 92% [79%, 100%] | 104 | 7.4 | 1.0 |
| R5 checkpoint_commit/field | 13 | 8 | 77% [50%, 100%] | 131 | 8.5 | 1.0 |
| R5 checkpoint_tool/field | 13 | 8 | 69% [45%, 92%] | 115 | 8.0 | 1.0 |
| R5 checkpoint_tool/predicate | 13 | 8 | 77% [45%, 100%] | 89 | 6.6 | 1.0 |
| R5 checkpoint_tool/resource | 13 | 8 | 85% [67%, 100%] | 115 | 7.8 | 1.0 |
| R5 push/field | 13 | 8 | 62% [38%, 83%] | 103 | 7.2 | 1.0 |

## D: tool rename, committed

### Restored strategies (default detection) vs core

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R0 checkpoint_tool/field | 13 | 8 | 8% [0%, 23%] | 143 | 9.2 | 0.0 |
| R2 checkpoint_tool/field | 13 | 8 | 77% [55%, 100%] | 92 | 6.8 | 1.0 |
| R3 checkpoint_tool/field | 13 | 8 | 85% [62%, 100%] | 100 | 6.8 | 1.0 |
| R4 checkpoint_tool/field | 13 | 8 | 77% [45%, 100%] | 112 | 7.2 | 1.0 |
| R4d checkpoint_tool/field | 13 | 8 | 85% [62%, 100%] | 134 | 8.0 | 1.0 |
| R5 checkpoint_tool/field | 13 | 8 | 85% [62%, 100%] | 106 | 7.5 | 1.0 |
| R8 checkpoint_tool/field | 13 | 8 | 0% [0%, 0%] | 16 | 1.2 | 1.0 |

### Sweeps for R3 / R5 (C6 trigger / C7 precision; checkpoint_tool/field is the reference)

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R3 checkpoint_commit/field | 13 | 8 | 85% [69%, 100%] | 94 | 6.7 | 1.0 |
| R3 checkpoint_tool/field | 13 | 8 | 85% [62%, 100%] | 100 | 6.8 | 1.0 |
| R3 push/field | 13 | 8 | 77% [46%, 100%] | 73 | 5.1 | 1.0 |
| R5 checkpoint_commit/field | 13 | 8 | 85% [67%, 100%] | 108 | 7.5 | 1.0 |
| R5 checkpoint_tool/field | 13 | 8 | 85% [62%, 100%] | 106 | 7.5 | 1.0 |
| R5 push/field | 13 | 8 | 69% [40%, 93%] | 85 | 5.8 | 1.0 |

## G: card reissued, pending

### Restored strategies (default detection) vs core

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R0 checkpoint_tool/field | 12 | 7 | 25% [8%, 42%] | 217 | 17.1 | 0.0 |
| R2 checkpoint_tool/field | 12 | 7 | 50% [17%, 83%] | 200 | 16.4 | 1.0 |
| R3 checkpoint_tool/field | 12 | 7 | 50% [23%, 82%] | 170 | 14.8 | 1.0 |
| R4 checkpoint_tool/field | 12 | 7 | 58% [27%, 85%] | 196 | 15.8 | 1.0 |
| R4d checkpoint_tool/field | 12 | 7 | 25% [0%, 57%] | 247 | 18.2 | 1.0 |
| R5 checkpoint_tool/field | 12 | 7 | 50% [23%, 75%] | 231 | 17.9 | 1.0 |
| R8 checkpoint_tool/field | 12 | 7 | 0% [0%, 0%] | 9 | 1.2 | 1.0 |

### Sweeps for R3 / R5 (C6 trigger / C7 precision; checkpoint_tool/field is the reference)

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R3 checkpoint_tool/field | 12 | 7 | 50% [23%, 82%] | 170 | 14.8 | 1.0 |
| R5 checkpoint_tool/field | 12 | 7 | 50% [23%, 75%] | 231 | 17.9 | 1.0 |

## H: card reissued, committed

### Restored strategies (default detection) vs core

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R0 checkpoint_tool/field | 10 | 6 | 40% [9%, 78%] | 85 | 5.5 | 0.0 |
| R2 checkpoint_tool/field | 10 | 6 | 50% [10%, 90%] | 143 | 8.7 | 1.0 |
| R3 checkpoint_tool/field | 10 | 6 | 60% [22%, 91%] | 120 | 8.0 | 1.0 |
| R4 checkpoint_tool/field | 10 | 6 | 60% [22%, 91%] | 114 | 7.2 | 1.0 |
| R4d checkpoint_tool/field | 10 | 6 | 60% [38%, 82%] | 111 | 7.2 | 1.0 |
| R5 checkpoint_tool/field | 10 | 6 | 30% [9%, 57%] | 120 | 9.5 | 1.0 |
| R8 checkpoint_tool/field | 10 | 6 | 0% [0%, 0%] | 26 | 1.5 | 1.0 |

### Sweeps for R3 / R5 (C6 trigger / C7 precision; checkpoint_tool/field is the reference)

| arm | n | tasks | success | tokens k | steps | detections |
|---|---|---|---|---|---|---|
| R3 checkpoint_tool/field | 10 | 6 | 60% [22%, 91%] | 120 | 8.0 | 1.0 |
| R5 checkpoint_tool/field | 10 | 6 | 30% [9%, 57%] | 120 | 9.5 | 1.0 |
