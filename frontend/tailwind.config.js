/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#172033",
        canvas: "#f6f7fb",
        primary: "#4f46e5",
      },
      boxShadow: {
        soft: "0 12px 32px rgba(23, 32, 51, 0.08)",
      },
    },
  },
  plugins: [],
};
