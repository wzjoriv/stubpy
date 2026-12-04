// The language menu (devkit.docs_i18n.switcher): the same page in another language's tree, ../<lang>/<page>.
(function () {
  const me = document.currentScript;
  const langs = JSON.parse(me.dataset.languages || "{}");
  const current = me.dataset.current;
  if (me.dataset.rtl) document.documentElement.dir = "rtl";

  function place(select) {
    const spots = [".article-header-buttons", ".header-article-items__end", ".navbar-header-items__end",
                   ".wy-side-nav-search", "header", "body"];
    for (const css of spots) {
      const spot = document.querySelector(css);
      if (spot) { spot.prepend(select); return; }
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    const codes = Object.keys(langs);
    if (codes.length < 2) return;
    const root = new URL(document.documentElement.dataset.content_root || "./", location.href);
    const page = location.href.slice(root.href.length);
    const select = document.createElement("select");
    select.className = "docs-i18n-menu";
    select.setAttribute("aria-label", "Language");
    for (const code of codes) {
      const option = new Option(langs[code], code, false, code === current);
      option.lang = code.replace("_", "-");
      select.add(option);
    }
    select.addEventListener("change", function () {
      try { localStorage.setItem("docs-i18n-lang", select.value); } catch (e) {}    // the start page opens it next time
      location.href = new URL("../" + select.value + "/" + page, root).href;
    });
    place(select);
  });
})();
