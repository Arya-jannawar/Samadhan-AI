export const pilotStatements = {
  en: "The water pipe is leaking.",
  hi: "पानी की पाइप से पानी रिस रहा है।",
  mr: "पाण्याच्या पाईपमधून पाणी गळत आहे.",
  mixed: "पाइप leak हो रहा है near the park.",
} as const;
export type PilotLanguage = keyof typeof pilotStatements;
