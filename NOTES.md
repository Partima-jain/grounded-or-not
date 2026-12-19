# Notes for reviewers

The live page is a grounded support copilot. Load the sample help doc, ask one of the six demo questions, and read the citations plus the sentence verdicts.

The published eval was run locally on the extractive pipeline. The public page stays on the $0 browser path, so it does not need Gemini, Pinecone, or Render.

The original claim checker is still in `grounded_or_not/` and still runs with `python3 -m grounded_or_not demo`.
