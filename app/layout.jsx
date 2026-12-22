import "./style.css";
export const metadata = {
  title: "Fitlog · Training journal",
  description: "Your private running and strength log",
  icons: { icon: "/mark.svg", apple: "/mark.svg" },
  manifest: "/manifest.webmanifest",
  appleWebApp: { capable: true, title: "Fitlog", statusBarStyle: "default" },
};
export const viewport = {
  themeColor: "#123f36",
  width: "device-width",
  initialScale: 1,
};
export default function Layout({ children }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
