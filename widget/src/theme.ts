/** The owner's colours, sent by backend_v2. Anything not chosen keeps the default. */
export interface WidgetColors {
  primary?: string;
  background?: string;
  text?: string;
}

const DARK = "#111827";

/** How light a "#rrggbb" colour looks, from 0 to 1. */
function luminance(hex: string) {
  const [r, g, b] = [1, 3, 5].map((start) => {
    const c = parseInt(hex.slice(start, start + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string) {
  const [high, low] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (high + 0.05) / (low + 0.05);
}

const mix = (color: string, share: number, other: string) =>
  `color-mix(in srgb, ${color} ${share}%, ${other})`;

/** The stylesheet variables that the chosen colours change. */
export function themeVariables({ primary, background, text }: WidgetColors) {
  const variables: Record<string, string> = {};
  const bg = background || "#ffffff";
  const ink = text || DARK;
  if (primary) {
    variables["--primary"] = primary;
    variables["--primary-dark"] = mix(primary, 85, "black");
    variables["--primary-light"] = mix(primary, 10, bg);
    variables["--link"] = primary;
    // Text on the accent colour must stay readable on a pale accent.
    variables["--on-primary"] =
      contrast(primary, "#ffffff") >= contrast(primary, DARK) ? "#ffffff" : DARK;
  }
  if (background || text) {
    variables["--bg"] = bg;
    variables["--text"] = ink;
    variables["--bg-muted"] = mix(ink, 4, bg);
    variables["--border"] = mix(ink, 14, bg);
    variables["--text-muted"] = mix(ink, 65, bg);
  }
  if (luminance(bg) < 0.2) {
    variables["--supported"] = "#4ade80";
    variables["--partial"] = "#fbbf24";
  }
  return variables;
}

/** Set on the widget's own element, so it wins over the stylesheet. */
export function applyColors(host: HTMLElement, colors: WidgetColors | null) {
  for (const name of Array.from(host.style)) {
    if (name.startsWith("--")) host.style.removeProperty(name);
  }
  for (const [name, value] of Object.entries(themeVariables(colors ?? {}))) {
    host.style.setProperty(name, value);
  }
  host.toggleAttribute("data-themed", !!colors);
}
