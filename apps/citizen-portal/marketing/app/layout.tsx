import "../../src/style.css";
export const metadata = {
  icons: { icon: "/samadhan.svg" },
  title: "Samadhan AI | Report and track public grievances",
  description:
    "Explore multilingual grievance reporting, AI-assisted routing and human review in the Samadhan AI demonstration.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
