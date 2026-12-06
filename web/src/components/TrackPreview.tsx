// Mini-Track-Vorschau: rendert die normalisierten Polylinien (aus der Analyse) als
// kleines SVG. data = JSON-String {"w","h","lines":[[[x,y],...],...]} oder null.
export function TrackPreview({ data, className }: { data?: string | null; className?: string }) {
  if (!data) return null;
  let p: { w: number; h: number; lines: number[][][]; bild?: string };
  try {
    p = JSON.parse(data);
  } catch {
    return null;
  }
  // Federation (03.12.2026): Partner-Session in Stufe 1 bringt ein Minibild der Fahrtform (transparent) — als
  // Maske in currentColor, damit es Hell/Dunkel und Knotenfarbe folgt wie die gezeichnete Mini-Spur
  if (p?.bild) {
    const m = `url("${p.bild}")`;
    return <span aria-hidden="true" className={`inline-block ${className ?? ""}`} style={{ backgroundColor: "currentColor",
      maskImage: m, WebkitMaskImage: m, maskSize: "contain", WebkitMaskSize: "contain", maskRepeat: "no-repeat",
      WebkitMaskRepeat: "no-repeat", maskPosition: "center", WebkitMaskPosition: "center" }} />;
  }
  if (!p?.lines?.length) return null;
  return (
    <svg viewBox={`0 0 ${p.w} ${p.h}`} className={className} preserveAspectRatio="xMidYMid meet" aria-hidden="true">
      {p.lines.map((line, i) => (
        <polyline
          key={i}
          points={line.map(([x, y]) => `${x},${y}`).join(" ")}
          fill="none"
          stroke="currentColor"
          strokeWidth={2.5}
          strokeLinejoin="round"
          strokeLinecap="round"
        />
      ))}
    </svg>
  );
}
