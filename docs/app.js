const POLICY = `Refund and support policy

Customers may request a refund within 14 days of purchase.
Digital products are non-refundable once downloaded.
Shipping fees are not refunded.
Approved refunds are issued to the original payment method within 5-7 business days.
Opened physical items can be returned only if they are defective.
Support is available Monday through Friday, 9am to 5pm Eastern.`;

const CASES = {
  supported:
    "You can request a refund within 14 days of purchase. Shipping fees are not refunded. Approved refunds go back to the original payment method within 5-7 business days.",
  unsupported:
    "You have 30 days to get a full refund, including shipping. We also offer free overnight return labels and weekend support.",
  mixed:
    "You can request a refund within 14 days of purchase. Digital products can always be refunded, even after download. Support is available 24/7.",
  contradicts: "Shipping fees are refunded. Digital products remain refundable after download.",
  offtopic: "Our founder prefers pour-over coffee and bikes to the office on Thursdays.",
};

const referenceEl = document.getElementById("reference");
const answerEl = document.getElementById("answer");
const errorEl = document.getElementById("error");
const resultsEl = document.getElementById("results");
const summaryEl = document.getElementById("summary");
const claimsEl = document.getElementById("claims");
const omissionsWrap = document.getElementById("omissions-wrap");
const omissionsEl = document.getElementById("omissions");

function loadCase(name) {
  referenceEl.value = POLICY;
  answerEl.value = CASES[name];
  runCheck();
}

function showError(message) {
  errorEl.hidden = !message;
  errorEl.textContent = message || "";
}

function renderReport(report) {
  const summary = report.summary;
  summaryEl.textContent =
    summary.supported +
    " supported, " +
    summary.partial +
    " partial, " +
    summary.unsupported +
    " unsupported, " +
    summary.contradicted +
    " contradicted (" +
    summary.total +
    " claims)";

  claimsEl.innerHTML = "";
  report.claims.forEach((claim) => {
    const item = document.createElement("li");
    item.className = "claim " + claim.verdict;
    item.innerHTML =
      '<span class="badge">' +
      claim.verdict +
      "</span>" +
      "<p>" +
      escapeHtml(claim.claim) +
      "</p>" +
      '<p class="meta">Reason: ' +
      escapeHtml(claim.reason) +
      "</p>" +
      (claim.evidence ? '<p class="meta">Evidence: ' + escapeHtml(claim.evidence) + "</p>" : "") +
      (claim.missing_terms.length
        ? '<p class="meta">Unmatched terms: ' + escapeHtml(claim.missing_terms.join(", ")) + "</p>"
        : "");
    claimsEl.appendChild(item);
  });

  omissionsEl.innerHTML = "";
  report.omissions.forEach((sentence) => {
    const item = document.createElement("li");
    item.textContent = sentence;
    omissionsEl.appendChild(item);
  });
  omissionsWrap.hidden = report.omissions.length === 0;
  resultsEl.hidden = false;
}

function escapeHtml(value) {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function runCheck() {
  showError("");
  try {
    renderReport(window.Grounded.check(referenceEl.value, answerEl.value));
  } catch (error) {
    resultsEl.hidden = true;
    showError(error.message);
  }
}

document.querySelectorAll("[data-case]").forEach((button) => {
  button.addEventListener("click", () => loadCase(button.getAttribute("data-case")));
});

document.getElementById("checker-form").addEventListener("submit", (event) => {
  event.preventDefault();
  runCheck();
});

loadCase("mixed");
