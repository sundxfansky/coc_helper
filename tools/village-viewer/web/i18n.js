import {guest} from "./guest.js";

export const language = document.documentElement.lang;
const messages = JSON.parse(document.getElementById("locale-strings").textContent);

export const locale = ({en:"en-US", fr:"fr-FR", "zh-CN":"zh-CN"})[language] ?? "en-US";

export function t(key, values = {}) {
  return messages[key].replace(/\{([a-z_]+)\}/g, (_, value) => values[value]);
}

export function api(path, options = {}) {
  // A browser or proxy can replace Accept-Language. Keep the catalogue
  // and validation messages in the same locale as the rendered page.
  const url = new URL(path, location.origin);
  url.searchParams.set("lang", language);
  const headers = { ...options.headers, "Accept-Language": language };
  if (guest && url.origin === location.origin) headers["X-COCHelper-Guest"] = guest;
  return fetch(url, { ...options, headers });
}
