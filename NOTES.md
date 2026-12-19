# Notes for reviewers

## Did I check my own work?

Yes. `./run.sh` runs nine tests and then the five example cases. I also ran the mixed-case CLI by hand and read each verdict against the policy. The live demo uses the same rules and was checked against those example cases.

The supported case should come back fully supported. The unsupported case should not. The mixed case should keep the 14-day refund sentence and reject the download and 24/7 claims.

## Limits I already know about

See the "Where this checker gets it wrong" section in the README. The short version: this is a lexical checker. It is good at catching invented numbers, flipped refunds, and off-topic sentences. It is weaker on paraphrase and on long documents.

## Coding agent

The hiring brief asked for Codex. This copy was built in Cursor with its coding agent, from the same brief: a deterministic checker, three core cases, tests, and the optional stretches. I kept the matcher inspectable and rejected an LLM-as-judge design so the repo runs with one command and no API key.
