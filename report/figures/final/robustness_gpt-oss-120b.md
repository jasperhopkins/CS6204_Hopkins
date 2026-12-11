# Regime-map robustness (gpt-oss-120b; 510 arms, solved recordings only)

## 1. Weight sensitivity

Each weight multiplied by an independent log-uniform factor in [1/2, 2]; 2000 draws per profile. 'same' = the winner with the published weights; 'same choice' = Ignore stays Ignore, or a repair stays a repair.

### latency_sensitive

| situation | winner (published weights) | same | same choice | other winners |
|---|---|---|---|---|
| A | R4 (Append and reason) | 100% | 100% | - |
| B | R0 (Ignore) | 100% | 100% | R5 0% |
| C | R3 (Replace and flag) | 100% | 100% | - |
| D | R5 (Selective recompute) | 99% | 100% | R3 1% |
| E | R3 (Replace and flag) | 98% | 100% | R4 2% |
| F | R0 (Ignore) | 100% | 100% | - |
| G | R4 (Append and reason) | 98% | 100% | R3 2% |
| H | R0 (Ignore) | 85% | 85% | R3 13%, R4 1%, R6 1% |
| A' | R0 (Ignore) | 100% | 100% | - |
| G' | R3 (Replace and flag) | 100% | 100% | - |

### cost_sensitive

| situation | winner (published weights) | same | same choice | other winners |
|---|---|---|---|---|
| A | R4 (Append and reason) | 100% | 100% | - |
| B | R0 (Ignore) | 97% | 97% | R5 3% |
| C | R3 (Replace and flag) | 100% | 100% | - |
| D | R5 (Selective recompute) | 100% | 100% | - |
| E | R3 (Replace and flag) | 100% | 100% | R4 0% |
| F | R0 (Ignore) | 100% | 100% | - |
| G | R4 (Append and reason) | 100% | 100% | - |
| H | R0 (Ignore) | 80% | 80% | R3 18%, R6 2% |
| A' | R0 (Ignore) | 100% | 100% | - |
| G' | R3 (Replace and flag) | 100% | 100% | - |

### safety_critical

| situation | winner (published weights) | same | same choice | other winners |
|---|---|---|---|---|
| A | R4 (Append and reason) | 100% | 100% | - |
| B | R0 (Ignore) | 96% | 96% | R7 4% |
| C | R3 (Replace and flag) | 100% | 100% | - |
| D | R5 (Selective recompute) | 100% | 100% | - |
| E | R3 (Replace and flag) | 100% | 100% | - |
| F | R0 (Ignore) | 100% | 100% | - |
| G | R4 (Append and reason) | 100% | 100% | - |
| H | R6 (Rewind) | 100% | 100% | - |
| A' | R0 (Ignore) | 100% | 100% | - |
| G' | R3 (Replace and flag) | 100% | 100% | - |

## 2. RQ1b: does a two-question rule beat the best fixed strategy on a left-out situation?

Gain is the left-out situation's mean utility of the rule's choice minus the best fixed strategy's (bootstrap over situations). The rule shown is fitted on all situations.

| profile | best fixed | situations | mean gain [95% CI] |
|---|---|---|---|
| latency_sensitive | R4 (Append and reason) | 10 | -0.15 [-0.59, +0.23] |
| cost_sensitive | R3 (Replace and flag) | 10 | -0.36 [-0.88, +0.09] |
| safety_critical | R7 (Fork) | 10 | +2.63 [+0.10, +5.83] |

Rules fitted on all situations:

**latency_sensitive**

```
if C2_relevance == benign:
  if C3_timing == pending:
    -> R4
  else:
    -> R0
else:
  if C1_locality == field:
    -> R4
  else:
    -> R3
```

**cost_sensitive**

```
if C1_locality == field:
  if C3_timing == committed:
    -> R0
  else:
    -> R4
else:
  -> R3
```

**safety_critical**

```
if C3_timing == committed:
  if C2_relevance == benign:
    -> R0
  else:
    -> R5
else:
  if C1_locality == field:
    -> R4
  else:
    -> R3
```

## 3. Escalation credit

50 escalation (R8) arms; without credit they are failures, with credit they succeed exactly when the change breaks the plan. The flat escalation penalty applies in both. Scales are those of the main map (core arms), so 'no credit' differs from the main map only where R8 wins.

| profile | A | B | C | D | E | F | G | H | A' | G' |
|---|---|---|---|---|---|---|---|---|---|---|
| latency_sensitive: no credit | R4 | R0 | R3 | R5 | R3 | R0 | R4 | R0 | R0 | R3 |
| latency_sensitive: credit | R4 | R0 | R3 | R5 | R3 | R0 | **R8** | **R8** | R0 | R3 |
| cost_sensitive: no credit | R4 | R0 | R3 | R5 | R3 | R0 | R4 | R0 | R0 | R3 |
| cost_sensitive: credit | R4 | R0 | **R8** | R5 | R3 | R0 | **R8** | **R8** | R0 | R3 |
| safety_critical: no credit | R4 | R0 | R3 | R5 | R3 | R0 | R4 | R6 | R0 | R3 |
| safety_critical: credit | R4 | R0 | **R8** | R5 | R3 | R0 | **R8** | **R8** | R0 | R3 |

R8 arms per situation: A 9, B 9, C 9, D 9, E 0, F 0, G 8, H 6, A' 0, G' 0
