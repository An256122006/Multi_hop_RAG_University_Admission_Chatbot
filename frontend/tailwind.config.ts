import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        ptit: {
          50: "#fef2f3",
          100: "#fde3e5",
          500: "#dc2638",
          600: "#c8102e",
          700: "#a30c24",
          900: "#630817",
        },
      },
    },
  },
  plugins: [],
};

export default config;
