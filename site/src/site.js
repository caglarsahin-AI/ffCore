/* Axentra · FF ürün ailesi sitesi · küçük yardımcılar: tema, mobil menü, form ön seçimi, gönderildi notu. JS olmadan site çalışır. */
(function () {
  var root = document.documentElement;
  function readTheme() { try { return localStorage.getItem('ff-theme'); } catch (e) { return null; } }
  function writeTheme(v) { try { if (v) localStorage.setItem('ff-theme', v); else localStorage.removeItem('ff-theme'); } catch (e) {} }
  var saved = readTheme(); if (saved === 'light' || saved === 'dark') root.setAttribute('data-theme', saved);
  var qt = new URLSearchParams(location.search).get('theme'); if (qt === 'light' || qt === 'dark') root.setAttribute('data-theme', qt);
  var tb = document.getElementById('theme-btn');
  if (tb) tb.addEventListener('click', function () {
    var cur = root.getAttribute('data-theme');
    var sysDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
    var effective = cur || (sysDark ? 'dark' : 'light');
    var next = effective === 'dark' ? 'light' : 'dark';
    root.setAttribute('data-theme', next); writeTheme(next);
  });
  // dönen görünümler (.slider): data-wait saniyede bir sıradaki .slide; üzerine gelince ve odakta bekler, noktaya basılınca kalıcı durur,
  // "hareketi azalt" ayarında hiç dönmez. ?view=2 ile o görünüm sabit açılır (ekran görüntüsü için).
  Array.prototype.forEach.call(document.querySelectorAll('.slider'), function (s) {
    var ps = s.querySelectorAll('.slide'), bs = s.querySelectorAll('.slider-dots button'), cur = 0, hold = false, stopped = false;
    function show(i) {
      cur = i;
      for (var j = 0; j < ps.length; j++) {
        ps[j].classList.toggle('on', j === i); ps[j].inert = j !== i; ps[j].setAttribute('aria-hidden', j === i ? 'false' : 'true');
        if (bs[j]) bs[j].setAttribute('aria-pressed', j === i ? 'true' : 'false');
      }
    }
    Array.prototype.forEach.call(bs, function (b, i) { b.addEventListener('click', function () { stopped = true; show(i); }); });
    s.addEventListener('mouseenter', function () { hold = true; }); s.addEventListener('mouseleave', function () { hold = false; });
    s.addEventListener('focusin', function () { hold = true; }); s.addEventListener('focusout', function () { hold = false; });
    var v = parseInt(new URLSearchParams(location.search).get('view'), 10);
    if (v >= 1 && v <= ps.length) { stopped = true; show(v - 1); } else show(0);
    if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) stopped = true;
    setInterval(function () { if (!stopped && !hold && !document.hidden) show((cur + 1) % ps.length); }, (parseFloat(s.getAttribute('data-wait')) || 5) * 1000);
  });
  var mb = document.getElementById('menu-btn'), nav = document.getElementById('nav');
  if (mb && nav) mb.addEventListener('click', function () { var open = nav.classList.toggle('open'); mb.setAttribute('aria-expanded', open ? 'true' : 'false'); });
  var q = new URLSearchParams(location.search);
  var sel = document.getElementById('product');
  if (sel && q.get('product')) { var v = q.get('product'); for (var i = 0; i < sel.options.length; i++) if (sel.options[i].value === v) sel.selectedIndex = i; }
  var src = document.getElementById('source_page'); if (src) src.value = document.referrer || location.pathname;
  var sent = document.getElementById('sent'); if (sent && q.get('sent') === '1') { sent.hidden = false; var f = document.getElementById('contact-form'); if (f) f.hidden = true; }
})();
