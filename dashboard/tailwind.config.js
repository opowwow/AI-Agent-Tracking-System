/** @type {import('tailwindcss').Config} */

export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],

  darkMode: "class",

  theme: {
    extend: {
      colors: {
        cyber: {
          950: "rgb(var(--cyber-950) / <alpha-value>)",

          900: "rgb(var(--cyber-900) / <alpha-value>)",

          850: "rgb(var(--cyber-850) / <alpha-value>)",

          800: "rgb(var(--cyber-800) / <alpha-value>)",

          750: "rgb(var(--cyber-750) / <alpha-value>)",

          700: "rgb(var(--cyber-700) / <alpha-value>)",

          600: "rgb(var(--cyber-600) / <alpha-value>)",

          500: "rgb(var(--cyber-500) / <alpha-value>)",
        },

        telemetry: {
          emerald: "#10b981",

          cyan: "#06b6d4",

          amber: "#f59e0b",

          rose: "#f43f5e",

          indigo: "#6366f1",

          violet: "#8b5cf6",
        },
      },

      fontFamily: {
        mono: [
          "JetBrains Mono",

          "Fira Code",

          "ui-monospace",

          "SFMono-Regular",

          "Menlo",

          "Monaco",

          "Consolas",

          "monospace",
        ],
      },

      animation: {
        "pulse-subtle": "pulse 3s cubic-bezier(0.4, 0, 0.6, 1) infinite",

        "spin-slow": "spin 8s linear infinite",
      },
    },
  },

  plugins: [],
};
