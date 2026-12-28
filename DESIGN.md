# Design note: Mini Clinical Data Platform

**Answer: 66 patients**, confirmed by three calculations: shifted dates, original dates, and a separate plain Python script on the raw files. I also split the patients at random into two folders. They gave 33 and 33.

## Design
Raw files are read into memory (DuckDB), cleaned, protected, and only then written to disk. Three ideas shape it:

- **Every row is accounted for.** A removed row gets one reason and a line number. If kept + removed differs from rows read, the run fails.
- **Labels are checked against values.** Total protein labelled g/dL but reading 70 is really g/L. If a unit has no safe conversion, the row is removed. The pipeline does not guess.
- **Privacy is tested, not assumed.** IDs become keyed hashes, and each patient's dates move together by a secret number of days. Ages are computed before the shift, because a leap day could change an age by one year. All outputs are then searched for real identifiers, and a hit deletes them.

## Several queries that together reveal one person
Two allowed counts, 40 and 39, can expose one patient. The API rebuilds the groups behind its earlier answers and refuses a new group that differs from one of them by 1 to 9 patients. Asking for HbA1c >= 5.7 after > 5.7 is refused for this reason. Three or more queries can still be combined, and two researchers can share answers. In production I would keep one history for all users, set a query budget per project, add a little random noise to counts (differential privacy) and have a person review unusual series.

## My own feature: the completeness guard
My first copy of `observations.csv` was cut off during an upload. Reading it tolerantly gave an answer more than 10% too low, with no error. The pipeline now stops on a file that ends mid-row, and can compare row counts with an expected list.

## Limits
- The private store is for approved researchers, not for publication. Unusual sequences of events could still identify someone.
- Unit rules cover common tests. An HbA1c of 15 mmol/mol wrongly labelled % would pass as 15%.
- The leak scan finds exact identifiers, not misspelled names or names that are also medical words.
- A file cut exactly between two rows is only caught with `--expected-rows`.
- A refusal itself says a little: that a group, or a difference, is under 10.

## Left out, and why
- **City, ZIP, coordinates, exact costs, time of day:** they work like fingerprints and no question here needs them.
- **ECG signals and images:** they cannot be counted or proven anonymous.
- **Web server and logins:** the rules matter more than the transport, and they sit in one class that a server could wrap.

## AI log
**Used for:** Claude (Anthropic) explored the data and wrote the code, tests, documents and demo video from the brief and my instructions. The video voice is synthetic (Kokoro).

**Checked by me:** I reran the whole notebook on my own Windows PC and got 66. I also tried my own queries. Metformin with HbA1c > 6.5 gave 21 patients. Metformin with HbA1c < 11.5 was refused, because it was too close to the earlier metformin count. After reviewing two rules with Claude's explanations, I kept both. Close queries stay refused, even if some harmless ones are blocked. HbA1c values under 3.5% stay flagged, not deleted, but they still count in "<" questions.

| What it got wrong or proposed | How it was found | What changed |
|---|---|---|
| The first drug name parser read "MG/ML" as two ingredients and invented a drug called "ml" | Reading all 164 parsed names, not only metformin | Parser fixed, tests added |
| A bad input test expected an answer of 26 patients | The API refused: 26 was only 9 away from an earlier 17 | Rule kept, test data corrected |
| Exploration compared close variants of the question (same-day tests, >= 5.7) | Their differences were under 10 patients, so publishing them would break our own privacy rule | Variants kept out of the results. One became an attack in the demo. |
| Converting globulin by its g/L label | Results of 0.27 g/dL are not physically credible | Rejected: the label is corrected, not the value |
| Its first instructions about the data path did not fix a "patients.csv is missing from the data folder" stop on my PC | Running the notebook myself, with the four files in a `data` folder beside it | In my copy, a short search for the CSV folder replaced the `DATA_DIR` line, and it ran. The exact cause was not confirmed. |
