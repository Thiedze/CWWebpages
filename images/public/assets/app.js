// Upload, gallery viewer and review. Everything else works without JavaScript.
(function () {
  "use strict";
  var base = document.body.dataset.base, csrf = document.body.dataset.csrf;
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };

  function post(path, data) {
    return fetch(base + path, { method: "POST", body: data, headers: { "X-CSRF": csrf, Accept: "application/json" } }).then(function (r) {
      if (r.status === 401) { location.href = base + "/login"; }
      return r.json().catch(function () { return {}; }).then(function (j) { return { ok: r.ok, status: r.status, data: j }; });
    });
  }

  // ---- show at once that a tap was noticed, and prevent sending twice
  $$("form:not([data-ask])").forEach(function (f) {
    f.addEventListener("submit", function () { var b = document.activeElement && f.contains(document.activeElement) && document.activeElement.tagName === "BUTTON" ? document.activeElement : $("button", f); setTimeout(function () { b.disabled = true; b.setAttribute("aria-busy", "true"); }, 0); });
  });
  window.addEventListener("pageshow", function () { $$("[aria-busy]").forEach(function (b) { b.disabled = false; b.removeAttribute("aria-busy"); }); });

  // ---- upload: scale to 2560 px in the browser, which also drops GPS and other metadata
  var up = $("#uploader");
  if (up) {
    var files = $("#files"), bar = $("progress", up), status = $(".status", up), problems = $(".problems", up), again = $(".again", up);
    var queue = [], failed = [], busy = false, total = 0, done = 0, sent = 0;

    var shrink = function (file) {
      return createImageBitmap(file, { imageOrientation: "from-image" }).catch(function () {
        return new Promise(function (ok, no) {
          var i = new Image(); i.onload = function () { ok(i); }; i.onerror = no; i.src = URL.createObjectURL(file);
        });
      }).then(function (img) {
        var w = img.naturalWidth || img.width, h = img.naturalHeight || img.height, f = Math.min(1, 2560 / Math.max(w, h));
        var c = document.createElement("canvas"); c.width = Math.round(w * f); c.height = Math.round(h * f);
        var x = c.getContext("2d"); x.fillStyle = "#fff"; x.fillRect(0, 0, c.width, c.height); x.drawImage(img, 0, 0, c.width, c.height);
        if (img.close) { img.close(); }
        return new Promise(function (ok, no) { c.toBlob(function (b) { b ? ok(b) : no(); }, "image/jpeg", 0.88); });
      });
    };
    var problem = function (file, text) { var li = document.createElement("li"); li.textContent = file.name + ": " + text; problems.appendChild(li); };
    var wait = function (ms) { return new Promise(function (r) { setTimeout(r, ms); }); };

    // a lost connection is retried on its own; the server recognises a photo it already has
    var send = function (blob, tries) {
      var d = new FormData(); d.append("photo", blob, "photo.jpg");
      return post("/upload", d).then(function (r) {
        if (r.status >= 500 && tries < 3) { return wait(2000 * (tries + 1)).then(function () { return send(blob, tries + 1); }); }
        return r;
      }, function () {
        if (tries >= 8) { return { ok: false, retry: true, data: {} }; }
        status.textContent = up.dataset.offline;
        return wait(Math.min(15000, 1500 * (tries + 1))).then(function () { return send(blob, tries + 1); });
      });
    };
    var work = function () {
      var file = queue.shift();
      if (!file) {
        busy = false; bar.hidden = true; status.textContent = sent ? up.dataset.sent : ""; again.hidden = !failed.length;
        if (sent && !failed.length && !problems.children.length) { location.reload(); }
        return;
      }
      busy = true; bar.hidden = false; bar.value = done / total;
      status.textContent = up.dataset.sending.replace("{n}", done + 1).replace("{all}", total);
      shrink(file).then(function (b) { return send(b, 0); }, function () { return { ok: false, data: { message: up.dataset.unreadable } }; }).then(function (r) {
        done++;
        if (r.ok) { sent++; } else { problem(file, r.data.message || up.dataset.failed); if (r.retry || r.status >= 500) { failed.push(file); } }
        work();
      });
    };
    var add = function (list) {
      if (!busy) { total = done = sent = 0; problems.textContent = ""; }
      list.forEach(function (f) { if (/^video\//.test(f.type)) { problem(f, up.dataset.video); } else { queue.push(f); total++; } });
      if (!busy) { work(); }
    };
    files.addEventListener("change", function () { add(Array.prototype.slice.call(files.files)); files.value = ""; });
    again.addEventListener("click", function () { var f = failed; failed = []; again.hidden = true; add(f); });
    window.addEventListener("beforeunload", function (e) { if (busy) { e.preventDefault(); } });
  }

  // ---- delete: the first tap asks, the second hides the photo at once and deletes it in the background
  $$("form[data-ask]").forEach(function (f) {
    var button = $("button", f), html = button.innerHTML, look = button.className, timer;
    var reset = function () { clearTimeout(timer); delete f.dataset.sure; button.className = look; button.innerHTML = html; };
    f.addEventListener("submit", function (e) {
      e.preventDefault();
      if (!f.dataset.sure) {
        f.dataset.sure = 1; button.className = "no"; button.textContent = f.dataset.ask; timer = setTimeout(reset, 4000);
        return;
      }
      var li = f.closest("li");
      reset(); li.hidden = true;
      var back = function () { li.hidden = false; button.className = "no"; button.textContent = f.dataset.failed; timer = setTimeout(reset, 4000); };
      post("/photo/delete", new FormData(f)).then(function (r) { if (r.ok || r.status === 404) { li.remove(); } else { back(); } }, back);
    });
  });

  // ---- gallery viewer
  var viewer = $("#viewer");
  if (viewer && viewer.showModal) {
    var links = $$("[data-viewer] a"), at = 0;
    var show = function (i) { at = (i + links.length) % links.length; $("img", viewer).src = links[at].href; $("a", viewer).href = links[at].dataset.download; };
    links.forEach(function (a) { a.addEventListener("click", function (e) { e.preventDefault(); show(links.indexOf(a)); viewer.showModal(); }); });
    viewer.addEventListener("click", function (e) {
      if (e.target.dataset.go) { show(at + Number(e.target.dataset.go)); }
      if ("close" in e.target.dataset) { viewer.close(); }
      if ("report" in e.target.dataset) { sheet.showModal(); }
    });
    var sheet = $("#report"), toast = $("#toast");
    var say = function (text) { toast.textContent = text; toast.hidden = false; setTimeout(function () { toast.hidden = true; }, 6000); };
    if (sheet) {
      sheet.addEventListener("click", function (e) {
        if ("close" in e.target.dataset) { sheet.close(); }
        if (!e.target.dataset.reason) { return; }
        var a = links[at], d = new FormData(); d.append("id", a.dataset.id); d.append("reason", e.target.dataset.reason);
        sheet.close(); viewer.close();
        post("/report", d).then(function (r) {
          say(r.data.message || sheet.dataset.failed);
          if (r.data.hidden) { a.closest("li").remove(); links = links.filter(function (x) { return x !== a; }); }
        }, function () { say(sheet.dataset.failed); });
      });
    }
    viewer.addEventListener("keydown", function (e) { if (e.key === "ArrowLeft") { show(at - 1); } if (e.key === "ArrowRight") { show(at + 1); } });
    var x0 = null;
    viewer.addEventListener("touchstart", function (e) { x0 = e.touches.length === 1 ? e.touches[0].clientX : null; }, { passive: true });
    viewer.addEventListener("touchend", function (e) { if (x0 !== null) { var d = e.changedTouches[0].clientX - x0; if (Math.abs(d) > 60) { show(at + (d < 0 ? 1 : -1)); } x0 = null; } });
  }

  // ---- review
  var deck = $("#review");
  if (deck) {
    var reasons = $("#reasons"), undo = $("#undo"), last = null, current = null, isDeck = deck.classList.contains("deck"), isReports = deck.classList.contains("grid-host");
    var act = function (li, action, reason) {
      var d = new FormData(); d.append("id", li.dataset.id); d.append("action", action); d.append("reason", reason || "");
      return post("/review", d).then(function (r) {
        if (!r.ok) { alert(deck.dataset.failed); return false; }
        var b = $("#waiting"); b.textContent = r.data.waiting; b.hidden = !r.data.waiting;
        return true;
      }, function () { alert(deck.dataset.failed); return false; });
    };
    var finish = function (li, action, reason) {
      act(li, action, reason).then(function (ok) {
        if (!ok) { return; }
        li.remove();
        if (isReports) { if (!$("li", deck) || !$$("section", deck).every(function (s) { return $("li", s); })) { location.reload(); } return; }
        last = li; undo.hidden = !isDeck; $(".empty").hidden = !!deck.children.length;
        if (isDeck && !deck.children.length) { fetch(location.href).then(function (r) { return r.text(); }).then(function (t) { if (t.indexOf("data-id=") > 0) { location.reload(); } }); }
      });
    };
    document.addEventListener("click", function (e) {
      var b = e.target.closest("button"); if (!b) { return; }
      var li = b.closest("li[data-id]");
      if (b.dataset.name) { var n = new FormData(); n.append("owner", b.dataset.name); post("/name/show", n).then(function (r) { b.replaceWith(r.data.name || deck.dataset.failed); }); return; }
      if (b === undo && last) { var l = last; act(l, "undo").then(function (ok) { if (ok) { deck.prepend(l); last = null; undo.hidden = true; $(".empty").hidden = true; } }); }
      else if ("askReason" in b.dataset) { current = li; reasons.showModal(); }
      else if (b.dataset.reason) { reasons.close(); finish(current, "reject", b.dataset.reason); }
      else if ("close" in b.dataset && reasons.open) { reasons.close(); }
      else if (b.dataset.act === "best") { act(li, "best").then(function (ok) { if (ok) { b.setAttribute("aria-pressed", b.getAttribute("aria-pressed") !== "true"); } }); }
      else if (b.dataset.act) { finish(li, b.dataset.act); }
    });
  }
})();
