// Filled in when each one is public. A null link is shown as not out yet, never as a dead link.
export const LINKS = {
  github: "https://github.com/SannyDermawan/Token-Tariff",
  article: "https://dev.to/sannydermawan/green-dashboard-wrong-answers-21-of-my-agents-24-mistakes-showed-no-error-so-i-made-them-red-2ni2" as string | null,
  video: null as string | null,
};
export const file = (path: string) => `${LINKS.github}/blob/main/${path}`;
