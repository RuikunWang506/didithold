# didithold report: CPU demo loop, the first 10 of the saved reruns (seeds 1001 to 1010)

**Claimed:** val_loss 0.1557 -> 0.06326, a gain of 0.0924, after at least 100 scored tries.
**Found:** 0.08443 of the claimed 0.0924 (91%) came back when the winner and the baseline were each run again (10 and 10 runs, fresh seeds). At least 0.07667 (83%) with 95% confidence. 95% interval: 0.075 to 0.09386.

| Where the claimed gain went | Size | 95% interval | Share |
|---|---|---|---|
| Seed luck (gone when the same code is run again) | 0.007971 | -0.001458 to 0.0174 | 9% |
| Came back on rerun | 0.08443 | 0.075 to 0.09386 | 91% |

| The reruns | Runs | Average | Median | Best | Worst | Spread (sd) |
|---|---|---|---|---|---|---|
| Baseline | 10 | 0.165 | 0.1657 | 0.1538 | 0.176 | 0.007293 |
| Winner | 10 | 0.0806 | 0.07622 | 0.06924 | 0.1101 | 0.01193 |

Baseline reruns, best first: 0.1538, 0.157, 0.159, 0.1611, 0.163, 0.1684, 0.1688, 0.1713, 0.1719, 0.176.
Winner reruns, best first: 0.06924, 0.07141, 0.07603, 0.0761, 0.07615, 0.07629, 0.07709, 0.08304, 0.09061, 0.1101.

In a typical run (the medians) the gain is 0.08949, 97% of the claim.

| Check | Verdict | In plain words |
|---|---|---|
| 1. Every try counted | could not tell | 100 scored tries: 16 kept, 84 discarded. 0 more crashed. Only the log was read; git was not checked. The count is a lower bound. |
| 2. Rules before results | not checked | Not built yet in this version. |
| 3. Can the test tell | holds | One run moves by about 0.007293 (10 reruns of the baseline; the true value is between 0.005016 and 0.01331 with 95% confidence). A single keep-or-discard comparison can see a step of 0.01696 or more. 15 of 16 kept steps were smaller, and 42 of 84 discarded tries lost by less than that. |
| 4. Winner adjusted for the search | holds | 0.08443 of the claimed 0.0924 (91%) came back when the winner and the baseline were each run again (10 and 10 runs, fresh seeds). At least 0.07667 (83%) with 95% confidence. 95% interval: 0.075 to 0.09386. Luck alone over 100 tries would give about 0.01831 under normal noise; the claimed 0.0924 is larger (p < 0.001). This figure assumes normal noise and is not a verdict. |
| 5. Final test, used once | not checked | Not built yet in this version. |

The last 3 tries kept nothing.

**Limits of this report**
- It counts only recorded tries. Tries the loop did not log make the luck larger than shown.
- 10 reruns give a rough noise value: the true noise is between 0.005016 and 0.01331 with 95% confidence.
- 10 reruns cannot see rare bad runs. A setting that fails one time in ten shows no failure in 10 reruns 35% of the time, and the average and its interval are then too favourable. Read the worst run and the median beside the average.
- The reruns use the same validation data the loop used. They measure luck in the random seed, not luck in the choice of validation items; that needs a final test on unseen data.
- The number of reruns was fixed before looking. Rerunning until the verdict changes is a search of its own.
