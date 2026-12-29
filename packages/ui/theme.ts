const themeKey = "samadhan.theme";

export function isDarkTheme() {
  return document.documentElement.dataset.theme === "dark";
}

export function setDarkTheme(dark: boolean) {
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  localStorage.setItem(themeKey, dark ? "dark" : "light");
}

export function initTheme() {
  document.documentElement.dataset.theme = localStorage.getItem(themeKey) === "dark" ? "dark" : "light";
}
