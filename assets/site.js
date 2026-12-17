/* Shared behaviour for static pages: language switch and page title. */
document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".lang-switch button").forEach((button) => {
    button.addEventListener("click", () => setLang(button.dataset.lang));
  });
  if (typeof applyI18n === "function") applyI18n();
});
