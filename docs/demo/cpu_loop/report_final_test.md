# didithold report: CPU demo loop: final test (10 reruns each)

**Claimed:** val_loss 0.1557 -> 0.06326, a gain of 0.0924, after at least 100 scored tries.
**Found:** 0.08443 of the claimed 0.0924 (91%) came back when the winner and the baseline were each run again (10 and 10 runs, fresh seeds). At least 0.07667 (83%) with 95% confidence. 95% interval (two-sided): 0.075 to 0.09386.
**Final test:** On the final set (the 397 digits images that prepare.py holds back as the split named final; sealed after the run) the gain is 0.06118 (66% of the claim). At least 0.0535 with 95% confidence. 95% interval (two-sided): 0.05172 to 0.07064. First and only use. The two sets are not equally hard: the baseline scores 0.165 on the validation set and 0.1185 on the final set, so sizes on the two are not directly comparable. As a share of the baseline's own score, the gain is 51% on the validation set (rerun) and 52% on the final set.

| Where the claimed gain went | Size | 95% interval | Share |
|---|---|---|---|
| Seed luck (gone when the same code is run again) | 0.007971 | -0.001458 to 0.0174 | 9% |
| Difference between the two sets (not only fitting: they are not equally hard) | 0.02325 | 0.01474 to 0.03176 | 25% |
| Survives on the final test | 0.06118 | 0.05172 to 0.07064 | 66% |

| The gain as a share of the baseline's own score on the same set | |
|---|---|
| Claimed in the log (validation set, the loop's seed) | 59% |
| On rerun (validation set, fresh seeds) | 51% |
| On the final set (fresh seeds) | 52% |

| The reruns | Runs | Average | Median | Best | Worst | Spread (sd) |
|---|---|---|---|---|---|---|
| Baseline | 10 | 0.165 | 0.1657 | 0.1538 | 0.176 | 0.007293 |
| Winner | 10 | 0.0806 | 0.07622 | 0.06924 | 0.1101 | 0.01193 |

Baseline reruns, best first: 0.1538, 0.157, 0.159, 0.1611, 0.163, 0.1684, 0.1688, 0.1713, 0.1719, 0.176.
Winner reruns, best first: 0.06924, 0.07141, 0.07603, 0.0761, 0.07615, 0.07629, 0.07709, 0.08304, 0.09061, 0.1101.

In a typical run (the medians) the gain is 0.08949, 97% of the claim.

| Check | Verdict | In plain words |
|---|---|---|
| 1. Every try counted | holds | 100 scored tries: 16 kept, 84 discarded. 0 more crashed. Log and git agree. The count is a lower bound. |
| 2. Rules before results | holds | prepare.py unchanged from the baseline to the end of the run (16 commits). No protocol was committed before the run. |
| 3. Can the test tell | could not tell | One run moves by about 0.007293 (10 reruns of the baseline; if the noise is normal, the true value is between 0.005016 and 0.01331 with 95% confidence). A single keep-or-discard comparison can see a step of 0.01891 or more. 15 of 16 kept steps were smaller, and they carry 71% of the claimed gain. 45 of 84 discarded tries lost by less than that. A step too small to see is not a step that was luck: it is one the loop could not check with a single run. More than half of the claim was collected in steps the loop could not tell from noise. |
| 4. Winner adjusted for the search | holds | 0.08443 of the claimed 0.0924 (91%) came back when the winner and the baseline were each run again (10 and 10 runs, fresh seeds). At least 0.07667 (83%) with 95% confidence. 95% interval (two-sided): 0.075 to 0.09386. Luck alone over 100 tries would give about 0.01883 (run noise 0.007293, the baseline's); the claimed 0.0924 is larger (p < 0.001). This assumes normal noise, the same for every try, and is not a verdict. |
| 5. Final test, used once | holds | On the final set (the 397 digits images that prepare.py holds back as the split named final; sealed after the run) the gain is 0.06118 (66% of the claim). At least 0.0535 with 95% confidence. 95% interval (two-sided): 0.05172 to 0.07064. First and only use. The two sets are not equally hard: the baseline scores 0.165 on the validation set and 0.1185 on the final set, so sizes on the two are not directly comparable. As a share of the baseline's own score, the gain is 51% on the validation set (rerun) and 52% on the final set. |

The last 3 tries kept nothing.

**Limits of this report**
- It counts only recorded tries. Tries the loop did not log make the luck larger than shown.
- 10 reruns give a rough noise value: if the noise is normal, the true noise is between 0.005016 and 0.01331 with 95% confidence. With heavy tails or rare bad runs that interval is too narrow.
- 10 reruns cannot see rare bad runs. A setting that fails one time in ten shows no failure in 10 reruns 35% of the time, and the average and its interval are then too favourable. Read the worst run and the median beside the average.
- The reruns use the same validation data the loop used. They measure luck in the random seed, not luck in the choice of validation items; that needs a final test on unseen data.
- The number of reruns was fixed before looking. Rerunning until the verdict changes is a search of its own.
- The interval for the final test covers run-to-run noise. It does not cover the chance choice of items in the final set: with one number per run, it is about this final set and not about all data like it.
- A final set is only as good as its isolation. The tool looked for its name in the run's code. It cannot prove the loop never read it.
