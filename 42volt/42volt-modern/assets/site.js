// 42Volt: theme toggle, RT 42 clock, project filter, YouTube click to load, image lightbox.
(function () {
  "use strict";
  var root = document.documentElement;

  // ---------- theme toggle ----------
  var toggle = document.querySelector(".theme-toggle");
  if (toggle) {
    toggle.addEventListener("click", function () {
      var current = root.getAttribute("data-theme") ||
        (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
      var next = current === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next);
      try { localStorage.setItem("theme", next); } catch (e) {}
    });
  }

  // ---------- RT 42 clock: seconds since the RT epoch, written in base 42 ----------
  var DIGITS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ∮ÄÖÜß@";
  var EPOCH = 943016400;
  function rt42(n) {
    var s = "";
    do { s = DIGITS.charAt(n % 42) + s; n = Math.floor(n / 42); } while (n > 0);
    return s;
  }
  var clocks = document.querySelectorAll("[data-rt42]");
  if (clocks.length) {
    var tick = function () {
      var v = rt42(Math.round(Date.now() / 1000) - EPOCH);
      for (var i = 0; i < clocks.length; i++) clocks[i].textContent = v;
    };
    tick();
    setInterval(tick, 1000);
  }

  // ---------- project filter ----------
  var filters = document.querySelector(".filters");
  if (filters) {
    var cards = document.querySelectorAll(".projects .card");
    filters.addEventListener("click", function (e) {
      var btn = e.target.closest("button[data-filter]");
      if (!btn) return;
      var f = btn.getAttribute("data-filter");
      filters.querySelectorAll("button").forEach(function (b) {
        b.setAttribute("aria-pressed", String(b === btn));
      });
      cards.forEach(function (c) {
        c.hidden = f !== "all" && c.getAttribute("data-cat") !== f;
      });
    });
    // "/#projekte-<category>" (breadcrumb on project pages): preselect that category and scroll to the section
    var fromHash = function () {
      var m = /^#projekte-(.+)$/.exec(location.hash);
      var pre = m && filters.querySelector('button[data-filter="' + m[1].replace(/[^a-z0-9-]/gi, "") + '"]');
      if (!pre) return;
      pre.click();
      var sec = document.getElementById("projekte");
      if (sec) sec.scrollIntoView();
    };
    fromHash();
    window.addEventListener("hashchange", fromHash);
  }

  // ---------- YouTube: load only after a click ----------
  document.addEventListener("click", function (e) {
    var a = e.target.closest(".video-load");
    if (!a) return;
    e.preventDefault();
    var f = document.createElement("iframe");
    f.src = a.getAttribute("data-embed");
    f.title = a.getAttribute("data-title") || "Video";
    f.allow = "autoplay; encrypted-media; picture-in-picture; fullscreen";
    f.allowFullscreen = true;
    f.referrerPolicy = "strict-origin-when-cross-origin";
    a.replaceWith(f);
  });

  // ---------- lightbox ----------
  var IMG = /\.(jpe?g|png|gif|webp)$/i;
  var links = Array.prototype.filter.call(document.querySelectorAll(".prose a"), function (a) {
    return IMG.test(a.getAttribute("href") || "") && a.querySelector("img");
  });
  if (!links.length || typeof HTMLDialogElement !== "function") return;

  var dlg = document.createElement("dialog");
  dlg.className = "lightbox";
  dlg.setAttribute("aria-label", "Bildansicht");
  dlg.innerHTML =
    '<figure><img alt=""><figcaption></figcaption></figure>' +
    '<button type="button" class="lb-close" aria-label="Schliessen">✕</button>' +
    '<button type="button" class="lb-prev" aria-label="Vorheriges Bild">‹</button>' +
    '<button type="button" class="lb-next" aria-label="Nächstes Bild">›</button>';
  document.body.appendChild(dlg);
  var big = dlg.querySelector("img");
  var cap = dlg.querySelector("figcaption");
  var idx = 0;

  function caption(a) {
    var fig = a.closest("figure");
    var fc = fig && fig.querySelector("figcaption");
    return fc ? fc.textContent : "";
  }
  function show(i) {
    idx = (i + links.length) % links.length;
    var a = links[idx];
    big.src = a.href;
    big.alt = a.querySelector("img").alt || "";
    cap.textContent = caption(a);
    dlg.querySelector(".lb-prev").hidden = dlg.querySelector(".lb-next").hidden = links.length < 2;
  }
  links.forEach(function (a, i) {
    a.addEventListener("click", function (e) {
      if (e.metaKey || e.ctrlKey || e.shiftKey) return;
      e.preventDefault();
      show(i);
      dlg.showModal();
    });
  });
  dlg.querySelector(".lb-close").addEventListener("click", function () { dlg.close(); });
  dlg.querySelector(".lb-prev").addEventListener("click", function () { show(idx - 1); });
  dlg.querySelector(".lb-next").addEventListener("click", function () { show(idx + 1); });
  dlg.addEventListener("click", function (e) { if (e.target === dlg || e.target.tagName === "FIGURE") dlg.close(); });
  dlg.addEventListener("keydown", function (e) {
    if (e.key === "ArrowLeft") show(idx - 1);
    if (e.key === "ArrowRight") show(idx + 1);
  });
  dlg.addEventListener("close", function () { big.removeAttribute("src"); });
})();
