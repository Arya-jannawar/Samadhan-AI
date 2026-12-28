import type { ButtonHTMLAttributes } from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva } from "class-variance-authority";
import { clsx } from "clsx";
import { twMerge } from "tailwind-merge";

const variants = cva(
  "inline-flex items-center active:scale-[0.98] justify-center gap-2 rounded-[var(--radius-gov)] px-4 py-2.5 text-sm font-semibold transition-[background-color,transform] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-gov-accent disabled:pointer-events-none disabled:opacity-50",
  {
    variants: {
      variant: {
        primary:
          "bg-gov-blue text-white shadow-sm hover:bg-gov-navy focus-visible:outline-gov-blue",
        secondary:
          "border border-gov-border bg-white text-gov-navy shadow-sm hover:bg-slate-50",
        quiet: "text-gov-blue hover:bg-gov-sky/60",
      },
    },
    defaultVariants: { variant: "primary" },
  },
);

export function Button({
  asChild = false,
  variant = "primary",
  className,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  asChild?: boolean;
  variant?: "primary" | "secondary" | "quiet";
}) {
  const Component = asChild ? Slot : "button";
  return (
    <Component
      className={twMerge(clsx(variants({ variant }), className))}
      {...props}
    />
  );
}