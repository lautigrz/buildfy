import { cn } from "@/lib/utils";

const positions = [
  "-left-3 -top-3",
  "-right-3 -top-3",
  "-bottom-3 -left-3",
  "-bottom-3 -right-3",
];

export function RegistrationMarks({ className }: { className?: string }) {
  return (
    <div
      aria-hidden="true"
      className={cn("pointer-events-none absolute inset-0", className)}
    >
      {positions.map((position) => (
        <span
          key={position}
          className={cn(
            "absolute font-mono text-[11px] leading-none text-line-strong select-none",
            position,
          )}
        >
          +
        </span>
      ))}
    </div>
  );
}
