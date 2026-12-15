/* Finite highlights of static diagrams. No requests or storage. */
(() => {
  if (!("IntersectionObserver" in window)) return;

  const sequences = [...document.querySelectorAll(".product-sequence")];
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  const toggle = document.querySelector("#motion-toggle");
  const playButtons = [...document.querySelectorAll("[data-replay-label]")];
  let paused = false;

  function updatePause() {
    document.body.toggleAttribute("data-motion-paused", paused || document.hidden);
  }

  function updatePreferences() {
    toggle.hidden = reduced.matches;
    playButtons.forEach((button) => { button.hidden = reduced.matches; });
    if (reduced.matches) {
      sequences.forEach((sequence) => sequence.classList.remove("is-running"));
    }
    updatePause();
  }

  toggle.addEventListener("click", () => {
    paused = !paused;
    toggle.textContent = paused ? "Resume motion" : "Pause motion";
    updatePause();
  });

  playButtons.forEach((button) => {
    const sequence = document.getElementById(button.getAttribute("aria-controls"));
    button.addEventListener("click", () => {
      if (reduced.matches) return;
      sequence.classList.remove("is-running");
      // Restart from the first cue, including if playback was already in progress.
      void sequence.offsetWidth;
      sequence.classList.add("is-running");
      button.textContent = button.dataset.replayLabel;
    });
  });

  const seen = new WeakSet();
  const observer = new IntersectionObserver((entries) => {
    entries.forEach(({ target, isIntersecting, intersectionRatio }) => {
      const visible = isIntersecting && intersectionRatio >= 0.15;
      target.classList.toggle("is-visible", visible);
      if (visible && target.hasAttribute("data-autoplay") && !reduced.matches && !seen.has(target)) {
        seen.add(target);
        target.classList.add("is-running");
      }
    });
  }, { threshold: 0.15 });
  sequences.forEach((sequence) => observer.observe(sequence));
  reduced.addEventListener("change", updatePreferences);
  document.addEventListener("visibilitychange", updatePause);
  updatePreferences();
})();
