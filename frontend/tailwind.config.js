/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        bgPrimary: "#090909",
        bgSecondary: "#101010",
        bgSidebar: "#0C0C0C",
        bgCard: "#171717",
        bgElevated: "#1E1E1E",
        redPrimary: "#E53935",
        redDark: "#B91C1C",
        orangeAccent: "#FF7A18",
        orangeSecondary: "#FF9F43",
        borderDark: "#2A2A2A",
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
};
