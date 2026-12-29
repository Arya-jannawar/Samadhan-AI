"use client";
import { LocaleProvider } from "../../src/i18n";
import { Landing } from "../../src/site/Landing";
export default function Page() {
  return (
    <LocaleProvider>
      <Landing
        lab={process.env.NEXT_PUBLIC_LAB === "true"}
        officer={process.env.NEXT_PUBLIC_OFFICER_URL}
      />
    </LocaleProvider>
  );
}
