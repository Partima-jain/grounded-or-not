# Grounded or not

A support team's AI assistant answers customers from a policy document. Sometimes it adds things the policy never says.

This checker takes a **reference document** and an **AI answer**, splits the answer into claims, and says which claims the document supports.

It is deterministic: no paid API, no model call. That keeps the take-home easy to run and easy to inspect.

## Run it

Python 3.9+ is enough. There are no third-party dependencies.

```bash
./run.sh
```

That command runs the tests, then prints every example case.

Live demo: [https://partima-jain.github.io/grounded-or-not/](https://partima-jain.github.io/grounded-or-not/)

Check one pair yourself:

```bash
python3 -m grounded_or_not examples/policy.txt examples/answers/mixed.txt
```

JSON output:

```bash
python3 -m grounded_or_not examples/policy.txt examples/answers/mixed.txt --json
```

Use `-` as the answer path to read the answer from stdin.

## What it returns

Each answer sentence is a claim. The verdict is one of:

| Verdict | Meaning |
| --- | --- |
| `supported` | Most of the claim's terms, and all of its numbers, appear in the reference |
| `partial` | Some terms match, some do not |
| `unsupported` | The claim is off-document, or uses numbers the reference never mentions |
| `contradicted` | The claim flips a yes/no from the reference, or swaps in a conflicting number |

The checker also lists **possible omissions**: reference sentences whose terms barely appear in the answer.

## How the check works

1. Split the reference and the answer into sentences.
2. Normalize text, expand a few contractions, and stem light endings such as plurals.
3. Drop stopwords. Keep numbers, including number words such as `fourteen`.
4. Score each claim by how many of its content terms appear in the reference.
5. Apply two stricter rules before calling a claim supported:
   - a number sitting next to the same topic word, but with a different value (`30 days` vs `14 days`)
   - a polarity flip against the closest reference sentence (`refunded` vs `not refunded`)
6. Cite the closest reference sentence so a reviewer can see the evidence.

The thresholds live in `grounded_or_not/checker.py`. They are simple on purpose.

## Example cases

The reference is a short refund and support policy in `examples/policy.txt`.

| Case | File | What it shows |
| --- | --- | --- |
| Supported | `examples/answers/supported.txt` | The answer restates policy facts |
| Not supported | `examples/answers/unsupported.txt` | Invented window, shipping refund, overnight labels |
| In between | `examples/answers/mixed.txt` | One true sentence, then two additions |
| Contradicts | `examples/answers/contradicts.txt` | Direct reversals of the policy |
| Off topic | `examples/answers/offtopic.txt` | Unrelated claims |

## Tests

```bash
python3 -m unittest discover -s tests -v
```

The tests lock the three required cases, plus contradiction, off-topic, omissions, empty input, and the JSON demo.

## Where this checker gets it wrong

These are real failure modes, not hypothetical polish:

- **Paraphrase with new words.** "You have two weeks to send it back" can look unsupported even when the policy says 14 days, because `week` and `send` never appear.
- **Bag-of-words support.** If every term in a claim happens to appear somewhere in a long policy, the claim can look supported even when the policy never joined those facts together.
- **Local number matching.** `5-7 business days` contributes the number `7`, so a stray `7` in an answer is not treated as novel.
- **Polarity is sentence-level.** A claim that mixes a true clause and a false clause can be judged by the nearest sentence, not by each clause.
- **Omissions are lexical.** An answer that covers a fact in different words can still be flagged as leaving that fact out.

A production checker would retrieve the relevant policy span first, then judge entailment, instead of scoring the whole document as one bag of terms.

## What I would change with more time

I would add a small retrieval step: pick the best policy passage for each claim, then score only against that passage. That would cut both false supports and false omissions on longer documents.

## Layout

```
grounded_or_not/     checker and CLI
examples/            policy and hand-written answers
tests/               unittest cases
run.sh               one-command test + demo
docs/                browser demo for GitHub Pages
```
