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

  function extractiveAnswer(question, passages) {
    const queryTokens = new Set(root.Grounded.contentTokens(question));
    const candidates = [];
    passages.forEach((passage, offset) => {
      root.Grounded.splitClaims(passage.text).forEach((sentence) => {
        if (sentence.trim() === passage.title) return;
        const overlap = root.Grounded.contentTokens(sentence).filter((token) => queryTokens.has(token)).length;
        if (overlap) candidates.push([overlap, offset + 1, sentence]);
      });
    });
    const best = candidates.reduce((max, item) => Math.max(max, item[0]), 0);
    const chosen = [];
    candidates.forEach((item) => {
      if (item[0] < best || chosen.length >= 3) return;
      const cited = cite(item[2], item[1]);
      if (!chosen.includes(cited)) chosen.push(cited);
    });
    if (!chosen.length && passages.length) {
      const body = root.Grounded.splitClaims(passages[0].text).filter((sentence) => sentence.trim() !== passages[0].title);
      if (body.length) chosen.push(cite(body[0], 1));
    }
    return chosen.slice(0, 4).join(" ").trim();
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

  Copilot.prototype.ask = function (question) {
    const started = performance.now();
    question = (question || "").trim();
    if (!question) throw new Error("question is empty");
    const hits = this.retrieve(question);
    const top = hits[0];
    const weak =
      !root.Grounded.contentTokens(question).length ||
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
        latency_ms: Math.round(performance.now() - started),
        cached: false,
      };
    }
    const usable = hits.filter((item) => item.overlap >= MIN_OVERLAP && item.score >= 0.55 * top.score);
    const citations = usable.length ? usable : hits.slice(0, 1);
    const answer = extractiveAnswer(question, citations) || REFUSAL;
    const refused = answer === REFUSAL;
    const cited = citations.filter((item, index) => answer.indexOf("[" + (index + 1) + "]") !== -1);
    return {
      question,
      refused,
      refusal_reason: refused ? "No usable answer was found in the retrieved passages." : null,
      answer,
      answer_mode: refused ? "browser-refuse" : "browser-extractive",
      passages: hits,
      citations: refused ? [] : cited.length ? cited : citations,
      groundedness: refused ? null : root.Grounded.check(this.document, answer),
      latency_ms: Math.round(performance.now() - started),
      cached: false,
    };
  };

  root.CopilotEngine = { Copilot, splitPassages };
})(window);
