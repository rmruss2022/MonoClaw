/**
 * Vector icon set — the same line icons used across the openhome web UI,
 * rendered with react-native-svg (no more emoji in the tab bar / screens).
 */
import React from "react";
import Svg, { Path, Rect, Circle } from "react-native-svg";

export type IconName =
  | "home" | "lights" | "climate" | "speakers" | "tv" | "settings"
  | "cook" | "briefings" | "you" | "music" | "mic";

interface Props { name: IconName; color?: string; size?: number; strokeWidth?: number }

export function Icon({ name, color = "#ece9f5", size = 24, strokeWidth = 1.9 }: Props) {
  const common = {
    stroke: color, fill: "none" as const, strokeWidth,
    strokeLinecap: "round" as const, strokeLinejoin: "round" as const,
  };
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24">
      {name === "home" && (<>
        <Path d="M3 10.5 12 3l9 7.5" {...common} />
        <Path d="M5 9.5V20a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9.5" {...common} />
      </>)}
      {name === "lights" && (<>
        <Path d="M9 18h6" {...common} />
        <Path d="M10 21h4" {...common} />
        <Path d="M8.5 14a6 6 0 1 1 7 0c-.6.5-1 1.2-1 2H9.5c0-.8-.4-1.5-1-2Z" {...common} />
      </>)}
      {name === "climate" && (
        <Path d="M14 14.76V5a2 2 0 0 0-4 0v9.76a4 4 0 1 0 4 0Z" {...common} />
      )}
      {name === "speakers" && (<>
        <Rect x="6" y="3" width="12" height="18" rx="2" {...common} />
        <Circle cx="12" cy="14" r="3.5" {...common} />
        <Circle cx="12" cy="7" r="1" {...common} />
      </>)}
      {name === "tv" && (<>
        <Rect x="3" y="5" width="18" height="12" rx="2" {...common} />
        <Path d="M8 21h8" {...common} />
      </>)}
      {name === "music" && (<>
        <Path d="M9 18V5l10-2v13" {...common} />
        <Circle cx="6" cy="18" r="3" {...common} />
        <Circle cx="16" cy="16" r="3" {...common} />
      </>)}
      {name === "cook" && (
        <Path d="M7 2v7M10 2v7a3 3 0 0 1-6 0M8.5 9v13M17 2c-1.7 0-3 2-3 5s1.3 4 3 4v11" {...common} />
      )}
      {name === "briefings" && (<>
        <Path d="M7 3h7l4 4v13a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Z" {...common} />
        <Path d="M14 3v4h4M9 13h6M9 17h4" {...common} />
      </>)}
      {name === "you" && (<>
        <Circle cx="12" cy="8" r="4" {...common} />
        <Path d="M4 21a8 8 0 0 1 16 0" {...common} />
      </>)}
      {name === "mic" && (<>
        <Rect x="9" y="3" width="6" height="11" rx="3" {...common} />
        <Path d="M6 11a6 6 0 0 0 12 0M12 17v4" {...common} />
      </>)}
      {name === "settings" && (<>
        <Circle cx="12" cy="12" r="3" {...common} />
        <Path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09a1.65 1.65 0 0 0-1.08-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1Z" {...common} />
      </>)}
    </Svg>
  );
}
