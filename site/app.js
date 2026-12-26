(() => {
  const STORAGE_KEY = "color-scheme";
  const metaScheme = document.querySelector('meta[name="color-scheme"]');
  const systemDark = window.matchMedia("(prefers-color-scheme: dark)");

  function getStoredScheme() {
    try {
      const value = localStorage.getItem(STORAGE_KEY);
      return value === "light" || value === "dark" ? value : null;
    } catch {
      return null;
    }
  }

  function applyScheme(value) {
    if (!metaScheme) return;
    metaScheme.content = value || "light dark";
  }

  const themeToggle = document.getElementById("theme-toggle");
  if (themeToggle) {
    themeToggle.addEventListener("click", () => {
      const currentSystem = systemDark.matches ? "dark" : "light";
      const rendered = getStoredScheme() || currentSystem;
      const target = rendered === "dark" ? "light" : "dark";

      try {
        if (target === currentSystem) {
          localStorage.removeItem(STORAGE_KEY);
          applyScheme(null);
        } else {
          localStorage.setItem(STORAGE_KEY, target);
          applyScheme(target);
        }
      } catch {
        applyScheme(target);
      }
    });
  }

  window.addEventListener("storage", (event) => {
    if (event.key === STORAGE_KEY) {
      applyScheme(getStoredScheme());
    }
  });

  // Print button on /cv/
  const printBtn = document.getElementById("cv-print-btn");
  if (printBtn) {
    printBtn.addEventListener("click", () => window.print());
  }

  // Catalog filtering & search
  const cards = Array.from(document.querySelectorAll(".project-card"));
  const chips = Array.from(document.querySelectorAll("[data-filter]"));
  const searchInput = document.getElementById("project-search");
  const statusEl = document.getElementById("results-status");

  let activeFilter = "all";

  function updateCatalog() {
    if (!cards.length) return;
    const query = (searchInput ? searchInput.value : "").trim().toLowerCase();
    let visibleCount = 0;

    for (const card of cards) {
      const category = card.dataset.category || "";
      const hasLive = card.dataset.hasLive === "true";
      const haystack = (card.dataset.search || "").toLowerCase();

      const matchesFilter =
        activeFilter === "all" ||
        (activeFilter === "live" && hasLive) ||
        category === activeFilter;

      const matchesQuery = !query || haystack.includes(query);
      const show = matchesFilter && matchesQuery;
      card.hidden = !show;
      if (show) visibleCount += 1;
    }

    if (statusEl) {
      statusEl.textContent =
        visibleCount === cards.length
          ? `Mostrando ${visibleCount} proyectos`
          : `Mostrando ${visibleCount} de ${cards.length} proyectos`;
    }
  }

  for (const chip of chips) {
    chip.addEventListener("click", () => {
      activeFilter = chip.dataset.filter || "all";
      for (const c of chips) {
        c.setAttribute("aria-pressed", String(c === chip));
      }
      updateCatalog();
    });
  }

  if (searchInput) {
    searchInput.addEventListener("input", updateCatalog);
  }

  // Native <dialog closedby="any"> preview lightbox with Safari fallback
  const dialog = document.getElementById("preview-dialog");
  if (dialog) {
    const dialogTitle = document.getElementById("dialog-title");
    const dialogMeta = document.getElementById("dialog-meta");
    const dialogDesc = document.getElementById("dialog-desc");
    const dialogImg = document.getElementById("dialog-image");
    const dialogLive = document.getElementById("dialog-live-link");
    const dialogRepo = document.getElementById("dialog-repo-link");

    document.addEventListener("click", (event) => {
      const trigger = event.target.closest("[data-preview-btn]");
      if (!trigger) return;
      const card = trigger.closest(".project-card");
      if (!card) return;

      if (dialogTitle) dialogTitle.textContent = card.dataset.title || "";
      if (dialogMeta) dialogMeta.textContent = card.dataset.meta || "";
      if (dialogDesc) dialogDesc.textContent = card.dataset.description || "";

      const shot = card.dataset.screenshot || "";
      if (dialogImg) {
        if (shot) {
          dialogImg.src = shot;
          dialogImg.alt = `Vista previa de ${card.dataset.title || "proyecto"}`;
          dialogImg.hidden = false;
        } else {
          dialogImg.hidden = true;
        }
      }

      const liveUrl = card.dataset.liveUrl || "";
      if (dialogLive) {
        if (liveUrl) {
          dialogLive.href = liveUrl;
          dialogLive.hidden = false;
        } else {
          dialogLive.hidden = true;
        }
      }

      const repoUrl = card.dataset.repoUrl || "";
      if (dialogRepo) {
        if (repoUrl) {
          dialogRepo.href = repoUrl;
          dialogRepo.hidden = false;
        } else {
          dialogRepo.hidden = true;
        }
      }

      dialog.showModal();
    });

    // Mandatory fallback for browsers without native `closedby` support (e.g. Safari)
    if (!("closedBy" in HTMLDialogElement.prototype)) {
      dialog.addEventListener("click", (event) => {
        if (event.target !== dialog) return;
        const rect = dialog.getBoundingClientRect();
        const isInside =
          rect.top <= event.clientY &&
          event.clientY <= rect.top + rect.height &&
          rect.left <= event.clientX &&
          event.clientX <= rect.left + rect.width;
        if (!isInside) dialog.close();
      });
    }
  }
})();
