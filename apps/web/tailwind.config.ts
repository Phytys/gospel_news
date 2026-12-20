import type { Config } from "tailwindcss";

export default {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      fontFamily: {
        serif: ["'Newsreader Variable'", "Georgia", "Cambria", "Times New Roman", "serif"],
        sans: ["'DM Sans Variable'", "system-ui", "Segoe UI", "sans-serif"],
      },
      colors: {
        ink: "#213c35",
        paper: "#fbf9f2",
        muted: "#59665f",
        accent: "#205444",
      },
    },
  },
  plugins: [],
} satisfies Config;
