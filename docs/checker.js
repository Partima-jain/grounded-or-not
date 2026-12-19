/* Same deterministic rules as grounded_or_not/checker.py */
(function (root) {
  const STOPWORDS = new Set([
    "a","an","the","and","or","but","if","then","else","when","while","of","to","in","on","at","by","for","from","with","as","is","are","was","were","be","been","being","am","do","does","did","done","can","could","may","might","must","shall","should","will","would","have","has","had","it","its","this","that","these","those","you","your","we","our","they","their","them","he","she","his","her","i","me","my","us","who","whom","which","what","where","how","why","also","just","only","very","more","most","some","any","all","each","every","both","into","over","after","before","than","so","too","there","here","about","up","out","please","thanks","thank","hi","hello","yes","ok","okay","get","got","go","goes","went","back","including","include","via","per",
  ]);

  const NEGATIONS = new Set([
    "not","no","never","none","nobody","nothing","neither","nor","cannot","cant","without","non","unable","except",
  ]);

  const NUMBER_WORDS = {
    zero: "0", one: "1", two: "2", three: "3", four: "4", five: "5", six: "6", seven: "7", eight: "8", nine: "9",
    ten: "10", eleven: "11", twelve: "12", thirteen: "13", fourteen: "14", fifteen: "15", sixteen: "16",
    seventeen: "17", eighteen: "18", nineteen: "19", twenty: "20", thirty: "30", forty: "40", fifty: "50",
    sixty: "60", seventy: "70", eighty: "80", ninety: "90", hundred: "100",
  };

  const TOKEN_RE = /[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*/g;
  const SENTENCE_RE = /(?<=[.!?])\s+|\n+/;
  const CONTRACTIONS = [
    ["can't", "cannot"],
    ["won't", "will not"],
    ["n't", " not"],
    ["'re", " are"],
    ["'ve", " have"],
    ["'ll", " will"],
    ["'d", " would"],
  ];

  function normalize(text) {
    let out = text
      .replace(/\u2013/g, "-")
      .replace(/\u2014/g, "-")
      .replace(/\u2212/g, "-")
      .replace(/\u2018/g, "'")
      .replace(/\u2019/g, "'")
      .replace(/\u201c/g, '"')
      .replace(/\u201d/g, '"')
      .replace(/\//g, " ")
      .toLowerCase();
    for (const [source, target] of CONTRACTIONS) {
      out = out.split(source).join(target);
    }
    return out;
  }

  function stem(word) {
    if (/^\d+$/.test(word) || word.length <= 3) return word;
    if (word.endsWith("ies") && word.length > 4) return word.slice(0, -3) + "y";
    if (word.endsWith("able") && word.length > 6) return word.slice(0, -4);
    if (word.endsWith("ible") && word.length > 6) return word.slice(0, -4);
    if (word.endsWith("ing") && word.length > 5) {
      let base = word.slice(0, -3);
      if (base.length >= 2 && base[base.length - 1] === base[base.length - 2]) base = base.slice(0, -1);
      return base;
    }
    if (word.endsWith("ed") && word.length > 4) {
      let base = word.slice(0, -2);
      if (base.length >= 2 && base[base.length - 1] === base[base.length - 2]) base = base.slice(0, -1);
      return base;
    }
    if (word === "always") return word;
    if (word.endsWith("s") && !/(ss|us|is)$/.test(word) && word.length > 3) return word.slice(0, -1);
    return word;
  }

  function rawTokens(text) {
    const tokens = [];
    const matches = normalize(text).match(TOKEN_RE) || [];
    for (const match of matches) {
      const parts = match.includes("-") ? match.split("-") : [match];
      for (const part of parts) {
        tokens.push(NUMBER_WORDS[part] || part);
      }
    }
    return tokens;
  }

  function contentTokens(text) {
    const tokens = [];
    for (const token of rawTokens(text)) {
      if (STOPWORDS.has(token) || NEGATIONS.has(token)) continue;
      tokens.push(stem(token));
    }
    return tokens;
  }

  function splitClaims(text) {
    return text
      .trim()
      .split(SENTENCE_RE)
      .map((chunk) => chunk.replace(/^[\s\t\-\*•]+|[\s\t\-\*•]+$/g, ""))
      .filter(Boolean);
  }

  function unique(items) {
    const seen = new Set();
    const ordered = [];
    for (const item of items) {
      if (!seen.has(item)) {
        seen.add(item);
        ordered.push(item);
      }
    }
    return ordered;
  }

  function numbersIn(text) {
    return rawTokens(text).filter((token) => /^\d+$/.test(token));
  }

  function hasNegation(text) {
    return rawTokens(text).some((token) => NEGATIONS.has(token) || token.endsWith("n't"));
  }

  function coverageScore(claimTokens, referenceTokens) {
    if (!claimTokens.length) return [0, []];
    const uniq = unique(claimTokens);
    const missing = uniq.filter((token) => !referenceTokens.has(token));
    return [(uniq.length - missing.length) / uniq.length, missing];
  }

  function bestEvidence(claimTokens, referenceSentences) {
    const claimSet = new Set(claimTokens);
    let bestSentence = null;
    let bestOverlap = 0;
    let bestScore = 0;
    for (const sentence of referenceSentences) {
      const sentenceSet = new Set(contentTokens(sentence));
      if (!sentenceSet.size || !claimSet.size) continue;
      let overlap = 0;
      for (const token of claimSet) {
        if (sentenceSet.has(token)) overlap += 1;
      }
      const recall = overlap / claimSet.size;
      if (overlap > bestOverlap || (overlap === bestOverlap && recall > bestScore)) {
        bestOverlap = overlap;
        bestScore = recall;
        bestSentence = sentence;
      }
    }
    if (bestOverlap < 2 && bestScore < 0.34) return [null, 0];
    return [bestSentence, bestScore];
  }

  function numberWindows(text, radius) {
    radius = radius || 4;
    const tokens = rawTokens(text);
    const windows = [];
    tokens.forEach((token, index) => {
      if (!/^\d+$/.test(token)) return;
      const start = Math.max(0, index - radius);
      const end = Math.min(tokens.length, index + radius + 1);
      const neighbors = new Set();
      for (const item of tokens.slice(start, end)) {
        if (item === token || STOPWORDS.has(item) || NEGATIONS.has(item) || /^\d+$/.test(item)) continue;
        neighbors.add(stem(item));
      }
      windows.push([token, neighbors]);
    });
    return windows;
  }

  function intersect(a, b) {
    const shared = [];
    for (const item of a) {
      if (b.has(item)) shared.push(item);
    }
    return shared;
  }

  function numberConflict(claim, reference, referenceSentences) {
    const referenceWindows = numberWindows(reference);
    const referenceNumbers = new Set(numbersIn(reference));
    for (const [number, neighbors] of numberWindows(claim)) {
      if (referenceNumbers.has(number)) continue;
      for (const [refNumber, refNeighbors] of referenceWindows) {
        const shared = intersect(neighbors, refNeighbors);
        if (shared.length && refNumber !== number) {
          const topic = shared.sort().slice(0, 3).join(", ");
          const reason = "the answer uses " + number + " near [" + topic + "], but the reference uses " + refNumber;
          const evidence = referenceSentences.find((sentence) => numbersIn(sentence).includes(refNumber)) || null;
          return [reason, evidence];
        }
      }
    }
    return [null, null];
  }

  function polarityConflict(claim, evidence, evidenceScore) {
    if (!evidence || evidenceScore < 0.2) return null;
    if (hasNegation(claim) !== hasNegation(evidence)) {
      return "the claim and the closest reference sentence disagree on yes/no or allowed/not allowed";
    }
    return null;
  }

  function round3(value) {
    return Math.round(value * 1000) / 1000;
  }

  function verdictForClaim(claim, reference, referenceSentences, referenceTokens) {
    const claimTokens = contentTokens(claim);
    const [coverage, missingTerms] = coverageScore(claimTokens, referenceTokens);
    const [evidence, evidenceScore] = bestEvidence(claimTokens, referenceSentences);
    const claimNumbers = unique(numbersIn(claim));
    const referenceNumbers = new Set(numbersIn(reference));
    const missingNumbers = claimNumbers.filter((number) => !referenceNumbers.has(number));

    const [conflict, conflictEvidence] = numberConflict(claim, reference, referenceSentences);
    if (conflict) {
      return {
        claim,
        verdict: "contradicted",
        reason: conflict,
        evidence: conflictEvidence || evidence,
        coverage: round3(coverage),
        missing_terms: missingTerms,
        missing_numbers: missingNumbers,
      };
    }

    const polarity = polarityConflict(claim, evidence, evidenceScore);
    if (polarity && coverage >= 0.4) {
      return {
        claim,
        verdict: "contradicted",
        reason: polarity,
        evidence,
        coverage: round3(coverage),
        missing_terms: missingTerms,
        missing_numbers: missingNumbers,
      };
    }

    if (missingNumbers.length && coverage >= 0.4) {
      return {
        claim,
        verdict: "unsupported",
        reason: "the claim uses numbers that do not appear in the reference: " + missingNumbers.join(", "),
        evidence,
        coverage: round3(coverage),
        missing_terms: missingTerms,
        missing_numbers: missingNumbers,
      };
    }

    if (coverage >= 0.75 && !missingNumbers.length) {
      return {
        claim,
        verdict: "supported",
        reason: "most of the claim's terms appear in the reference",
        evidence,
        coverage: round3(coverage),
        missing_terms: missingTerms,
        missing_numbers: missingNumbers,
      };
    }

    if (coverage >= 0.4) {
      return {
        claim,
        verdict: "partial",
        reason: "some terms match the reference, but others do not",
        evidence,
        coverage: round3(coverage),
        missing_terms: missingTerms,
        missing_numbers: missingNumbers,
      };
    }

    let reason = "few of the claim's terms appear in the reference";
    if (missingTerms.length) {
      reason = "these terms are not in the reference: " + missingTerms.slice(0, 8).join(", ");
    }
    return {
      claim,
      verdict: "unsupported",
      reason,
      evidence,
      coverage: round3(coverage),
      missing_terms: missingTerms,
      missing_numbers: missingNumbers,
    };
  }

  function findOmissions(referenceSentences, answer) {
    const answerTokens = new Set(contentTokens(answer));
    const omissions = [];
    for (const sentence of referenceSentences) {
      const tokens = unique(contentTokens(sentence));
      if (tokens.length < 3 || !/[.!?]$/.test(sentence)) continue;
      const present = tokens.filter((token) => answerTokens.has(token)).length;
      if (present / tokens.length < 0.5) omissions.push(sentence);
    }
    return omissions;
  }

  function summarize(claims) {
    const summary = { supported: 0, partial: 0, unsupported: 0, contradicted: 0, total: claims.length };
    for (const claim of claims) summary[claim.verdict] += 1;
    return summary;
  }

  function check(reference, answer) {
    if (!reference.trim()) throw new Error("reference text is empty");
    if (!answer.trim()) throw new Error("answer text is empty");
    const split = splitClaims(reference);
    const punctuated = split.filter((sentence) => /[.!?]$/.test(sentence));
    const referenceSentences = punctuated.length ? punctuated : split;
    const referenceTokens = new Set(contentTokens(reference));
    const claims = splitClaims(answer).map((claim) =>
      verdictForClaim(claim, reference, referenceSentences, referenceTokens)
    );
    return {
      summary: summarize(claims),
      claims,
      omissions: findOmissions(referenceSentences, answer),
    };
  }

  root.Grounded = { check, splitClaims, contentTokens };
})(window);
