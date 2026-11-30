/*
 * FFCore web widget (15-1): one <script> tag on an intranet page.
 *
 *   <script src="<FFCore origin>/widget/ffcore-widget.js" data-channel="<channel id>"
 *           data-lang="tr" data-theme="system" async></script>
 *   <script>window.FFCoreWidget = { getToken: function () { return fetch(...).then(...) } };</script>
 *
 * `getToken` returns a short-lived token the page's own backend signs with the channel's key
 * (docs/kanallar.md). The script adds a chat button and an iframe served by FFCore itself: no
 * other address is loaded (airgap). It carries no text of its own: the button's label comes
 * from the iframe in the chosen language. Messages go to and come from the FFCore origin only.
 */
(function () {
  "use strict";
  var script = document.currentScript;
  if (!script || !script.src) return;
  var origin = new URL(script.src).origin;
  var channel = script.getAttribute("data-channel") || "";
  if (!/^[0-9a-fA-F-]{36}$/.test(channel)) {
    console.error("ffcore-widget: data-channel must be the channel id");
    return;
  }
  var lang = script.getAttribute("data-lang") || "";
  var theme = script.getAttribute("data-theme") || "";
  var query = new URLSearchParams();
  if (lang) query.set("lang", lang);
  if (theme) query.set("theme", theme);
  var frameUrl = origin + "/widget/" + channel + (query.toString() ? "?" + query.toString() : "");

  var button = document.createElement("button");
  button.type = "button";
  button.setAttribute("data-ffcore-widget", "button");
  button.setAttribute("aria-expanded", "false");
  button.style.cssText =
    "position:fixed;right:20px;bottom:20px;z-index:2147483646;width:56px;height:56px;border-radius:50%;" +
    "border:0;cursor:pointer;background:#1f6feb;color:#fff;box-shadow:0 4px 16px rgba(0,0,0,.25);" +
    "display:flex;align-items:center;justify-content:center;";
  button.innerHTML =
    '<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" ' +
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>';

  var frame = document.createElement("iframe");
  frame.src = frameUrl;
  frame.setAttribute("data-ffcore-widget", "frame");
  frame.setAttribute("allow", "clipboard-write");
  frame.style.cssText =
    "position:fixed;right:20px;bottom:88px;z-index:2147483647;width:min(400px,calc(100vw - 40px));" +
    "height:min(640px,calc(100vh - 120px));border:0;border-radius:12px;" +
    "box-shadow:0 8px 32px rgba(0,0,0,.3);display:none;background:transparent;";

  function post(message) {
    if (frame.contentWindow) frame.contentWindow.postMessage(message, origin);
  }

  function setOpen(open) {
    frame.style.display = open ? "block" : "none";
    button.setAttribute("aria-expanded", open ? "true" : "false");
    post({ type: "ffcore:visibility", open: open });
  }

  button.addEventListener("click", function () {
    setOpen(frame.style.display === "none");
  });

  window.addEventListener("message", function (event) {
    if (event.origin !== origin || event.source !== frame.contentWindow) return;
    var data = event.data || {};
    if (data.type === "ffcore:label" && typeof data.open === "string") {
      button.setAttribute("aria-label", data.open);
      button.title = data.open;
    } else if (data.type === "ffcore:close") {
      setOpen(false);
      button.focus();
    } else if (data.type === "ffcore:token-request") {
      var provider = window.FFCoreWidget && window.FFCoreWidget.getToken;
      if (typeof provider !== "function") {
        post({ type: "ffcore:token", id: data.id, error: "widget_token_provider_missing" });
        return;
      }
      Promise.resolve()
        .then(function () {
          return provider();
        })
        .then(function (token) {
          if (typeof token !== "string" || !token) throw new Error("empty");
          post({ type: "ffcore:token", id: data.id, token: token });
        })
        .catch(function () {
          post({ type: "ffcore:token", id: data.id, error: "widget_token_provider_failed" });
        });
    }
  });

  function mount() {
    document.body.appendChild(frame);
    document.body.appendChild(button);
  }
  if (document.body) mount();
  else document.addEventListener("DOMContentLoaded", mount);
})();
