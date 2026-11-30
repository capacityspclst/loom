/*
 * Loom Studio brand layer. Runs after Langflow's app has loaded and keeps
 * re-applying as the single-page app re-renders:
 *  - the Loom mark and wordmark in the header,
 *  - Loom's voice for the words a builder sees most (theme README),
 *  - no links to Langflow's GitHub and Discord,
 *  - "Sign out" ends the Loom session (oauth2-proxy), not only Langflow's.
 * No colors here: styling lives in loom-theme.css and studio.css.
 */
(function () {
  "use strict";

  var PRODUCT = "Loom Studio";
  var COPY = [
    ["Welcome to Langflow", "Let's build your first agent"],
    ["Your new favorite way to ship Agents", "Pick what it should help with and we'll set up the pieces."],
    ["Create first flow", "Create your first agent"],
    ["New Flow", "New agent"],
    ["Already have a flow? Drag and drop to upload.", "Already have an agent file? Drag and drop it here."],
  ];
  var HIDE = [
    '[data-testid="empty_page_github_button"]',
    '[data-testid="empty_page_discord_button"]',
    '[data-testid="empty_page_logo_light"]',
    '[data-testid="empty_page_logo_dark"]',
    '[data-testid="menu_github_button"]',
    '[data-testid="menu_discord_button"]',
    '[data-testid="menu_twitter_button"]',
  ];
  // Clickable items hidden by their visible text (upstream community links).
  var HIDE_TEXT = ["Star repo for updates", "Join the community"];

  function markUrl() {
    return document.body.classList.contains("dark") ? "./loom/loom-mark-dark.svg" : "./loom/loom-mark.svg";
  }

  function brandHeader() {
    var home = document.querySelector('[data-testid="app-header"] button[aria-label="Go to home"]');
    if (!home) return;
    var img = home.querySelector("img.loom-mark");
    if (!img) {
      home.innerHTML = "";
      home.classList.add("loom-home");
      img = document.createElement("img");
      img.className = "loom-mark";
      img.alt = "";
      var word = document.createElement("span");
      word.className = "loom-wordmark";
      word.textContent = "loom";
      home.appendChild(img);
      home.appendChild(word);
    }
    var want = markUrl();
    if (img.getAttribute("src") !== want) img.setAttribute("src", want);
  }

  function hideLinks() {
    HIDE.forEach(function (sel) {
      document.querySelectorAll(sel).forEach(function (el) {
        el.style.display = "none";
      });
    });
    document.querySelectorAll("button, a, [role=menuitem]").forEach(function (el) {
      if (HIDE_TEXT.indexOf(el.textContent.trim()) !== -1) el.style.display = "none";
    });
    document.querySelectorAll('[data-testid="header_right_section_wrapper"] button').forEach(function (b) {
      var label = b.querySelector(".sr-only");
      if (label && /GitHub|Discord/.test(label.textContent)) b.style.display = "none";
    });
  }

  function rewriteText(root) {
    var walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null);
    var node;
    while ((node = walker.nextNode())) {
      var parent = node.parentElement;
      if (!parent || parent.closest("textarea, input, [contenteditable], .react-flow__node, pre, code")) continue;
      var text = node.nodeValue;
      var next = text;
      for (var i = 0; i < COPY.length; i++) {
        if (next.trim() === COPY[i][0]) next = next.replace(COPY[i][0], COPY[i][1]);
      }
      if (next.indexOf("Langflow") !== -1 && !parent.closest("a[href*='langflow.org'], a[href*='docs']")) {
        next = next.replace(/Langflow/g, PRODUCT);
      }
      if (next !== text) node.nodeValue = next;
    }
  }

  function signOutThroughLoom(event) {
    var item = event.target.closest("[role=menuitem], button");
    if (!item || item.textContent.trim() !== "Logout") return;
    event.preventDefault();
    event.stopPropagation();
    fetch("./api/v1/logout", { method: "POST", credentials: "include" }).finally(function () {
      window.location.href = "/oauth2/sign_out?rd=" + encodeURIComponent(window.location.origin + "/");
    });
  }

  var queued = false;
  function apply() {
    queued = false;
    if (document.title !== PRODUCT) document.title = PRODUCT;
    brandHeader();
    hideLinks();
    if (document.body) rewriteText(document.body);
  }
  function schedule() {
    if (!queued) {
      queued = true;
      window.requestAnimationFrame(apply);
    }
  }

  document.addEventListener("click", signOutThroughLoom, true);
  new MutationObserver(schedule).observe(document.documentElement, {
    childList: true,
    subtree: true,
    characterData: true,
    attributes: true,
    attributeFilter: ["class"],
  });
  schedule();
})();
