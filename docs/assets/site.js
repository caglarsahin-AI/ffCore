/* Axentra · FF ürün ailesi sitesi · küçük yardımcılar: tema, mobil menü, form ön seçimi, gönderildi notu, kaydırınca açılma. JS olmadan site çalışır. */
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
  // kaydırınca açılma (5 Aralık 2026): bölüm içeriği ekrana girerken bir kez yükselerek belirir. Izgara çocukları sırayla gelir.
  // Yükleme anında ekranda olanlar gizlenmez (titreme olmasın). "Hareketi azalt" ayarında ve ?reveal=0 ile kapalıdır (ekran görüntüsü için).
  if ('IntersectionObserver' in window && !(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) && new URLSearchParams(location.search).get('reveal') !== '0') {
    var GROUPS = 'prows starts plain3 grid steps aud'.split(' '), STAGGER = { plain3: 1, grid: 1, steps: 1, aud: 1 }, items = [];
    Array.prototype.forEach.call(document.querySelectorAll('.sec > .wrap > *, .statement > .wrap > *, .cta-band > .wrap > *'), function (el) {
      var g = null; for (var i = 0; i < GROUPS.length; i++) if (el.classList.contains(GROUPS[i])) g = GROUPS[i];
      if (!g) { items.push(el); return; }
      Array.prototype.forEach.call(el.children, function (c, j) { if (STAGGER[g]) c.style.setProperty('--rv-d', Math.min(j, 5) * 80 + 'ms'); items.push(c); });
    });
    var vh = window.innerHeight, io = new IntersectionObserver(function (es) {
      es.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } });
    }, { rootMargin: '0px 0px -8% 0px', threshold: 0.05 });
    items.forEach(function (el) { if (el.getBoundingClientRect().top < vh) return; el.classList.add('rv'); io.observe(el); });
    root.classList.add('js-rv');
  }
  // tanıtım videosu: kapak tıklanınca YouTube oynatıcısı (çerezsiz alan adı) yüklenir; tıklamadan önce YouTube'a istek gitmez. JS yoksa bağlantı YouTube'u açar.
  Array.prototype.forEach.call(document.querySelectorAll('a.vid[data-yt]'), function (a) {
    a.addEventListener('click', function (e) {
      if (e.ctrlKey || e.metaKey || e.shiftKey || location.protocol === 'file:') return;   // yeni sekme isteği ve file:// (YouTube gömmeyi reddeder) bağlantı olarak kalır
      e.preventDefault();
      var f = document.createElement('iframe');
      f.src = 'https://www.youtube-nocookie.com/embed/' + encodeURIComponent(a.getAttribute('data-yt')) + '?autoplay=1&rel=0&playsinline=1';
      f.title = a.getAttribute('data-title') || 'Video'; f.allow = 'autoplay; encrypted-media; picture-in-picture; fullscreen'; f.allowFullscreen = true;
      var d = document.createElement('div'); d.className = 'vid on'; d.appendChild(f); a.parentNode.replaceChild(d, a);
    });
  });
  var mb = document.getElementById('menu-btn'), nav = document.getElementById('nav');
  if (mb && nav) mb.addEventListener('click', function () { var open = nav.classList.toggle('open'); mb.setAttribute('aria-expanded', open ? 'true' : 'false'); });
  var q = new URLSearchParams(location.search);
  var sel = document.getElementById('product');
  if (sel && q.get('product')) { var v = q.get('product'); for (var i = 0; i < sel.options.length; i++) if (sel.options[i].value === v) sel.selectedIndex = i; }
  var src = document.getElementById('source_page'); if (src) src.value = document.referrer || location.pathname;
  var sent = document.getElementById('sent'); if (sent && q.get('sent') === '1') { sent.hidden = false; var f = document.getElementById('contact-form'); if (f) f.hidden = true; }
})();
