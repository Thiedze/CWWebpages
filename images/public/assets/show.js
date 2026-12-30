// Slideshow for the monitors: new photos first, then random. Keeps running without a connection.
(function () {
  "use strict";
  var d = document.body.dataset, q = "?key=" + encodeURIComponent(d.key) + "&lang=" + d.lang;
  var a = document.getElementById("a"), b = document.getElementById("b"), name = document.getElementById("name"), empty = document.getElementById("empty");
  var photos = [], fresh = [], seen = {}, first = true, last = "";
  function load() {
    return fetch(d.base + "/show/feed" + q, { headers: { Accept: "application/json" } }).then(function (r) { if (!r.ok) { throw 0; } return r.json(); }).then(function (j) {
      photos = j.photos;
      var ids = {}; photos.forEach(function (p) { ids[p.id] = 1; if (!seen[p.id]) { seen[p.id] = 1; if (!first) { fresh.push(p); } } });
      fresh = fresh.filter(function (p) { return ids[p.id]; });
      if (first) { fresh = photos.slice(0, 5); first = false; }
      empty.hidden = photos.length > 0;
      if (last && !ids[last]) { a.className = b.className = ""; name.textContent = ""; last = ""; }   // removed by the team: off the screen
    }).catch(function () {});
  }
  function pick() {
    if (fresh.length) { return fresh.shift(); }
    var others = photos.filter(function (p) { return p.id !== last; });
    return others.length ? others[Math.floor(Math.random() * others.length)] : null;
  }
  function next() {
    var p = pick();
    if (!p) { return setTimeout(next, 3000); }
    b.onload = function () { b.className = "on"; a.className = ""; name.textContent = p.name; last = p.id; var t = a; a = b; b = t; setTimeout(next, 7000); };
    b.onerror = function () { setTimeout(next, 2000); };
    b.src = d.base + "/show/photo/" + p.id + q;
  }
  load().then(next);
  setInterval(load, 15000);
  setInterval(function () { fetch(location.href).then(function (r) { if (r.ok) { location.reload(); } }).catch(function () {}); }, 6 * 3600 * 1000);
})();
