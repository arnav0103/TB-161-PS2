# PS-02 test set

5,000 invented loan applications over 89 days, with 46 hidden rings and 375 ring members (7.5%). Names and hashes are random. `ring_notes.csv` explains each ring. Rebuild with `python tools/make_testset.py`.

Attack family: rotating chain: each application shares a phone, SIM or account with the next; no id is used more than twice, except a shop phone.
Attack family: two crews, one bridge: one crew shares a phone, another an account, and one SIM joins them.
Attack family: slow drip: one account, strangers in different cities, three months.
Attack family: hidden in a shop's queue: a ring uses a busy shop phone but shares payout accounts.
Attack family: one person, rewritten: same PIN, respelled name, birthday nearly the same, new ids each time.
Attack family: one branch, one odd amount: strangers, same branch and unusual amount, within two days.
Attack family: clockwork script: same amount on the web at exact intervals.
Attack family: stepped birthdays: same PIN, birthdays a fixed number of days apart.

## Honest lookalikes, and how to tell

- Shop phone: customers have their own SIMs and accounts.
- Self-help group: one account, but one PIN and different phones.
- Village camp: one branch and day, but one PIN and varied amounts.
- Family phone: same surname and PIN.
- Repeat customer: identical name, birthday and PIN.
- Recycled SIM or used phone: two strangers, six weeks or more apart.
- Blank web phone id (all zeros), 1 January birthdays, namesakes, twins: nothing else matches.

## Limits

These patterns are designed, not measured from real fraud. Real self-help groups may span several PINs, and real scripts add random delays. Honest customers who matched a pattern ring by chance were redrawn, so labels are cleaner than life.
