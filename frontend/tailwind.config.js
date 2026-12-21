/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      fontFamily: {
        // Noto Sans Devanagari is bundled so Hindi renders offline.
        sans: ['"Noto Sans Devanagari"', "system-ui", "Segoe UI", "sans-serif"],
      },
      colors: {
        // Page text on page background.
        ink: "#1F2933",
        surface: "#FFFFFF",
        // Primary button: white text on this colour.
        primary: "#0B5CAD",
        // Colour of the keyboard focus ring.
        focus: "#0B5CAD",
        // Each indicator pairs a background (bg) with a text colour (fg).
        // Every pair has a contrast ratio of at least 4.5:1 (checked by a test).
        // Indicators also carry an icon and a text label, never colour alone.
        indicator: {
          information: { bg: "#E3F0FC", fg: "#0A3D6B" },
          caution: { bg: "#FFF1CC", fg: "#5C3A00" },
          high: { bg: "#FDE3E3", fg: "#8B0F0F" },
          verify: { bg: "#EDE4F8", fg: "#4B1D8F" },
        },
      },
      // 48 px minimum size for buttons, links, and form controls (above the 44 px floor).
      // Use as `min-h-control min-w-control`.
      minHeight: { control: "48px" },
      minWidth: { control: "48px" },
    },
  },
  plugins: [
    // Visible focus ring on every element that receives keyboard focus.
    function focusRing({ addBase, theme }) {
      addBase({
        ":focus-visible": {
          outline: `4px solid ${theme("colors.focus")}`,
          "outline-offset": "2px",
        },
      });
    },
  ],
};
