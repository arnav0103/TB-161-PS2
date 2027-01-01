# TB-161 · PS-02 One Person, Many Phones

Team ID: TB-161

Finds groups of loan applications that belong to one fraud ring, even when the ring never reuses the same phone, SIM or
account for everyone. A one-page screen shows an analyst who is linked, by what, and what could make it innocent.

The idea: do not only look for repeated *values*. Look for repeated *moves*, let every link listen to the links around it,
and train with clues hidden so that no single clue decides.

![Ring view](screens/ring_chain.png)

## How to run

```bash
pip install -r requirements.txt        # numpy only
python run.py --input applications.csv --output scores.csv
python tools/ring_view.py --input testcases/applications.csv --out screens/ring_view.html   # open the file in a browser
```

Latency budget: one minute for 5,000 applications on 4 cores. Files like our test sets usually take under
30 seconds on a laptop, without a graphics card. Our most crowded stress file took 55 seconds.

## What we built

1. **Propose links.** Compare only applications that share an id, or nearly coincide in place, amount, time, name or birthday.
2. **Look for echoes** (`echo.py`). A careful ring never repeats a phone or an account, but whoever runs it works by a routine,
   and the routine repeats: always 37 minutes apart, one branch further each day, the same rise in amount. For eight kinds of step we
   measure how much more often it happens in one place than chance allows.
3. **Weigh each link with a graph neural network** (`gnn.py`). Applications are nodes and possible links are edges with 53 facts. In three
   rounds each link hears from the links around it, and every three linked applications check each other: if A-B and B-C are real,
   A-C should be too. Four networks are averaged. They run on numpy alone.
4. **Form many candidate groups.** Connected groups at nine strictness levels, a form of average linkage at four, shared ids and bursts.
5. **Judge whole groups.** Boosted trees score each group on 90 facts. The best groups that do not overlap become rings.
6. **Two fixed rules.** One account that collects loans for 25 or more people from scattered places is always flagged. So are seven or
   more applications from one PIN or branch that arrive at exactly even intervals of half an hour or longer.

**How we train it: clue hiding.** In half of all training passes we hide a random fifth of the 53 facts for a whole dataset. The network
cannot lean on one favourite clue, so it copes better when a new ring avoids that clue.

**What each idea adds to finding links.** Average precision on datasets by five authors kept out of training (1 is perfect):

| Link model | Score |
| --- | --- |
| Boosted trees on 45 facts | 0.74 |
| Graph network | 0.87 |
| + clue hiding | 0.91 |
| + clue hiding + triangle checks | 0.93 |
| + clue hiding + triangle checks + echoes (submitted) | 0.93 |

The last three are averages of two training runs, the first two are one run each. Echoes added little on these authors (+0.002), which is within the spread between runs. We also chose the design on these five authors, so the
fair test is the unseen rounds below. The triangle step is our version, for sparse graphs, of an idea by Irmai, Naumann and Andres (2026).

**When are two things "the same"?** Two phones, SIMs or accounts are the same only if their ids match exactly after trimming
spaces. Ids from one consecutive block are "related", not the same. Two applications are the same *person* if the birthday and name
match and they share at least one id. A similar name with a close birthday is only a clue, which the model weighs. Sharing an id
never proves fraud by itself: families, shops and savings groups share too.

## Results

Datasets written by AI agents that never saw our code. Each round was unseen when scored, and scored once. Each score belongs to the model of that time. We improved it after every round except the fourth.

| Round | Average score | What happened |
| --- | --- | --- |
| Trial, 8 sets | 85.4 | passed our first mark of 80 |
| First, 12 sets | 76.8 | failed our new mark of 87 |
| Second, 10 sets | 97.1 | passed |
| Third, 13 sets by new authors and rivals | 84.2 | missed night bursts and rare combinations |
| Fourth, 12 sets by new authors | 95.9 | passed |
| Fifth, 9 sets by new authors | 80.6 | missed rings that share no id, so we retrained |
| Sixth, 12 sets by new authors | 78.5 | too low on one author, so we moved from boosted trees to a graph network |
| Seventh, 20 sets by new authors | 85.0 | our first graph network; the boosted trees score 81.6 here |
| Eighth, 20 sets by new authors | 84.2 | this is the submitted model; the boosted trees score 80.5 here |

Five of the twenty sets in round eight, all from one author, were much harder. We average 51 there (lowest 18) and 95 on the
other fifteen. On all twenty, the kit's baseline averages 37, and the best of three rival detectors, also written by an AI agent, averages 52.
Our boosted trees average 80.5: the submitted model is better on 14 sets and worse on 6. Most of the gain comes from the hard author (38 to 51).
Our first graph network averages 83.7, so that last step is small and could be luck. Real teams may be harder than AI authors.

**Check it yourself.** All 20 round-eight datasets are in `evidence/round_eight.zip`, and our score on each is in `evidence/round_eight_scores.csv`.
Unzip, then run `python tools/evaluate.py <starter kit folder> <unzipped folder>`.

**A second check.** A separate AI reviewer wrote six more datasets before reading our data generator: `evidence/reviewer_six.zip`. We average 97
(lowest 89) and the kit's baseline averages 18. These rings are probably easier than those of our hardest author.

**What each stage adds** (round eight, `tools/ablation.py`): joining shared ids 17.5, graph network links 85.0, also judging whole groups 84.2.
The network does nearly all the work. With our older tree links, judging groups raised round six from 70 to 78. With the network it no longer
raises the average: 88.7 without and 88.6 with, on 44 earlier datasets. We kept it because it is part of the version we froze and tested.

**Deciding live is harder.** The scores above use the complete file. If each loan is decided as it arrives, the detector sees only earlier
applications, so the first members of a ring get through and it catches clearly less. `tools/replay.py` measures this on any labelled dataset.

## Our own test set

Score 97.2. The 46 groups we flag hold 364 people, and 13 of them are honest. Seven of the 13 form one group that is entirely honest.
We tuned the screen on this set, so expect less elsewhere.

| Attack family | Rings | Found | Members | Members flagged |
| --- | --- | --- | --- | --- |
| Two crews, one bridge | 4 | 4 | 51 | 51 |
| One branch, one odd amount | 8 | 8 | 62 | 62 |
| Slow drip | 5 | 5 | 42 | 42 |
| Clockwork script | 5 | 3 | 46 | 27 |
| Hidden in a shop's queue | 6 | 6 | 40 | 40 |
| One person, rewritten | 6 | 5 | 35 | 30 |
| Rotating chain | 6 | 6 | 58 | 58 |
| Stepped birthdays | 6 | 6 | 41 | 41 |

## Held-out test: what we miss

Train on every attack family but one, test on the missing one (`tools/heldout.py`, our own generator only, ten datasets each).
Rings that mix several attacks are left out of training every time as well. To keep this affordable, each model here is one network
trained on 60 datasets, not four networks trained on 514.

| Attack family | In training | Held out | Held-out recall |
| --- | --- | --- | --- |
| Small loans first, then one big rush | 96 | 27 | 0.46 |
| Hidden among a shop’s customers | 93 | 54 | 0.49 |
| Far-apart people, one branch | 86 | 59 | 0.58 |
| One phone, many people | 91 | 68 | 0.70 |
| Phones or SIMs bought as one block | 95 | 77 | 0.80 |
| Chain: ids change at every step | 90 | 85 | 0.91 |
| One payout account for many people | 95 | 85 | 0.90 |
| One person, rewritten names | 96 | 88 | 0.90 |
| Rush from one PIN code | 89 | 88 | 0.88 |
| Rush at one bank branch | 93 | 90 | 0.91 |
| One SIM, many people | 94 | 92 | 0.96 |
| Same branch and odd amount, slowly | 97 | 95 | 0.97 |
| PINs or branches counting up | 98 | 95 | 0.98 |
| Script: even gaps, same amount | 96 | 96 | 0.96 |
| Birthdays stepping by a few days | 99 | 96 | 0.99 |
| One night, one place, new ids | 99 | 98 | 1.00 |
| One birthday, new names | 99 | 98 | 1.00 |
| Exact time gaps, new ids | 99 | 99 | 0.99 |
| **Average** | **94.8** | **82.8** | |

The gap is the honest cost of a new trick. Weakest when never seen: small loans first, then one big rush (27) and hidden among a shop’s customers (54).
Far-apart people using one branch (59) is also the hardest family when it is in training (86): the branch is often the only thing
they share. Our older boosted trees averaged 74.8 in this test, and only 2 on phones or SIMs bought as one block.

## Known limits

- All data is synthetic. We have no evidence from real fraud.
- **Small families paid into one account get flagged.** In a separate test packed with honest lookalikes, 12 of our 28 flagged groups were
  honest, each with 4 or 5 people paid into one account. The screen lists the innocent explanation, and a person decides.
- Rings of three or four with no shared id look like chance.
- The score ranks applications. It is not the probability of fraud.
- Rings are 6.4% of our practice rows. Real rates are probably lower, so real use would raise more false alarms per ring.

## Data, models and tools used

- **Data:** synthetic only, from `tools/generator.py` and from datasets written by AI agents for training and testing. No real person's
  records. PaySim, AMLSim and Elliptic were read about, not used. Sources for our assumptions are in `report/memo.pdf`.
- **Models:** our own graph network (`models/links.npz`) and boosted trees (`models/model.json`), stored as plain numbers and trained from
  scratch with `tools/train.py`. The AI-written training datasets are not in this repository. The 20 final test datasets are, in `evidence/`.
- **Papers:** triangle messages, arXiv 2605.13673; hiding parts of the input during training, arXiv 2609.14234 (we read the abstract).
- **Libraries:** numpy (BSD) at run time. PyTorch (BSD) and scikit-learn (BSD) for training only; training needs an NVIDIA graphics card.
