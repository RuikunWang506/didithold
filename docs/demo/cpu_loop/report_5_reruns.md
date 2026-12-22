# didithold report: CPU demo loop (digits, 100 tries)

**Claimed:** val_loss 0.1557 -> 0.06326, a gain of 0.0924, after at least 100 scored tries.
**Found:** 0.08601 of the claimed 0.0924 (93%) came back when the winner and the baseline were each run again (5 and 5 runs, fresh seeds). At least 0.07865 (85%) with 95% confidence. 95% interval: 0.07676 to 0.09527.

| Where the claimed gain went | Size | 95% interval | Share |
|---|---|---|---|
| Seed luck (gone when the same code is run again) | 0.006383 | -0.002872 to 0.01564 | 7% |
| Came back on rerun | 0.08601 | 0.07676 to 0.09527 | 93% |

| Check | Verdict | In plain words |
|---|---|---|
| 1. Every try counted | holds | 100 scored tries: 16 kept, 84 discarded. 0 more crashed. Log and git agree. The count is a lower bound. |
| 2. Rules before results | not checked | Not built yet in this version. |
| 3. Can the test tell | holds | One run moves by about 0.007465 (5 reruns of the baseline; the true value is between 0.004473 and 0.02145 with 95% confidence). A single keep-or-discard comparison can see a step of 0.01737 or more. 15 of 16 kept steps were smaller, and 43 of 84 discarded tries lost by less than that. |
| 4. Winner adjusted for the search | holds | 0.08601 of the claimed 0.0924 (93%) came back when the winner and the baseline were each run again (5 and 5 runs, fresh seeds). At least 0.07865 (85%) with 95% confidence. 95% interval: 0.07676 to 0.09527. Luck alone over 100 tries would give about 0.01875 under normal noise; the claimed 0.0924 is larger (p = 0.007). This figure assumes normal noise and is not a verdict. |
| 5. Final test, used once | not checked | Not built yet in this version. |

The last 3 tries kept nothing.

**Limits of this report**
- It counts only recorded tries. Tries the loop did not log make the luck larger than shown.
- 5 reruns give a rough noise value: the true noise is between 0.004473 and 0.02145 with 95% confidence.
- The reruns use the same validation data the loop used. They measure luck in the random seed, not luck in the choice of validation items; that needs a final test on unseen data.
- The number of reruns was fixed before looking. Rerunning until the verdict changes is a search of its own.
