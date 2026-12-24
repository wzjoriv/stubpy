// Remembers how far the left sidebar is scrolled, so the next page opens with the sidebar where it was
// (restored before the page is drawn, in the theme's sidebar/scroll-end.html), and lets the browser fetch
// a docs page while the pointer rests on its link.
(() => {
  const key = (document.currentScript && document.currentScript.dataset.storageKey) || "docs-sidebar";
  if (HTMLScriptElement.supports && HTMLScriptElement.supports("speculationrules")) {
    const site = new URL(document.documentElement.dataset.content_root || "./", location.href).pathname;
    const rules = document.createElement("script");
    rules.type = "speculationrules";
    rules.textContent = JSON.stringify({
      prefetch: [{ where: { and: [{ href_matches: `${site}*` }, { not: { href_matches: `${site}_downloads/*` } }] },
                   eagerness: "moderate" }],
    });
    document.head.appendChild(rules);
  }

  // Before leaving: the sidebar's scroll and, for a sidebar link, where that link sat, so the next page puts
  // the same link at the same height.
  function watch() {
    const scroller = document.querySelector(".sidebar-scroll");
    if (!scroller) return;
    let clicked = null;
    scroller.addEventListener("click", (event) => {
      const link = event.target.closest("a[href]");
      if (link) {
        clicked = { href: link.href, offset: link.getBoundingClientRect().top - scroller.getBoundingClientRect().top };
      }
    });
    window.addEventListener("pagehide", () => {
      const state = { top: scroller.scrollTop, href: clicked && clicked.href, offset: clicked && clicked.offset };
      sessionStorage.setItem(key, JSON.stringify(state));
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", watch);
  } else {
    watch();
  }
})();
