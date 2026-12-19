/* Browser copilot used when the FastAPI backend is asleep or not configured. */
(function (root) {
  const MIN_SCORE = 1.15;
  const MIN_OVERLAP = 0.34;
  const REFUSAL =
    "I cannot answer that from the Northline help document. The retrieved passages do not cover this question.";
  const QUERY_EXPANSIONS = {
    card: ["payment"],
    open: ["available", "hour"],
    saturday: ["weekend"],
    sunday: ["weekend"],
    hours: ["hour"],
  };

  function slugify(title) {
    return title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "section";
  }

  function splitPassages(documentText) {
    const matches = Array.from(documentText.matchAll(/^##\s+(.+)$/gm));
    if (!matches.length) {
      return [{ id: "document", title: "Document", text: documentText.trim() }];
    }
    return matches.map((match, index) => {
      const start = match.index + match[0].length;
      const end = index + 1 < matches.length ? matches[index + 1].index : documentText.length;
      const title = match[1].trim();
      const body = documentText.slice(start, end).trim();
      return { id: slugify(title), title, text: (title + "\n" + body).trim() };
    });
  }

  function expand(question) {
    const tokens = root.Grounded.contentTokens(question);
    const expanded = tokens.slice();
    tokens.forEach((token) => {
      (QUERY_EXPANSIONS[token] || []).forEach((extra) => {
        if (!expanded.includes(extra)) expanded.push(extra);
      });
    });
    return expanded;
  }

  function overlapRatio(question, passageText) {
    const queryTokens = Array.from(new Set(root.Grounded.contentTokens(question)));
    if (!queryTokens.length) return 0;
    const passageTokens = new Set(root.Grounded.contentTokens(passageText));
    let matched = 0;
    queryTokens.forEach((token) => {
      const options = [token].concat(QUERY_EXPANSIONS[token] || []);
      if (options.some((item) => passageTokens.has(item))) matched += 1;
    });
    return matched / queryTokens.length;
  }

  function BM25(passages) {
    const docTokens = passages.map((item) => root.Grounded.contentTokens(item.text));
    const docLen = docTokens.map((tokens) => tokens.length || 1);
    const avgdl = docLen.reduce((sum, len) => sum + len, 0) / (docLen.length || 1);
    const df = {};
    docTokens.forEach((tokens) => {
      Array.from(new Set(tokens)).forEach((token) => {
        df[token] = (df[token] || 0) + 1;
      });
    });
    const nDocs = passages.length;
    const k1 = 1.5;
    const b = 0.75;

    function idf(token) {
      const freq = df[token] || 0;
      return Math.log(1 + (nDocs - freq + 0.5) / (freq + 0.5));
    }

    function score(queryTokens, docIndex) {
      const tokens = docTokens[docIndex];
      if (!tokens.length || !queryTokens.length) return 0;
      const tf = {};
      tokens.forEach((token) => {
        tf[token] = (tf[token] || 0) + 1;
      });
      let total = 0;
      queryTokens.forEach((token) => {
        const freq = tf[token] || 0;
        if (!freq) return;
        const denom = freq + k1 * (1 - b + b * docLen[docIndex] / avgdl);
        total += idf(token) * ((freq * (k1 + 1)) / denom);
      });
      return total;
    }

    return {
      search(question, k) {
        const queryTokens = expand(question);
        return passages
          .map((passage, index) => ({ passage, score: score(queryTokens, index) }))
          .sort((a, b) => b.score - a.score)
          .slice(0, k || 3);
      },
    };
  }

  function cite(sentence, index) {
    const trimmed = sentence.trim();
    if (/[.!?]$/.test(trimmed)) return trimmed.slice(0, -1) + " [" + index + "]" + trimmed.slice(-1);
    return trimmed + " [" + index + "].";
  }

  function expandedTokenSet(question) {
    const tokens = new Set(root.Grounded.contentTokens(question));
    Array.from(tokens).forEach((token) => {
      (QUERY_EXPANSIONS[token] || []).forEach((extra) => tokens.add(extra));
    });
    return tokens;
  }

  function denied(sentence) {
    const lowered = sentence.toLowerCase();
    return ["cannot", "can't", "non-refundable", "not refunded", "not cover", "closed", "never asks", "only if"].some((marker) =>
      lowered.includes(marker)
    );
  }

  function generateAnswer(question, passages) {
    const queryTokens = expandedTokenSet(question);
    const candidates = [];
    passages.forEach((passage, offset) => {
      root.Grounded.splitClaims(passage.text).forEach((sentence) => {
        if (sentence.trim() === passage.title) return;
        const overlap = root.Grounded.contentTokens(sentence).filter((token) => queryTokens.has(token)).length;
        if (overlap) candidates.push([overlap, offset + 1, sentence]);
      });
    });
    let evidence = [];
    if (!candidates.length && passages.length) {
      const body = root.Grounded.splitClaims(passages[0].text).filter((sentence) => sentence.trim() !== passages[0].title);
      if (body.length) evidence = [[1, body[0]]];
    } else {
      const best = candidates.reduce((max, item) => Math.max(max, item[0]), 0);
      candidates.forEach((item) => {
        if (item[0] < best || evidence.length >= 2) return;
        evidence.push([item[1], item[2]]);
      });
    }
    if (!evidence.length) return "";
    if (/^(can|could|do|does|is|are|will|would|did)\b/i.test(question.trim())) {
      const denying = evidence.filter((item) => denied(item[1]));
      if (denying.length) evidence = denying.concat(evidence.filter((item) => !denying.includes(item)));
      const lead = denied(evidence[0][1]) ? "No, " : "Yes, ";
      const parts = evidence.map((item) => cite(item[1], item[0]));
      return (lead + parts[0][0].toLowerCase() + parts[0].slice(1) + (parts.length > 1 ? " " + parts.slice(1).join(" ") : "")).trim();
    }
    return evidence.map((item) => cite(item[1], item[0])).join(" ");
  }

  function claimText(answer) {
    return answer.replace(/^(Yes|No),\s+/i, "").replace(/\s*\[\d+\]/g, "");
  }

  function Copilot(documentText) {
    this.document = documentText;
    this.passages = splitPassages(documentText);
    this.index = BM25(this.passages);
  }

  Copilot.prototype.retrieve = function (question) {
    return this.index.search(question, 3).map((hit) => ({
      id: hit.passage.id,
      title: hit.passage.title,
      text: hit.passage.text,
      score: Math.round(hit.score * 1000) / 1000,
      overlap: Math.round(overlapRatio(question, hit.passage.text) * 1000) / 1000,
    }));
  };

  Copilot.prototype.contextualize = function (question, history) {
    history = history || [];
    const tokens = root.Grounded.contentTokens(question);
    const followUp = /^(what about|how about|and |what if)/i.test(question);
    if (history.length && (followUp || tokens.length < 3)) {
      const previous = history.filter((turn) => turn.role === "user").map((turn) => turn.content);
      if (previous.length) return previous[previous.length - 1] + " " + question;
    }
    return question;
  };

  Copilot.prototype.ask = function (question, history) {
    const started = performance.now();
    question = (question || "").trim();
    if (!question) throw new Error("question is empty");
    const retrievalQuery = this.contextualize(question, history || []);
    const hits = this.retrieve(retrievalQuery);
    const top = hits[0];
    const weak =
      !root.Grounded.contentTokens(retrievalQuery).length ||
      !top ||
      top.score < MIN_SCORE ||
      top.overlap < MIN_OVERLAP;
    if (weak) {
      return {
        question,
        refused: true,
        refusal_reason: "Retrieval was too weak to answer from the help document.",
        answer: REFUSAL,
        answer_mode: "browser-refuse",
        passages: hits,
        citations: [],
        groundedness: null,
        pipeline: [
          { stage: "retrieve", detail: "weak or empty retrieval" },
          { stage: "refuse", detail: "Retrieval was too weak to answer from the help document." },
        ],
        latency_ms: Math.round(performance.now() - started),
        cached: false,
      };
    }
    const usable = hits.filter((item) => item.overlap >= MIN_OVERLAP && item.score >= 0.55 * top.score);
    const citations = usable.length ? usable : hits.slice(0, 1);
    const answer = generateAnswer(retrievalQuery, citations) || REFUSAL;
    const refused = answer === REFUSAL;
    const cited = citations.filter((item, index) => answer.indexOf("[" + (index + 1) + "]") !== -1);
    return {
      question,
      refused,
      refusal_reason: refused ? "No usable answer was found in the retrieved passages." : null,
      answer,
      answer_mode: refused ? "browser-refuse" : "browser-generate",
      passages: hits,
      citations: refused ? [] : cited.length ? cited : citations,
      groundedness: refused ? null : root.Grounded.check(this.document, claimText(answer)),
      pipeline: [
        { stage: "retrieve", detail: hits.length + " passages" },
        { stage: "generate", detail: refused ? "browser-refuse" : "browser-generate" },
        { stage: "cite", detail: (cited.length || citations.length) + " citations" },
        { stage: "check", detail: refused ? "refused" : "groundedness checked" },
      ],
      latency_ms: Math.round(performance.now() - started),
      cached: false,
    };
  };

  root.CopilotEngine = { Copilot, splitPassages };
})(window);
