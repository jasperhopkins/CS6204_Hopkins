# Regime-map robustness (deepseek-v4.1-flash; 911 arms, solved recordings only)

## 1. Weight sensitivity

Each weight multiplied by an independent log-uniform factor in [1/2, 2]; 2000 draws per profile. 'same' = the winner with the published weights; 'same choice' = Ignore stays Ignore, or a repair stays a repair.

### latency_sensitive

| situation | winner (published weights) | same | same choice | other winners |
|---|---|---|---|---|
| A | R4 (Append and reason) | 100% | 100% | - |
| B | R0 (Ignore) | 100% | 100% | - |
| C | R5 (Selective recompute) | 100% | 100% | - |
| D | R3 (Replace and flag) | 87% | 100% | R4 13% |
| E | R0 (Ignore) | 100% | 100% | - |
| F | R0 (Ignore) | 100% | 100% | - |
| G | R6 (Rewind) | 85% | 100% | R5 15% |
| H | R4 (Append and reason) | 100% | 100% | - |
| A' | R0 (Ignore) | 100% | 100% | - |
| G' | R4 (Append and reason) | 100% | 100% | - |

### cost_sensitive

| situation | winner (published weights) | same | same choice | other winners |
|---|---|---|---|---|
| A | R4 (Append and reason) | 100% | 100% | - |
| B | R0 (Ignore) | 100% | 100% | - |
| C | R5 (Selective recompute) | 100% | 100% | - |
| D | R3 (Replace and flag) | 100% | 100% | - |
| E | R0 (Ignore) | 100% | 100% | - |
| F | R0 (Ignore) | 100% | 100% | - |
| G | R6 (Rewind) | 89% | 100% | R4 11% |
| H | R0 (Ignore) | 51% | 51% | R4 49% |
| A' | R0 (Ignore) | 100% | 100% | - |
| G' | R4 (Append and reason) | 100% | 100% | - |

### safety_critical

| situation | winner (published weights) | same | same choice | other winners |
|---|---|---|---|---|
| A | R4 (Append and reason) | 100% | 100% | - |
| B | R0 (Ignore) | 100% | 100% | - |
| C | R5 (Selective recompute) | 100% | 100% | - |
| D | R3 (Replace and flag) | 100% | 100% | - |
| E | R0 (Ignore) | 100% | 100% | - |
| F | R0 (Ignore) | 100% | 100% | - |
| G | R6 (Rewind) | 100% | 100% | - |
| H | R4 (Append and reason) | 94% | 94% | R0 6% |
| A' | R0 (Ignore) | 100% | 100% | - |
| G' | R4 (Append and reason) | 100% | 100% | - |

## 2. RQ1b: does a two-question rule beat the best fixed strategy on a left-out situation?

Gain is the left-out situation's mean utility of the rule's choice minus the best fixed strategy's (bootstrap over situations). The rule shown is fitted on all situations.

| profile | best fixed | situations | mean gain [95% CI] |
|---|---|---|---|
| latency_sensitive | R4 (Append and reason) | 10 | -0.98 [-2.30, -0.01] |
| cost_sensitive | R4 (Append and reason) | 10 | -0.30 [-1.07, +0.18] |
| safety_critical | R4 (Append and reason) | 10 | -1.23 [-2.56, -0.19] |

Rules fitted on all situations:

**latency_sensitive**

```
if C1_locality == field:
  if C3_timing == committed:
    -> R0
  else:
    -> R4
else:
  if C2_relevance == benign:
    -> R0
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
  if C2_relevance == benign:
    -> R0
  else:
    -> R3
```

**safety_critical**

```
if C1_locality == field:
  if C3_timing == pending:
    -> R6
  else:
    -> R4
else:
  if C2_relevance == benign:
    -> R0
  else:
    -> R3
```

## 3. Escalation credit

90 escalation (R8) arms; without credit they are failures, with credit they succeed exactly when the change breaks the plan. The flat escalation penalty applies in both. Scales are those of the main map (core arms), so 'no credit' differs from the main map only where R8 wins.

| profile | A | B | C | D | E | F | G | H | A' | G' |
|---|---|---|---|---|---|---|---|---|---|---|
| latency_sensitive: no credit | R4 | R0 | R5 | R3 | R0 | R0 | R6 | R4 | R0 | R4 |
| latency_sensitive: credit | R4 | R0 | R5 | R3 | R0 | R0 | **R8** | R4 | R0 | R4 |
| cost_sensitive: no credit | R4 | R0 | R5 | R3 | R0 | R0 | R6 | R0 | R0 | R4 |
| cost_sensitive: credit | R4 | R0 | R5 | R3 | R0 | R0 | **R8** | R0 | R0 | R4 |
| safety_critical: no credit | R4 | R0 | R5 | R3 | R0 | R0 | R6 | R4 | R0 | R4 |
| safety_critical: credit | R4 | R0 | R5 | R3 | R0 | R0 | **R8** | R4 | R0 | R4 |

R8 arms per situation: A 16, B 16, C 16, D 16, E 0, F 0, G 14, H 12, A' 0, G' 0
