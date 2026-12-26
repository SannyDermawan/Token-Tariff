// Small line icons, drawn for this page.
const P: Record<string, string> = {
  ask: "M5 7h22v14H14l-6 5v-5H5z M11 12h10 M11 16h6",
  globe: "M16 5a11 11 0 1 0 0 22a11 11 0 0 0 0-22z M5 16h22 M16 5c-7 7-7 15 0 22 M16 5c7 7 7 15 0 22",
  chip: "M9 9h14v14H9z M13 13h6v6h-6z M12 5v4 M20 5v4 M12 23v4 M20 23v4 M5 12h4 M5 20h4 M23 12h4 M23 20h4",
  eye: "M4 16c6-10 18-10 24 0c-6 10-18 10-24 0z M16 12a4 4 0 1 0 0 8a4 4 0 0 0 0-8z",
  check: "M6 17l7 7L27 8",
  cross: "M8 8l16 16 M24 8L8 24",
  tool: "M20 6a6 6 0 0 0-6 8L5 23l4 4l9-9a6 6 0 0 0 8-6l-4 3l-4-1l-1-4z",
  box: "M5 10l11-5l11 5v12l-11 5l-11-5z M5 10l11 5l11-5 M16 15v12",
  search: "M14 6a8 8 0 1 0 0 16a8 8 0 0 0 0-16z M20 20l7 7",
  bell: "M9 21V14a7 7 0 0 1 14 0v7l2 2H7z M14 26h4",
  pen: "M6 26l2-7L21 6l5 5L13 24z M18 9l5 5",
  pin: "M16 28c7-8 9-11 9-15a9 9 0 0 0-18 0c0 4 2 7 9 15z M16 10a3 3 0 1 0 0 6a3 3 0 0 0 0-6z",
  map: "M4 8l8-3l8 3l8-3v19l-8 3l-8-3l-8 3z M12 5v19 M20 8v19",
};
export const Icon = ({ name }: { name: string }) => (
  <svg className="ico" viewBox="0 0 32 32" aria-hidden="true"><path d={P[name]} /></svg>
);
