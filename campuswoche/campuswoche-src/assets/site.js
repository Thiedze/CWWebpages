// Campuswoche: theme toggle, mobile menu, YouTube and map click to load, image lightbox, notification form.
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

  // ---------- mobile menu ----------
  var header = document.querySelector(".site-header");
  var menuBtn = document.querySelector(".menu-toggle");
  if (header && menuBtn) {
    menuBtn.addEventListener("click", function () {
      var open = header.classList.toggle("open");
      menuBtn.setAttribute("aria-expanded", String(open));
    });
  }

  // ---------- Google Maps: load only after a click ----------
  document.addEventListener("click", function (e) {
    var a = e.target.closest(".map-load");
    if (!a) return;
    e.preventDefault();
    var f = document.createElement("iframe");
    f.src = a.getAttribute("data-embed");
    f.title = "Karte";
    f.loading = "lazy";
    f.referrerPolicy = "no-referrer-when-downgrade";
    a.replaceWith(f);
  });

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

  // ---------- notification form: send to Brevo in the background ----------
  var notify = document.querySelector(".notify-form");
  if (notify && window.fetch && window.FormData) {
    var msg = notify.querySelector(".notify-msg");
    var showMsg = function (text, isError) {
      msg.textContent = text;
      msg.hidden = false;
      msg.classList.toggle("error", !!isError);
    };
    notify.addEventListener("submit", function (ev) {
      ev.preventDefault();
      var btn = notify.querySelector("button");
      btn.disabled = true;
      fetch(notify.action + "?isAjax=1", { method: "POST", body: new FormData(notify) })
        .then(function (r) { return r.json().catch(function () { return { success: r.ok }; }); })
        .then(function (data) {
          if (data && data.success) {
            notify.classList.add("done");
            showMsg("Fast geschafft! Wir haben dir eine Mail geschickt. Bitte klick auf den Link darin, um deine Anmeldung zu bestätigen.");
          } else {
            showMsg("Das hat nicht geklappt. Bitte prüf deine Adresse und versuch es noch einmal.", true);
            btn.disabled = false;
          }
        })
        .catch(function () {
          showMsg("Gerade gibt es ein Verbindungsproblem. Bitte versuch es später noch einmal.", true);
          btn.disabled = false;
        });
    });
  }

  // ---------- countdown to the next Campuswoche (homepage hero) ----------
  var cd = document.querySelector(".countdown");
  if (cd) {
    var start = Date.parse(cd.dataset.start), end = Date.parse(cd.dataset.end);
    var startLine = document.querySelector(".countdown-start");
    var cells = {};
    cd.querySelectorAll("[data-unit]").forEach(function (b) { cells[b.dataset.unit] = b; });
    var pad = function (n) { return n < 10 ? "0" + n : String(n); };
    var tick = function () {
      var now = Date.now();
      if (now >= end) {                      // over: hide everything until the next date is set
        cd.hidden = true;
        if (startLine) startLine.hidden = true;
        return false;
      }
      cd.hidden = false;
      if (now >= start) {                    // running right now
        cd.classList.add("is-live");
        if (startLine) startLine.hidden = true;
        return true;
      }
      var s = Math.floor((start - now) / 1000);
      cells.d.textContent = String(Math.floor(s / 86400));
      cells.h.textContent = pad(Math.floor(s / 3600) % 24);
      cells.m.textContent = pad(Math.floor(s / 60) % 60);
      cells.s.textContent = pad(s % 60);
      return true;
    };
    if (!isNaN(start) && !isNaN(end) && tick()) {
      var timer = setInterval(function () { if (!tick()) clearInterval(timer); }, 1000);
    }
  }

  // ---------- lightbox ----------
  var IMG = /\.(jpe?g|png|gif|webp)$/i;
  var links = Array.prototype.filter.call(document.querySelectorAll(".prose a, .gallery a, .bestof a, a.rb-poster"), function (a) {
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
