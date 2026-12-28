import type { SVGProps } from "react";

const PATHS = {
  // These four sit side by side, so they are all drawn 16 units high.
  ask: "M4 4h16v12.500h-8.500L7 20v-3.500H4z",
  data: "M5.500 4h13A1.500 1.500 0 0 1 20 5.500v13a1.500 1.500 0 0 1-1.500 1.500h-13A1.500 1.500 0 0 1 4 18.500v-13A1.500 1.500 0 0 1 5.500 4zM4 9.500h16M4 14.700h16M9.500 9.500V20",
  break: "M12 4l7.500 2.700V12c0 4.500-3.300 7.100-7.500 8-4.200-.9-7.500-3.500-7.500-8V6.700z",
  how: "M6.4 9.6a2.400 2.400 0 1 0 0 4.800 2.400 2.400 0 0 0 0-4.800zM17.6 4.0a2.400 2.400 0 1 0 0 4.800 2.400 2.400 0 0 0 0-4.800zM17.6 15.2a2.400 2.400 0 1 0 0 4.800 2.400 2.400 0 0 0 0-4.800zM8.600 10.900l6.800-3.400M8.600 13.100l6.800 3.400",
  send: "M12 19V5M6 11l6-6 6 6",
  chevron: "M9 5l7 7-7 7",
  close: "M6 6l12 12M18 6L6 18",
  light: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2v2.500M12 19.500V22M2 12h2.500M19.500 12H22M5 5l1.700 1.700M17.300 17.300L19 19M19 5l-1.700 1.700M6.700 17.300L5 19",
  dark: "M20 14.500A8.500 8.500 0 0 1 9.500 4 8.500 8.500 0 1 0 20 14.500z",
  shield: "M12 3l8 3v6c0 5-3.500 8-8 9-4.500-1-8-4-8-9V6zM8.500 12l2.500 2.500 4.500-5",
};

type Props = { name: keyof typeof PATHS } & SVGProps<SVGSVGElement>;

/** A line icon in the colour of the text around it. */
export function Icon({ name, ...rest }: Props) {
  return (
    <svg
      viewBox="0 0 24 24"
      width="18"
      height="18"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      {...rest}
    >
      <path d={PATHS[name]} />
    </svg>
  );
}
