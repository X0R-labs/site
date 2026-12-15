/* CSS sequences share one pause state and replay without changing the sample data. */
(() => {
  const sequences = [...document.querySelectorAll(".product-sequence")];
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  const toggle = document.querySelector("#motion-toggle");
  const playButtons = [...document.querySelectorAll("[data-replay-label]")];
  let paused = false;

  function autoplay(sequence) {
    if (!paused && !document.hidden && !reduced.matches &&
        sequence.classList.contains("is-visible") && sequence.hasAttribute("data-autoplay")) {
      sequence.classList.add("is-running");
    }
  }

  function setVisibility(sequence, visible) {
    sequence.classList.toggle("is-visible", visible);
    if (visible) autoplay(sequence);
  }

  function updatePause() {
    document.body.toggleAttribute("data-motion-paused", paused || document.hidden);
    sequences.forEach(autoplay);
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
      if (sequence.classList.contains("is-running")) {
        // Finished CSS animations retain their final frames until replay.
        sequence.getAnimations({ subtree: true }).forEach((animation) => {
          animation.currentTime = 0;
        });
      } else {
        sequence.classList.add("is-running");
      }
      button.textContent = button.dataset.replayLabel;
    });
  });

  const header = document.querySelector(".site-header");
  const headerHeight = header.offsetHeight;
  if ("IntersectionObserver" in window) {
    const observer = new IntersectionObserver((entries) => {
      entries.forEach(({ target, isIntersecting }) => setVisibility(target, isIntersecting));
    }, { rootMargin: `-${headerHeight}px 0px 0px` });
    sequences.forEach((sequence) => observer.observe(sequence));
  } else {
    // The fallback reads geometry together and only schedules work as the viewport changes.
    let frame = 0;
    function checkViewport() {
      frame = 0;
      const visible = sequences.map((sequence) => {
        const { top, bottom } = sequence.getBoundingClientRect();
        return bottom > headerHeight && top < innerHeight;
      });
      sequences.forEach((sequence, index) => setVisibility(sequence, visible[index]));
    }
    function queueViewportCheck() {
      if (!frame) frame = requestAnimationFrame(checkViewport);
    }
    addEventListener("scroll", queueViewportCheck, { passive: true });
    addEventListener("resize", queueViewportCheck);
    queueViewportCheck();
  }
  reduced.addEventListener("change", updatePreferences);
  document.addEventListener("visibilitychange", updatePause);
  updatePreferences();
})();
