# Build decisions

Newest last. Product decisions live in `outputs/decisions/`.

| Date | Decision | Why | Not chosen |
|---|---|---|---|
| 2026-11-02 | Read SEC's monthly BDC data sets, not filing HTML | Holdings are already tagged, and each row keeps a filing link | Parsing each filing |
| 2026-11-02 | Treat SEC's "Initial fair value of Investment" column as fair value | Checked against the GCRED 30 June 2026 filing: KnowBe4 13,851 par, 10,873 fair value | Assuming from the label alone (the original mistake) |
| 2026-11-02 | Strip legal words only from the end of a name | The earlier cleaner turned "Point C" into "point", which matched "Basis Point" | Removing legal words anywhere |
| 2026-11-02 | Compare loan by loan, never lender averages | Blackstone holds KnowBe4 at 100.2 and 78.5; its average of 93.4 hid both | Lender-level averages |
| 2026-11-02 | Own Fellegi-Sunter in about 60 lines, not Splink | One side has only a name and a loose sector, and we have labels; Splink fits two rich tables without labels | Splink |
| 2026-11-02 | model2vec for embeddings | `onnxruntime`, and so `fastembed`, has no current build for this Intel Mac | fastembed, sentence-transformers |
| 2026-11-02 | Claude Opus 5.5 at low effort for the judge; server-side refusal fallback on live calls | Default model; the batch evaluation can't use the fallback, so a refusal there counts as "unsure" | A cheaper model: PM's call, not tested |
| 2026-11-02 | Answer key: two independent Claude labellers, blind to method, disagreements reviewed, then a person spot-checks | No person available yet; labels aren't ground truth until the spot check | Treating Claude's labels as human labels (the earlier wording was wrong) |
| 2026-11-02 | Flag on the size-weighted average, keep loan-level detail | The lowest-position rule flagged 11 companies whose debt averages 90% or more, such as Bullhorn on one $68k position | Lowest single position |
| 2026-11-02 | Exclude rows with cost below 80% of principal | Canadian loans read about 72% of par, and filings carry no currency tag | Parsing currency from text, which most rows don't state |
| 2026-11-02 | AI judge off by default | It sends names to Anthropic; an LP list may be under fund confidentiality terms | On by default, which needs 11% rather than 45% of names reviewed |
| 2026-12-04 | Build adoption tracking on the existing `mark_alert` and `confirm_match` | They already save a person's verdict; what's missing is the flags shown and ignored | A second verdict tool |
| 2026-12-04 | Keep working while the minutes-per-check question is open, with the value left empty | The intent says it changes the figure, not the build | Choosing a placeholder number |
| 2026-12-04 | One flag is one company, one quarter, one person, with one random id | Showing it again must not change the share acted on | A new id each time it is shown |
| 2026-12-04 | The decision store links that id to a keyed fingerprint, not to the name | Checking a confidential list must not save it. No name-made id may reach the metrics file (`specs/instrumentation-state.json`) | A hash of the name in the metrics file; a plain table of names |
| 2026-12-04 | `mark_alert` gets an optional `changed_decision`, and the app asks the same question | The funnel needs it, and only the person knows | Guessing it from the verdict |
| 2026-12-04 | `mark_alert` no longer logs the alert id | The id is a hash that includes the company name, which the existing decision forbids | Leaving it |
| 2026-12-04 | Tests write run records to a temp file | One `make test` added 245 rows that read like use | Filtering them in the report only |
| 2026-12-04 | North star: flags with a person's verdict, share of flags shown | It moves the same day, and more runs don't raise it | Decisions changed: rare, late and self-reported, so it's the proof at the end |
| 2026-12-04 | No run is real use until `real_use_since` is set | Building and testing produce the same records as use | Guessing real use from the run tag |
| 2026-12-04 | Demo traffic goes to its own file, tagged `demo` | Two guards: a wrong filter alone can't mix it with real use | The tag alone |
| 2026-12-04 | Hours saved counts only flags with a verdict | A flag nobody read saved nobody time | Every name checked |
| 2026-12-04 | Judge cost per 100 names uses only runs where the judge answered | One run with 0 answers and $0 halved the rate | Every run with the judge on |
| 2026-12-04 | The page is one file with no outside fonts or scripts, and isn't published | It must open offline, and publishing is Alexandre's call | A hosted dashboard |
| 2026-12-04 | Minutes per manual check is 15, marked as an estimate nobody has timed | Alexandre asked for Claude's estimate. 10 to find the loans plus 5 to check the matches, as the opportunity analysis already assumes. This replaces the two rows that left it empty | A new number that disagrees with the opportunity analysis |
| 2026-12-04 | The minutes box on the page starts empty and accepts a typed number | Whoever reads it can supply the assumption, and none is invented | A default value |
| 2026-12-04 | The M4 note is framed as an applied AI scenario in a private equity fund | Alexandre asked for it. A general scenario is useful to any fund that reads the repo | A personal demo script |
