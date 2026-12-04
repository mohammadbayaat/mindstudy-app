// منوی کناری روی موبایل: کشویی و کامل بسته می‌شود.
(function () {
  function sidebar() { return document.getElementById('sidebar'); }
  function overlay() { return document.getElementById('navOverlay'); }
  function toggle() { return document.getElementById('navToggle'); }

  function setOpen(open) {
    const el = sidebar();
    const ov = overlay();
    const btn = toggle();
    if (!el) return;
    el.classList.toggle('open', open);
    if (ov) ov.classList.toggle('is-open', open);
    if (btn) btn.setAttribute('aria-expanded', open ? 'true' : 'false');
    document.body.classList.toggle('nav-locked', open);
  }

  window.toggleNav = function () {
    const el = sidebar();
    setOpen(!(el && el.classList.contains('open')));
  };
  window.openNav = function () { setOpen(true); };
  window.closeNav = function () { setOpen(false); };

  document.addEventListener('click', (e) => {
    const el = sidebar();
    if (!el || !el.classList.contains('open')) return;
    if (el.contains(e.target) || (e.target.closest && e.target.closest('#navToggle'))) return;
    setOpen(false);
  });

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') setOpen(false);
  });

  // با تغییر اندازه به دسکتاپ، منو نباید قفل‌شده بماند.
  window.addEventListener('resize', () => {
    if (window.innerWidth > 820) setOpen(false);
  });

  // کلیک روی هر لینک منو، منو را می‌بندد (تا صفحهٔ بعد پشت منو باز نشود).
  document.addEventListener('click', (e) => {
    const link = e.target.closest && e.target.closest('.sidebar .nav-item');
    if (link) setOpen(false);
  });
})();
