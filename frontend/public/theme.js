// Runs before the first paint so the saved theme never flashes.
(function () {
  var theme = "system";
  try {
    theme = localStorage.getItem("setupmedic-theme") || "system";
  } catch (error) {
    // Storage can be blocked. The system theme is used instead.
  }
  var dark = theme === "dark" || (theme === "system" && matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
})();
