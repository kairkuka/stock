import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        gray: {
          950: "#0a0a0f",
          900: "#111118",
          800: "#1a1a24",
          700: "#252535",
          600: "#3a3a50",
          500: "#6b6b8a",
          400: "#9090b0",
          300: "#b8b8d0",
          200: "#d8d8e8",
          100: "#ededf5",
          50: "#f5f5fa",
        },
      },
      fontFamily: {
        sans: ["var(--font-inter)", "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
};

export default config;
