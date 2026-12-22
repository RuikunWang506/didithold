# Launch note (draft)

Drafts for the owner to edit and post. Nothing here has been posted. Short, factual, no claims beyond what
`docs/demo/` shows. https://github.com/RuikunWang506/didithold is https://github.com/RuikunWang506/didithold.

## Before posting, check

- [ ] The numbers below still match `docs/demo/cpu_loop/README.md` and `docs/demo/published_log_audit.md`.
- [ ] The repository is public, has a licence, and `uv tool install git+https://github.com/RuikunWang506/didithold@v0.1.2` works.
- [ ] You are comfortable with the sentence about the published karpathy/autoresearch run. It is drawn only from
      that run's public log and git history, and it says one pair of runs cannot rule luck out either way.
- [ ] `didithold selftest` passes on a clean machine.

## Hacker News

**Title:** Show HN: Didithold – rerun your autoresearch winner and see how much of the gain comes back

**Text:**

Autoresearch-style loops try a change, run once, and keep it if the score improved. After a hundred tries the best
score is partly the best luck. I wanted a number for how much.

didithold reads the loop's log and git history, counts the tries, reruns the baseline and the winner with fresh
seeds, and optionally scores them once on data the loop never saw. It reports what came back, with its limits.

On a small test loop (100 tries, a digits classifier): the loop logged a 59% cut in loss. Ten reruns gave 51%,
unseen data 52%, and a hundred reruns 37%, because the setting it picked does worse than the starting point about
one run in ten. The single
score the loop kept it on was matched in 3 of 100 reruns.

That last part was a surprise to me, and it showed a weakness in my own tool: ten reruns gave the right verdict and
too narrow an interval. The report now prints every rerun and says what ten runs cannot see.

It reads karpathy/autoresearch logs and plain CSV. No model calls. https://github.com/RuikunWang506/didithold

## Reddit (r/MachineLearning or r/LocalLLaMA)

**Title:** I built a small tool that reruns an autoresearch loop's winner and reports how much of the gain holds

**Text:**

If you run a keep-if-better agent loop overnight, the number you wake up to is the best of a hundred or so noisy
runs. Some of that is real and some is the luck of one seed.

didithold does five things with the loop's own record:

1. counts every logged try, and checks the log against git;
2. checks the files that define the test were not changed during the run;
3. reruns the baseline to measure how much one run moves by itself;
4. reruns the winner and the baseline with fresh seeds;
5. scores those reruns once on held-back data.

What I found on a 100-try loop over a small digits classifier:

- logged: loss cut by 59%
- 10 reruns: 51%; on unseen images: 52%
- 100 reruns: 37%. The winner is an unsteady setting. 9 of its 100 runs were worse than the starting point.
- 15 of the loop's 16 kept steps were smaller than what a single run-against-run comparison can see.

I also read the published overnight run in karpathy/autoresearch without running it: 124 scored tries, one more on
the branch that never made the log, and a gain that luck alone would explain only if run noise were about 20 times
what the log's one seed-only pair suggests. That points away from luck; one pair cannot settle it.

Limits, up front: it only counts tries that were recorded; a few reruns cannot see rare bad runs; the test loop used
a scripted random search and not a language model. Method notes and known-answer tests are in the repository.

https://github.com/RuikunWang506/didithold

## X

1/ Agent research loops keep the best of ~100 single runs. How much of that best score is the luck of one seed?
I built a small tool to measure it: didithold. https://github.com/RuikunWang506/didithold

2/ It reads the loop's log and git, counts the tries, reruns the winner and the baseline with fresh seeds, and can
score them once on unseen data. No model calls.

3/ A 100-try test loop logged a 59% cut in loss. 10 reruns: 51%. Unseen data: 52%. 100 reruns: 37%. The score the
loop kept its winner on was matched in 3 of 100 reruns.

4/ It also caught my own tool out: 10 reruns gave the right verdict and too narrow an interval. The report now shows
every rerun and states what it cannot see. Limits and method notes are in the repo.
