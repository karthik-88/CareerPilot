const tokenForm = document.querySelector("#token-form");
const tokenInput = document.querySelector("#api-token");
const tokenStatus = document.querySelector("#token-status");
const disconnectButton = document.querySelector("#disconnect-button");
const oidcLoginLink = document.querySelector("#oidc-login-link");
const apiServerForm = document.querySelector("#api-server-form");
const apiServerInput = document.querySelector("#api-server-url");
const apiServerStatus = document.querySelector("#api-server-status");
const filterForm = document.querySelector("#job-filter-form");
const jobResults = document.querySelector("#job-results");
const jobStatus = document.querySelector("#job-status");
const shortlistResults = document.querySelector("#shortlist-results");
const shortlistStatus = document.querySelector("#shortlist-status");
const chatMessages = document.querySelector("#chat-messages");
const chatStatus = document.querySelector("#chat-status");
const resumeResults = document.querySelector("#resume-results");
const resumeStatus = document.querySelector("#resume-status");

let bearerToken = "";
let oidcSignedIn = false;
let conversationId = null;
let apiBaseUrl = window.localStorage.getItem("careerpilot-api-url") || (
  window.location.hostname === "localhost" && !window.location.port
    ? ""
    : window.location.origin
);

function setStatus(target, message, kind = "") {
  target.textContent = message;
  target.classList.toggle("is-error", kind === "error");
  target.classList.toggle("is-success", kind === "success");
}

function makeElement(tag, text, className = "") {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) {
    node.textContent = String(text);
  }
  if (className) {
    node.className = className;
  }
  return node;
}

function errorMessage(error) {
  return error instanceof Error ? error.message : "An unexpected error occurred.";
}

async function apiRequest(path, options = {}) {
  if (!apiBaseUrl) {
    throw new Error("Set the API server URL before making requests.");
  }
  const headers = new Headers(options.headers || {});
  if (bearerToken) {
    headers.set("Authorization", `Bearer ${bearerToken}`);
  }

  const response = await fetch(new URL(path, apiBaseUrl), {
    ...options,
    headers,
    credentials: options.credentials || "include",
  });
  let body = null;
  if (response.status !== 204) {
    const contentType = response.headers.get("content-type") || "";
    body = contentType.includes("application/json")
      ? await response.json()
      : await response.text();
  }

  if (!response.ok) {
    const detail = body && typeof body === "object" ? body.detail : body;
    const message =
      typeof detail === "string" ? detail : JSON.stringify(detail || "Request failed.");
    throw new Error(`${response.status}: ${message}`);
  }
  return body;
}

function updateApiServerLink() {
  const docsLink = document.querySelector(".docs-link");
  docsLink.href = apiBaseUrl ? new URL("/docs", apiBaseUrl).href : "#";
}

function setConnected(connected) {
  document.querySelectorAll("[data-auth-required]").forEach((control) => {
    control.disabled = !connected;
  });
  disconnectButton.hidden = !connected;
  if (connected) {
    setStatus(
      tokenStatus,
      oidcSignedIn
        ? "Signed in with your identity provider."
        : "Connected. Token is held in memory for this page.",
      "success",
    );
  } else {
    setStatus(
      tokenStatus,
      "Connect to use your shortlist, chat, and resume analysis.",
    );
  }
}

apiServerForm.addEventListener("submit", (event) => {
  event.preventDefault();
  let serverUrl;
  try {
    serverUrl = new URL(apiServerInput.value.trim());
  } catch {
    setStatus(apiServerStatus, "Enter a valid API server URL.", "error");
    return;
  }

  const localHosts = new Set(["localhost", "127.0.0.1", "[::1]"]);
  if (
    !["https:", "http:"].includes(serverUrl.protocol) ||
    serverUrl.username ||
    serverUrl.password ||
    serverUrl.pathname !== "/" ||
    serverUrl.search ||
    serverUrl.hash ||
    (serverUrl.protocol === "http:" && !localHosts.has(serverUrl.hostname))
  ) {
    setStatus(
      apiServerStatus,
      "Use an HTTPS origin without a path; HTTP is allowed only for localhost.",
      "error",
    );
    return;
  }

  const nextApiBaseUrl = serverUrl.origin;
  try {
    window.localStorage.setItem("careerpilot-api-url", nextApiBaseUrl);
  } catch {
    setStatus(apiServerStatus, "Could not save the API server URL on this device.", "error");
    return;
  }

  if (bearerToken) {
    bearerToken = "";
    tokenInput.value = "";
    conversationId = null;
    setConnected(false);
    emptyState(shortlistResults, "Connect your token to view saved jobs.");
    emptyState(chatMessages, "Connect your token to start a conversation.");
  }
  apiBaseUrl = nextApiBaseUrl;
  updateApiServerLink();
  setStatus(apiServerStatus, `Using ${apiBaseUrl}.`, "success");
  loadJobs();
  loadMetadata();
  loadAuthentication();
});

function emptyState(target, message) {
  target.replaceChildren(makeElement("p", message, "empty-state"));
}

function renderSkills(target, skills) {
  const list = makeElement("div", undefined, "skill-list");
  (skills || []).forEach((skill) => {
    list.append(makeElement("span", skill, "skill-chip"));
  });
  if (!skills || skills.length === 0) {
    list.append(makeElement("span", "No listed skills", "match-detail"));
  }
  target.append(list);
}

function renderJobCard(job, mode = "browse") {
  const card = makeElement("article", undefined, "job-card");
  const heading = makeElement("div", undefined, "job-heading");
  heading.append(makeElement("h3", job.role || "Untitled role"));
  if (job.remote) {
    heading.append(makeElement("span", "Remote", "badge"));
  }
  card.append(heading);
  card.append(
    makeElement(
      "p",
      [job.company, job.location, job.experience].filter(Boolean).join(" · "),
      "job-meta",
    ),
  );
  if (typeof job.url === "string") {
    try {
      const postingUrl = new URL(job.url);
      if (postingUrl.protocol === "https:") {
        const postingLink = makeElement("a", "View original job posting");
        postingLink.href = postingUrl.href;
        postingLink.target = "_blank";
        postingLink.rel = "noopener noreferrer";
        card.append(postingLink);
      }
    } catch {
      // Ignore malformed URLs rather than rendering an unsafe link.
    }
  }
  renderSkills(card, job.skills);

  const action = makeElement(
    "button",
    mode === "shortlist" ? "Remove from shortlist" : "Add to shortlist",
  );
  action.type = "button";
  if (mode === "shortlist") {
    action.className = "button-secondary";
    action.addEventListener("click", async () => {
      try {
        await apiRequest(`/shortlist/${encodeURIComponent(job.id)}`, {
          method: "DELETE",
        });
        await loadShortlist();
      } catch (error) {
        setStatus(shortlistStatus, errorMessage(error), "error");
      }
    });
  } else {
    action.addEventListener("click", async () => {
      if (!bearerToken) {
        tokenInput.focus();
        setStatus(tokenStatus, "Connect a token before saving jobs.");
        return;
      }
      action.disabled = true;
      try {
        const result = await apiRequest(
          `/shortlist/${encodeURIComponent(job.id)}`,
          { method: "POST" },
        );
        setStatus(shortlistStatus, result.message, "success");
        await loadShortlist();
      } catch (error) {
        setStatus(jobStatus, errorMessage(error), "error");
      } finally {
        action.disabled = false;
      }
    });
  }
  card.append(action);
  return card;
}

function renderJobs(target, jobs, mode = "browse") {
  target.replaceChildren();
  if (!jobs || jobs.length === 0) {
    emptyState(target, "No jobs found. Try changing your filters.");
    return;
  }
  jobs.forEach((job) => target.append(renderJobCard(job, mode)));
}

async function loadJobs(event) {
  event?.preventDefault();
  const params = new URLSearchParams();
  const values = new FormData(filterForm);
  ["role", "location", "experience", "skills", "remote"].forEach((key) => {
    const value = String(values.get(key) || "").trim();
    if (value) {
      params.set(key, value);
    }
  });
  const suffix = params.size ? `?${params.toString()}` : "";
  setStatus(jobStatus, "Loading jobs...");
  try {
    const jobs = await apiRequest(`/jobs${suffix}`);
    renderJobs(jobResults, jobs);
    setStatus(jobStatus, `${jobs.length} job${jobs.length === 1 ? "" : "s"} found.`);
  } catch (error) {
    renderJobs(jobResults, []);
    setStatus(jobStatus, errorMessage(error), "error");
  }
}

async function loadShortlist() {
  if (!bearerToken) {
    emptyState(shortlistResults, "Connect your token to view saved jobs.");
    return;
  }
  setStatus(shortlistStatus, "Loading shortlist...");
  try {
    const jobs = await apiRequest("/shortlist");
    renderJobs(shortlistResults, jobs, "shortlist");
    setStatus(shortlistStatus, `${jobs.length} saved job${jobs.length === 1 ? "" : "s"}.`);
  } catch (error) {
    setStatus(shortlistStatus, errorMessage(error), "error");
  }
}

function appendChatMessage(speaker, message) {
  const item = makeElement(
    "div",
    undefined,
    `chat-message${speaker === "You" ? " from-user" : ""}`,
  );
  item.append(makeElement("strong", speaker));
  item.append(makeElement("p", message));
  chatMessages.append(item);
  chatMessages.scrollTop = chatMessages.scrollHeight;
}

function renderMatch(match) {
  const card = makeElement("article", undefined, "match-card");
  const heading = makeElement("div", undefined, "match-heading");
  heading.append(makeElement("h3", match.job.role || "Untitled role"));
  heading.append(makeElement("span", `${match.score}% match`, "match-score"));
  card.append(heading);
  card.append(
    makeElement(
      "p",
      [match.job.company, match.job.location].filter(Boolean).join(" · "),
      "job-meta",
    ),
  );
  card.append(
    makeElement(
      "p",
      `Matched: ${(match.matched_skills || []).join(", ") || "None"}`,
      "match-detail",
    ),
  );
  card.append(
    makeElement(
      "p",
      `To build: ${(match.missing_skills || []).join(", ") || "No missing listed skills"}`,
      "match-detail",
    ),
  );
  return card;
}

tokenForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const candidate = tokenInput.value.trim();
  if (!candidate) {
    setStatus(tokenStatus, "Enter a bearer token.", "error");
    return;
  }

  bearerToken = candidate;
  const submitButton = tokenForm.querySelector('button[type="submit"]');
  submitButton.disabled = true;
  setStatus(tokenStatus, "Checking token...");
  try {
    const jobs = await apiRequest("/shortlist");
    tokenInput.value = "";
    setConnected(true);
    renderJobs(shortlistResults, jobs, "shortlist");
    setStatus(shortlistStatus, `${jobs.length} saved job${jobs.length === 1 ? "" : "s"}.`);
  } catch (error) {
    bearerToken = "";
    setConnected(false);
    setStatus(tokenStatus, errorMessage(error), "error");
  } finally {
    submitButton.disabled = false;
  }
});

disconnectButton.addEventListener("click", async () => {
  if (oidcSignedIn) {
    try {
      await apiRequest("/auth/logout", { method: "POST" });
    } catch (error) {
      setStatus(tokenStatus, errorMessage(error), "error");
      return;
    }
  }
  bearerToken = "";
  oidcSignedIn = false;
  tokenInput.value = "";
  conversationId = null;
  setConnected(false);
  emptyState(shortlistResults, "Connect your token to view saved jobs.");
  setStatus(shortlistStatus, "");
  emptyState(chatMessages, "Connect your token to start a conversation.");
  emptyState(resumeResults, "Analyze a PDF to see your skill matches.");
  setStatus(resumeStatus, "");
});

filterForm.addEventListener("submit", loadJobs);
document.querySelector("#clear-filters").addEventListener("click", () => {
  filterForm.reset();
  loadJobs();
});
document.querySelector("#refresh-shortlist").addEventListener("click", loadShortlist);

document.querySelector("#chat-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const prompt = document.querySelector("#chat-prompt").value.trim();
  if (!prompt || !bearerToken) {
    return;
  }

  const submitButton = event.currentTarget.querySelector('button[type="submit"]');
  submitButton.disabled = true;
  appendChatMessage("You", prompt);
  document.querySelector("#chat-prompt").value = "";
  setStatus(chatStatus, "CareerPilot is thinking...");
  try {
    const result = await apiRequest("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        prompt,
        ...(conversationId ? { conversation_id: conversationId } : {}),
      }),
    });
    conversationId = result.conversation_id;
    appendChatMessage("CareerPilot", result.response);
    setStatus(chatStatus, "Reply received.", "success");
  } catch (error) {
    setStatus(chatStatus, errorMessage(error), "error");
  } finally {
    submitButton.disabled = false;
  }
});

document.querySelector("#delete-conversation").addEventListener("click", async () => {
  if (!bearerToken) {
    return;
  }
  if (conversationId) {
    const confirmed = window.confirm(
      "Delete this saved conversation and its history?",
    );
    if (!confirmed) {
      return;
    }
    try {
      await apiRequest(`/chat/${encodeURIComponent(conversationId)}`, {
        method: "DELETE",
      });
    } catch (error) {
      setStatus(chatStatus, errorMessage(error), "error");
      return;
    }
  }
  conversationId = null;
  emptyState(chatMessages, "Start a conversation by sending a message.");
  setStatus(chatStatus, "Conversation cleared.");
});

document.querySelector("#resume-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const file = document.querySelector("#resume-file").files[0];
  if (!file || !bearerToken) {
    return;
  }
  if (file.size > 5 * 1024 * 1024) {
    setStatus(resumeStatus, "Resume PDF must be no larger than 5 MB.", "error");
    return;
  }

  const submitButton = event.currentTarget.querySelector('button[type="submit"]');
  submitButton.disabled = true;
  resumeResults.replaceChildren();
  setStatus(resumeStatus, "Analyzing resume...");
  try {
    const formData = new FormData();
    formData.append("file", file);
    const result = await apiRequest("/resume/analyze", {
      method: "POST",
      body: formData,
    });

    const skillsHeading = makeElement("h3", "Skills found");
    resumeResults.append(skillsHeading);
    renderSkills(resumeResults, result.skills);
    const matchesHeading = makeElement("h3", "Job matches");
    matchesHeading.className = "match-section-heading";
    resumeResults.append(matchesHeading);
    (result.matches || []).forEach((match) => {
      resumeResults.append(renderMatch(match));
    });
    setStatus(resumeStatus, result.data_notice || "Analysis complete.", "success");
  } catch (error) {
    setStatus(resumeStatus, errorMessage(error), "error");
  } finally {
    submitButton.disabled = false;
  }
});

async function loadMetadata() {
  if (!apiBaseUrl) {
    setStatus(document.querySelector("#data-notice"), "Set the API server URL to connect.");
    return;
  }
  try {
    const metadata = await apiRequest("/meta");
    setStatus(document.querySelector("#data-notice"), metadata.data_notice);
  } catch (error) {
    setStatus(document.querySelector("#data-notice"), errorMessage(error), "error");
  }
}

async function loadAuthentication() {
  if (!apiBaseUrl) {
    oidcLoginLink.hidden = true;
    return;
  }
  try {
    const status = await apiRequest("/auth/status");
    oidcLoginLink.hidden = !status.oidc_enabled;
    oidcLoginLink.href = new URL("/auth/login", apiBaseUrl).href;
    if (status.oidc_enabled) {
      const session = await apiRequest("/auth/me");
      oidcSignedIn = session.authenticated;
      if (oidcSignedIn) {
        bearerToken = "";
        setConnected(true);
        await loadShortlist();
      }
    }
  } catch (error) {
    setStatus(tokenStatus, errorMessage(error), "error");
  }
}

setConnected(false);
apiServerInput.value = apiBaseUrl;
updateApiServerLink();
setStatus(
  apiServerStatus,
  apiBaseUrl ? `Using ${apiBaseUrl}.` : "Set the HTTPS URL of your CareerPilot API.",
);
emptyState(shortlistResults, "Connect your token to view saved jobs.");
emptyState(resumeResults, "Analyze a PDF to see your skill matches.");
loadJobs();
loadMetadata();
loadAuthentication();
