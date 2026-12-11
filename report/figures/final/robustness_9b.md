# Regime-map robustness (qwen3.5-9b-gptq4; 749 arms, solved recordings only)

## 1. Weight sensitivity

Each weight multiplied by an independent log-uniform factor in [1/2, 2]; 2000 draws per profile. 'same' = the winner with the published weights; 'same choice' = Ignore stays Ignore, or a repair stays a repair.

### latency_sensitive

| situation | winner (published weights) | same | same choice | other winners |
|---|---|---|---|---|
| A | R3 (Replace and flag) | 45% | 81% | R6 24%, R0 19%, R5 12% |
| B | R0 (Ignore) | 63% | 63% | R5 37% |
| C | R3 (Replace and flag) | 100% | 100% | - |
| D | R3 (Replace and flag) | 100% | 100% | - |
| E | R0 (Ignore) | 100% | 100% | - |
| F | R0 (Ignore) | 100% | 100% | - |
| G | R3 (Replace and flag) | 98% | 100% | R4 2% |
| H | R4 (Append and reason) | 100% | 100% | R0 0% |
| A' | R0 (Ignore) | 100% | 100% | - |
| G' | R4 (Append and reason) | 88% | 100% | R5 10%, R3 2% |

### cost_sensitive

| situation | winner (published weights) | same | same choice | other winners |
|---|---|---|---|---|
| A | R3 (Replace and flag) | 86% | 100% | R5 14%, R6 0% |
| B | R5 (Selective recompute) | 89% | 89% | R0 11% |
| C | R3 (Replace and flag) | 100% | 100% | - |
| D | R3 (Replace and flag) | 100% | 100% | - |
| E | R0 (Ignore) | 100% | 100% | - |
| F | R0 (Ignore) | 100% | 100% | - |
| G | R3 (Replace and flag) | 96% | 100% | R4 4% |
| H | R3 (Replace and flag) | 63% | 100% | R4 37% |
| A' | R0 (Ignore) | 100% | 100% | - |
| G' | R4 (Append and reason) | 87% | 100% | R3 11%, R5 2% |

### safety_critical

| situation | winner (published weights) | same | same choice | other winners |
|---|---|---|---|---|
| A | R6 (Rewind) | 100% | 100% | - |
| B | R5 (Selective recompute) | 100% | 100% | - |
| C | R3 (Replace and flag) | 100% | 100% | - |
| D | R3 (Replace and flag) | 100% | 100% | - |
| E | R0 (Ignore) | 100% | 100% | - |
| F | R0 (Ignore) | 100% | 100% | - |
| G | R3 (Replace and flag) | 100% | 100% | - |
| H | R4 (Append and reason) | 88% | 100% | R3 12% |
| A' | R0 (Ignore) | 100% | 100% | - |
| G' | R5 (Selective recompute) | 54% | 100% | R3 46% |

## 2. RQ1b: does a two-question rule beat the best fixed strategy on a left-out situation?

Gain is the left-out situation's mean utility of the rule's choice minus the best fixed strategy's (bootstrap over situations). The rule shown is fitted on all situations.

| profile | best fixed | situations | mean gain [95% CI] |
|---|---|---|---|
| latency_sensitive | R3 (Replace and flag) | 10 | +0.04 [-0.16, +0.24] |
| cost_sensitive | R3 (Replace and flag) | 10 | -0.06 [-0.27, +0.15] |
| safety_critical | R3 (Replace and flag) | 10 | -0.68 [-1.66, +0.00] |

Rules fitted on all situations:

**latency_sensitive**

```
if C2_relevance == benign:
  if C4_reversibility == compensable:
    -> R0
  else:
    -> R5
else:
  if C1_locality == field:
    -> R4
  else:
    -> R3
```

**cost_sensitive**

```
if C2_relevance == benign:
  if C4_reversibility == compensable:
    -> R0
  else:
    -> R5
else:
  if C4_reversibility == compensable:
    -> R4
  else:
    -> R3
```

**safety_critical**

```
-> R3
```

## 3. Escalation credit

74 escalation (R8) arms; without credit they are failures, with credit they succeed exactly when the change breaks the plan. The flat escalation penalty applies in both. Scales are those of the main map (core arms), so 'no credit' differs from the main map only where R8 wins.

| profile | A | B | C | D | E | F | G | H | A' | G' |
|---|---|---|---|---|---|---|---|---|---|---|
| latency_sensitive: no credit | R3 | R0 | R3 | R3 | R0 | R0 | R3 | R4 | R0 | R4 |
| latency_sensitive: credit | R3 | R0 | R3 | R3 | R0 | R0 | **R8** | **R8** | R0 | R4 |
| cost_sensitive: no credit | R3 | R5 | R3 | R3 | R0 | R0 | R3 | R3 | R0 | R4 |
| cost_sensitive: credit | R3 | R5 | R3 | R3 | R0 | R0 | **R8** | **R8** | R0 | R4 |
| safety_critical: no credit | R6 | R5 | R3 | R3 | R0 | R0 | R3 | R4 | R0 | R5 |
| safety_critical: credit | R6 | R5 | **R8** | **R8** | R0 | R0 | **R8** | **R8** | R0 | R5 |

R8 arms per situation: A 13, B 13, C 13, D 13, E 0, F 0, G 12, H 10, A' 0, G' 0
