# Demo 1: auditing a published autoresearch run, without running anything

Date: 1 Dec 2026. Tool: didithold at the commit that added this file. Cost: nothing.

**The run.** Branch `exp/H100/mar8` of [karpathy/autoresearch](https://github.com/karpathy/autoresearch/tree/exp/H100/mar8)
at commit `6c087cb`: the author's own overnight run on one H100 GPU, with its `results.tsv` committed.

**What was done.** The repository was checked for known risks before cloning, then cloned to a temporary folder. None of
its code was run. `didithold audit` read `results.tsv` and the git history. The log is not copied into this
repository: the repository's README says MIT, and it has no licence file.

```bash
git clone --single-branch --branch exp/H100/mar8 https://github.com/karpathy/autoresearch /tmp/autoresearch
```

```bash
didithold audit --repo /tmp/autoresearch --out /tmp/autoresearch-audit
```

## What the audit found

**The claim.** `val_bpb` 0.997900 at the baseline, 0.969686 at the best kept try: a gain of 0.0282 (2.8%).

**Check 1, every try counted: holds, with three notes.**

- 126 rows: the baseline, 124 scored tries and 1 crash. 22 tries were kept and 102 discarded.
- Every kept row names a commit that is on the branch, in the same order.
- **One try is not in the log.** Commit `216eeb8` ("softcap 15 to 17") is on the branch with no row; the last commit
  on the branch calls it an "interrupted" experiment and reverts it. So the run made at least 126 tries, not 125. One
  more try changes nothing below; it shows why the count is written as a lower bound.
- Two other commits have no row and are not tries: the one that adds the log, and the revert.
- **The keep rule was not strictly keep-if-better.** Row 32 ("VE gate scale 2 to 3 (flat)") scored 0.972821 against
  a best of 0.972849 and was discarded. The agent judged a gain of 0.00003 to be no gain.
- The last 7 tries kept nothing.

**Check 4, without reruns: could not tell, and one useful number.**

- **Break-even noise: 0.0109.** Luck alone over 124 tries would produce the whole claimed gain, on average, only if
  the score of one unchanged run moved by about 0.011 (1.1%) from run to run.
- The log holds one direct look at the noise. Row 16 changed only the random seed (42 to 137) and scored 0.973799
  against the incumbent's 0.973104: a difference of 0.0007 between two runs of the same code. One difference is very
  thin evidence. It implies a run noise of about 0.0005, with a 95% interval from 0.0002 to 0.0157.
- If the noise is 0.0005, luck over 124 tries would give about 0.0013, or 5% of the claim, and the claim is larger
  than luck (p = 0.04, allowing for the noise resting on a single pair). The interval's upper end is above the
  break-even value, so this one pair cannot rule luck out by itself.

```bash
didithold audit --repo /tmp/autoresearch --out /tmp/autoresearch-audit --noise 0.000491 --noise-dof 1
```

**Where the gain sits.** It depends on how far the one pair is trusted.

| | If the noise is exactly 0.0005 | Allowing for the noise resting on one pair |
|---|---|---|
| Smallest step a single comparison could see | 0.0011 | 0.0044 |
| Kept steps too small to see | 18 of 22 | 21 of 22 |
| Share of the claimed gain they carry | 27% | 58% |
| Discarded tries that lost by less than that | 67 of 102 | 95 of 102 |
| Lower bound for the winner's true gain, under the model | 0.0261 | 0.0080 |

The first column is a floor for how many steps were blind: the noise is unlikely to be smaller than one seed change
showed. The second is what the tool reports for `--noise-dof 1`, since 2 Dec 2026: a noise value from one pair is so
uncertain that the threshold has to be nearly four times higher to keep its 5% level. In the first column the four
visible steps are the first two tries (halving the batch size, adding a layer), a learning-rate change, and a change
to the position encoding; in the second only the first try is. The smallest kept steps are 0.00003, 0.00007 and
0.00009.

The formulas assume a plain keep-if-better rule. This run departed from it once, by 0.00003 (row 32); the formulas
were used as they are.

## What this does and does not show

- It does **not** show that the gain is luck, and it cannot show that it is not. The one pair of runs that differ
  only in the seed cannot rule luck out by itself: its interval for the noise reaches above the break-even value.
  Taken at face value it points away from luck (the noise would have to be about 20 times larger than that pair
  suggests), under normal noise that is the same for every try.
- That pair is also not two plain draws. One of the two runs is the incumbent, which was kept because it scored
  well. With a single pair this is swamped by the uncertainty already stated.
- It does suggest that at least a quarter of the claimed gain was collected in steps too small for one run to
  distinguish from noise, and that at least two thirds of the discarded ideas were never really tested. A step that
  could not be seen is not a step that was luck; a rerun would say which.
- Everything about the noise here rests on **one pair of runs**. Five reruns of the baseline and of the winner would
  settle it (`didithold replicate`). They need a GPU, which this project has not spent.
- Other hardware is different. On an Apple M4 a user measured run noise of 0.012 to 0.031 for the same code
  ([issue #651](https://github.com/karpathy/autoresearch/issues/651)), which is above the break-even value: a run
  like this one on that machine could be explained by luck alone.
- Checks 2 and 5 are not built yet. The run has no held-back test set, so check 5 would need new data in any case.
