// Filled in when each one is public. A null link is shown as not out yet, never as a dead link.
export const LINKS = {
  github: "https://github.com/SannyDermawan/Token-Tariff",
  article: null as string | null,
  video: null as string | null,
};
export const file = (path: string) => `${LINKS.github}/blob/main/${path}`;
