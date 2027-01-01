import "../../src/style.css";
export const metadata = {
  icons: { icon: "/samadhan.svg" },
  title: "JanSetu | Report and track public grievances",
  description:
    "Explore multilingual grievance reporting, AI-assisted routing and human review in the JanSetu demonstration.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
