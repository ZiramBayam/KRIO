import { ArrowRight } from "lucide-react";
import { formatDistanceKm } from "@/lib/geocode";

export interface RouteLineProps {
  origin: string;
  destination: string;
  distanceKm?: number | null;
  className?: string;
}

export function RouteLine({ origin, destination, distanceKm = null, className = "" }: RouteLineProps) {
  const distText = formatDistanceKm(distanceKm);

  return (
    <div
      className={`route-line ${className}`.trim()}
      role="group"
      aria-label={`Rute dari ${origin} ke ${destination}${distText ? `, sekitar ${distText}` : ""}`}
    >
      <div className="route-inline-flow">
        <span className="route-label" title={origin}>
          {origin}
        </span>
        <ArrowRight size={14} strokeWidth={2} className="route-inline-arrow" aria-hidden="true" />
        <span className="route-label" title={destination}>
          {destination}
        </span>
      </div>
      {distText && <span className="route-dist-text num">{distText}</span>}
    </div>
  );
}
