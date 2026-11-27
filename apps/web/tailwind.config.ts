import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
    "./lib/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        forge: {
          canvas: "#020617",
          panel: "#0f172a",
          line: "#1e293b",
          muted: "#94a3b8",
          accent: "#38bdf8",
        },
      },
      boxShadow: {
        panel: "0 10px 40px rgba(2, 6, 23, 0.35)",
      },
    },
  },
  plugins: [],
};

export default config;
