import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      fontFamily: {
        mono: ["'JetBrains Mono'", "monospace"],
        sans: ["'DM Sans'", "sans-serif"],
      },
      colors: {
        ink:   "#0a0a0a",
        paper: "#f5f2ee",
        steg:  "#ff3c00",
      },
      keyframes: {
        scan: {
          "0%":   { top: "0%",   opacity: "0.8" },
          "100%": { top: "100%", opacity: "0"   },
        },
      },
      animation: {
        scan: "scan 2s linear infinite",
      },
    },
  },
  plugins: [],
};

export default config;
