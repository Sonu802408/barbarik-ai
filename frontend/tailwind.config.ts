import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        obsidian: {
          950: "#05070b",
          900: "#0a0e16",
          850: "#0f141f",
          800: "#141b29",
          700: "#1d273b",
        },
        gold: {
          300: "#f7dc88",
          400: "#ecc45b",
          500: "#d4af37",
          600: "#b08d22",
        },
        electric: {
          300: "#67e8f9",
          400: "#22d3ee",
          500: "#00b4ff",
          600: "#0284c7",
        },
      },
      fontFamily: {
        sans: [
          "Inter",
          "Segoe UI",
          "system-ui",
          "-apple-system",
          "BlinkMacSystemFont",
          "sans-serif",
        ],
        mono: [
          "JetBrains Mono",
          "Cascadia Code",
          "Consolas",
          "monospace",
        ],
      },
      boxShadow: {
        gold: "0 0 24px rgba(212, 175, 55, 0.14)",
        electric: "0 0 24px rgba(0, 180, 255, 0.16)",
      },
    },
  },
  plugins: [],
} satisfies Config;
