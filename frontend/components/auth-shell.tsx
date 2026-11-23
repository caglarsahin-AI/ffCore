import { LocaleSwitcher } from "@/components/locale-switcher";
import { ThemeSwitcher } from "@/components/theme-switcher";

// 17-3: the frame of the pages outside the console (callback, password change): one centred
// card, the language and theme switches below it, as on the login page.
export function AuthShell({ children }: { children: React.ReactNode }) {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-6 bg-background p-6">
      <div className="w-full max-w-sm rounded-xl border bg-card p-6 text-card-foreground shadow-sm">{children}</div>
      <div className="flex flex-wrap items-center gap-4">
        <LocaleSwitcher />
        <ThemeSwitcher />
      </div>
    </main>
  );
}
