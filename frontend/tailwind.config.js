/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        jarvis: {
          white: "#FFFFFF",
          surface: "#F8FAFC",
          ice: "#EFF6FF",
          sky: "#E0F2FE",
          blue: "#0284C7",
          lavender: "#EDE9FE",
          violet: "#7C3AED",
          ink: "#0F172A",
          muted: "#64748B",
        },
      },
      boxShadow: {
        soft: "0 10px 30px -10px rgba(56, 189, 248, 0.18), 0 4px 12px -4px rgba(139, 92, 246, 0.10)",
      },
    },
  },
  plugins: [],
};
