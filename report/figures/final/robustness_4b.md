# Regime-map robustness (qwen3.5-4b; 192 arms, solved recordings only)

## 1. Weight sensitivity

Each weight multiplied by an independent log-uniform factor in [1/2, 2]; 2000 draws per profile. 'same' = the winner with the published weights; 'same choice' = Ignore stays Ignore, or a repair stays a repair.

### latency_sensitive

| situation | winner (published weights) | same | same choice | other winners |
|---|---|---|---|---|
| A | R4 (Append and reason) | 83% | 100% | R7 17% |
| B | R5 (Selective recompute) | 100% | 100% | - |
| C | R3 (Replace and flag) | 100% | 100% | - |
| D | R5 (Selective recompute) | 100% | 100% | - |

### cost_sensitive

| situation | winner (published weights) | same | same choice | other winners |
|---|---|---|---|---|
| A | R4 (Append and reason) | 100% | 100% | - |
| B | R5 (Selective recompute) | 100% | 100% | - |
| C | R3 (Replace and flag) | 100% | 100% | - |
| D | R5 (Selective recompute) | 100% | 100% | - |

### safety_critical

| situation | winner (published weights) | same | same choice | other winners |
|---|---|---|---|---|
| A | R7 (Fork) | 61% | 100% | R4 39% |
| B | R5 (Selective recompute) | 100% | 100% | - |
| C | R3 (Replace and flag) | 100% | 100% | - |
| D | R5 (Selective recompute) | 100% | 100% | - |

## 2. RQ1b: does a two-question rule beat the best fixed strategy on a left-out situation?

Gain is the left-out situation's mean utility of the rule's choice minus the best fixed strategy's (bootstrap over situations). The rule shown is fitted on all situations.

| profile | best fixed | situations | mean gain [95% CI] |
|---|---|---|---|
| latency_sensitive | R5 (Selective recompute) | 4 | +0.00 [+0.00, +0.00] |
| cost_sensitive | R5 (Selective recompute) | 4 | +0.00 [+0.00, +0.00] |
| safety_critical | R5 (Selective recompute) | 4 | +0.00 [+0.00, +0.00] |

Rules fitted on all situations:

**latency_sensitive**

```
if C1_locality == field:
  -> R5
else:
  -> R3
```

**cost_sensitive**

```
if C1_locality == field:
  -> R5
else:
  -> R3
```

**safety_critical**

```
if C1_locality == field:
  -> R5
else:
  -> R3
```
