'use strict';
(() => {
  let active = null;
  document.querySelectorAll('[data-video]').forEach(box => {
    const id = box.dataset.video;
    if (!/^[A-Za-z0-9_-]{11}$/.test(id)) return;
    const start = box.querySelector('.load-video');
    const close = box.querySelector('.close-video');
    const placeholder = box.querySelector('.placeholder');
    const stage = box.querySelector('.video-stage');
    start.hidden = false;
    const stop = (focus = true) => {
      stage.querySelector('iframe')?.remove();
      placeholder.hidden = false;
      close.hidden = true;
      active = null;
      if (focus) start.focus();
    };
    close.addEventListener('click', () => stop());
    start.addEventListener('click', () => {
      if (active) active(false);
      const frame = document.createElement('iframe');
      frame.src = `https://www.youtube-nocookie.com/embed/${id}?autoplay=1&rel=0&hl=de` + (box.dataset.cc === '1' ? '&cc_load_policy=1&cc_lang_pref=de' : '');
      frame.title = start.dataset.title;
      frame.allow = 'autoplay; encrypted-media; picture-in-picture; fullscreen';
      frame.allowFullscreen = true;
      frame.referrerPolicy = 'strict-origin-when-cross-origin';
      frame.tabIndex = 0;
      placeholder.hidden = true;
      stage.append(frame);
      close.hidden = false;
      active = stop;
      frame.focus();
    });
  });
})();
